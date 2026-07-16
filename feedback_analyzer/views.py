from django.shortcuts import render, get_object_or_404
from django.db import models
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.pagination import PageNumberPagination
from rest_framework.authentication import SessionAuthentication, BasicAuthentication
from rest_framework.permissions import AllowAny
from django.http import HttpResponse, FileResponse
from django.core.files.storage import default_storage
import os
import logging
from io import BytesIO

from .models import FeedbackAnalysis
from .serializers import (
    FeedbackAnalysisSerializer,
    FeedbackAnalysisCreateSerializer,
    FeedbackAnalysisUpdateSerializer,
    FeedbackAnalysisListSerializer
)
from .tasks import analyze_feedback_sync

# Set up logging
logger = logging.getLogger(__name__)


class FeedbackAnalysisPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


class FeedbackAnalysisListCreateView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = FeedbackAnalysisPagination

    def get(self, request):
        """List all feedback analyses with filtering and pagination"""
        queryset = FeedbackAnalysis.objects.all()

        # Filters
        status_filter = request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        text_column_filter = request.query_params.get('text_column')
        if text_column_filter:
            queryset = queryset.filter(text_column=text_column_filter)

        search = request.query_params.get('search')
        if search:
            queryset = queryset.filter(original_filename__icontains=search)

        # Pagination
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)

        if page is not None:
            serializer = FeedbackAnalysisListSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = FeedbackAnalysisListSerializer(queryset, many=True)
        return Response({
            'count': queryset.count(),
            'results': serializer.data
        })

    def post(self, request):
        """Create new feedback analysis with async processing"""
        try:
            serializer = FeedbackAnalysisCreateSerializer(data=request.data)

            if serializer.is_valid():
                # Extract file info
                uploaded_file = serializer.validated_data['uploaded_file']
                file_extension = os.path.splitext(uploaded_file.name)[1].lower()

                # Create analysis instance
                analysis = serializer.save(
                    file_type=file_extension,
                    created_by=None,
                    status='pending'
                )

                # IMMEDIATELY change status to processing for better tracking
                analysis.status = 'processing'
                analysis.save()

                # Start analysis processing with detailed logging
                logger.info(f"🚀 STARTING ANALYSIS for file: {analysis.original_filename} (ID: {analysis.id})")
                print(f"🚀 STARTING ANALYSIS for file: {analysis.original_filename} (ID: {analysis.id})")
                print(f"� File: {analysis.original_filename}")
                print(f"🔍 Text Column: {analysis.text_column}")
                print(f"📋 Analysis ID: {analysis.id}")
                print(f"⏰ Started at: {analysis.created_at}")
                print("=" * 80)

                # Use synchronous processing only (no Celery)
                # This matches the exact approach from test.py
                try:
                    logger.info(f"🔄 PROCESSING: Starting analysis for {analysis.original_filename}")
                    print(f"🔄 PROCESSING: Starting analysis for {analysis.original_filename}")
                    print(f"📈 Progress: Analysis in progress...")

                    result = analyze_feedback_sync(str(analysis.id))

                    logger.info(f"✅ COMPLETED: Analysis finished: {result}")
                    print(f"✅ COMPLETED: Analysis finished: {result}")
                    print("=" * 80)

                except Exception as sync_error:
                    logger.error(f"❌ FAILED: Analysis failed: {str(sync_error)}")
                    print(f"❌ FAILED: Analysis failed: {str(sync_error)}")
                    print("=" * 80)

                    analysis.status = 'failed'
                    analysis.error_log = f"Analysis failed: {str(sync_error)}"
                    analysis.save()

                return Response(
                    FeedbackAnalysisSerializer(analysis).data,
                    status=status.HTTP_201_CREATED
                )

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response(
                {'error': f'Request failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class FeedbackAnalysisDetailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, pk):
        """Get specific feedback analysis details with real-time status"""
        analysis = get_object_or_404(FeedbackAnalysis, pk=pk)
        serializer = FeedbackAnalysisSerializer(analysis)

        # Add real-time status information
        response_data = serializer.data

        # Add status description for better tracking
        status_descriptions = {
            'pending': 'Analysis is queued and waiting to start',
            'processing': 'Analysis is currently running - check server logs for progress',
            'completed': 'Analysis completed successfully',
            'failed': 'Analysis failed - check error_log for details'
        }

        response_data['status_description'] = status_descriptions.get(
            analysis.status,
            'Unknown status'
        )

        # Add progress information
        if analysis.status == 'processing':
            response_data['progress_info'] = {
                'message': 'Analysis in progress - check server console for detailed progress',
                'started_at': analysis.updated_at,
                'estimated_time': 'Depends on file size (typically 1-5 minutes)'
            }

        return Response({'results': response_data})

    def put(self, request, pk):
        """Update feedback analysis settings"""
        analysis = get_object_or_404(FeedbackAnalysis, pk=pk)
        serializer = FeedbackAnalysisUpdateSerializer(analysis, data=request.data, partial=True)

        if serializer.is_valid():
            serializer.save()
            return Response({'results': FeedbackAnalysisSerializer(analysis).data})

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        """Delete feedback analysis"""
        analysis = get_object_or_404(FeedbackAnalysis, pk=pk)

        # Delete associated file
        if analysis.uploaded_file:
            try:
                default_storage.delete(analysis.uploaded_file.name)
            except:
                pass

        analysis.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReanalyzeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, pk):
        """Reanalyze feedback with new settings"""
        analysis = get_object_or_404(FeedbackAnalysis, pk=pk)

        if not analysis.uploaded_file:
            return Response(
                {'error': 'No file available for reanalysis'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Update analysis settings if provided
        serializer = FeedbackAnalysisUpdateSerializer(analysis, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()

        try:
            # Reset status and clear previous results
            analysis.status = 'pending'
            analysis.total_responses = 0
            analysis.valid_responses = 0
            analysis.discovered_subnets = 0
            analysis.processing_time = 0.0
            analysis.analysis_report = None
            analysis.error_log = None
            analysis.structured_output = None
            analysis.subnet_summary = None
            analysis.analysis_metadata = None
            analysis.save()

            # Start reanalysis using synchronous processing only
            try:
                logger.info(f"Starting reanalysis for {analysis.original_filename}")
                print(f"🔄 Starting reanalysis...")
                result = analyze_feedback_sync(str(analysis.id))
                logger.info(f"Reanalysis completed: {result}")
                print(f"✅ Reanalysis completed: {result}")

                # Refresh analysis from database
                analysis.refresh_from_db()

                return Response({
                    'message': 'Reanalysis completed successfully',
                    'results': FeedbackAnalysisSerializer(analysis).data
                })
            except Exception as sync_error:
                return Response(
                    {'error': f'Reanalysis failed: {str(sync_error)}'},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

        except Exception as e:
            return Response(
                {'error': f'Reanalysis failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class DownloadAnalyzedFileView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, pk):
        """Download the analyzed Excel file with new sheets"""
        analysis = get_object_or_404(FeedbackAnalysis, pk=pk)

        if not analysis.uploaded_file:
            return Response(
                {'error': 'No file available for download'},
                status=status.HTTP_404_NOT_FOUND
            )

        if analysis.status != 'completed':
            return Response(
                {'error': f'Analysis is not completed. Current status: {analysis.status}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            file_path = analysis.uploaded_file.path

            if not os.path.exists(file_path):
                return Response(
                    {'error': 'Analyzed file not found'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Create response with file
            response = FileResponse(
                open(file_path, 'rb'),
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )

            # Set filename for download
            filename = f"analyzed_{analysis.original_filename}"
            response['Content-Disposition'] = f'attachment; filename="{filename}"'

            return response

        except Exception as e:
            return Response(
                {'error': f'Download failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


# No Celery task status view needed - using synchronous processing only


class FeedbackAnalysisStatsView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Get overall statistics for feedback analyses"""
        try:
            total_analyses = FeedbackAnalysis.objects.count()
            completed_analyses = FeedbackAnalysis.objects.filter(status='completed').count()
            failed_analyses = FeedbackAnalysis.objects.filter(status='failed').count()
            pending_analyses = FeedbackAnalysis.objects.filter(status='pending').count()
            processing_analyses = FeedbackAnalysis.objects.filter(status='processing').count()

            # Get average processing time for completed analyses
            completed_with_time = FeedbackAnalysis.objects.filter(
                status='completed',
                processing_time__gt=0
            )
            avg_processing_time = 0
            if completed_with_time.exists():
                avg_processing_time = completed_with_time.aggregate(
                    avg_time=models.Avg('processing_time')
                )['avg_time'] or 0

            # Get total responses analyzed
            total_responses = FeedbackAnalysis.objects.filter(
                status='completed'
            ).aggregate(
                total=models.Sum('total_responses')
            )['total'] or 0

            return Response({
                'total_analyses': total_analyses,
                'completed_analyses': completed_analyses,
                'failed_analyses': failed_analyses,
                'pending_analyses': pending_analyses,
                'processing_analyses': processing_analyses,
                'success_rate': (completed_analyses / total_analyses * 100) if total_analyses > 0 else 0,
                'average_processing_time': round(avg_processing_time, 2),
                'total_responses_analyzed': total_responses
            })

        except Exception as e:
            return Response(
                {'error': f'Failed to get statistics: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
