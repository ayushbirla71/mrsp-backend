from django.shortcuts import render, get_object_or_404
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

from .models import Translation
from .serializers import TranslationSerializer, TranslationCreateSerializer, TranslationUpdateSerializer
from .tasks import translate_file_async, translate_file_sync
from celery.result import AsyncResult

# Set up logging
logger = logging.getLogger(__name__)


class TranslationPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


class TranslationListCreateView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = TranslationPagination

    def get(self, request):
        """List all translations with filtering and pagination"""
        queryset = Translation.objects.all()

        # Filters
        status_filter = request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)

        source_lang_filter = request.query_params.get('source_language')
        if source_lang_filter:
            queryset = queryset.filter(source_language=source_lang_filter)

        target_lang_filter = request.query_params.get('target_language')
        if target_lang_filter:
            queryset = queryset.filter(target_language=target_lang_filter)

        search = request.query_params.get('search')
        if search:
            queryset = queryset.filter(original_filename__icontains=search)

        # Pagination
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)

        if page is not None:
            serializer = TranslationSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = TranslationSerializer(queryset, many=True)
        return Response({
            'count': queryset.count(),
            'results': serializer.data
        })

    def post(self, request):
        """Create new translation with async processing"""
        try:
            serializer = TranslationCreateSerializer(data=request.data)

            if serializer.is_valid():
                # Extract file info
                uploaded_file = serializer.validated_data['uploaded_file']
                file_extension = os.path.splitext(uploaded_file.name)[1].lower()

                # Create translation instance
                translation = serializer.save(
                    file_type=file_extension,
                    created_by=None,
                    status='pending'
                )

                # Start async translation (with fallback to sync)
                logger.info(f"Starting translation for file: {translation.original_filename} (ID: {translation.id})")
                print(f"🔄 Starting translation for file: {translation.original_filename}")

                # For now, always use sync processing to ensure reliability
                # TODO: Enable async processing when Redis/Celery is properly configured
                async_success = False

                # Uncomment below to enable async processing when Redis is available
                # try:
                #     # Check if Celery workers are available
                #     from celery import current_app
                #     inspect = current_app.control.inspect()
                #     stats = inspect.stats()
                #     if stats and len(stats) > 0:
                #         # Workers are available, use async
                #         task = translate_file_async.delay(str(translation.id))
                #         logger.info(f"Started async translation task {task.id}")
                #         print(f"✅ Started async translation task {task.id}")
                #         async_success = True
                #     else:
                #         print("⚠️  No Celery workers available, using sync processing")
                # except Exception as e:
                #     logger.warning(f"Async translation not available: {str(e)}")
                #     print(f"⚠️  Async translation not available, using sync processing")

                # If async failed or not available, use sync processing
                if not async_success:
                    try:
                        logger.info(f"Starting sync translation for {translation.original_filename}")
                        print(f"🔄 Starting sync translation...")
                        result = translate_file_sync(str(translation.id))
                        logger.info(f"Sync translation completed: {result}")
                        print(f"✅ Sync translation completed: {result}")
                    except Exception as sync_error:
                        logger.error(f"Sync translation failed: {str(sync_error)}")
                        print(f"❌ Translation failed: {str(sync_error)}")
                        translation.status = 'failed'
                        translation.error_log = f"Translation failed: {str(sync_error)}"
                        translation.save()

                return Response(
                    TranslationSerializer(translation).data,
                    status=status.HTTP_201_CREATED
                )

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response(
                {'error': f'Request failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class TranslationDetailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, pk):
        """Get specific translation details"""
        translation = get_object_or_404(Translation, pk=pk)
        serializer = TranslationSerializer(translation)
        return Response({'results': serializer.data})

    def put(self, request, pk):
        """Update translation settings"""
        translation = get_object_or_404(Translation, pk=pk)
        serializer = TranslationUpdateSerializer(translation, data=request.data, partial=True)

        if serializer.is_valid():
            serializer.save()
            return Response({'results': TranslationSerializer(translation).data})

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        """Delete translation"""
        translation = get_object_or_404(Translation, pk=pk)

        # Delete associated file
        if translation.uploaded_file:
            try:
                default_storage.delete(translation.uploaded_file.name)
            except:
                pass

        translation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RetranslateView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, pk):
        """Retranslate file with new settings"""
        translation = get_object_or_404(Translation, pk=pk)

        if not translation.uploaded_file:
            return Response(
                {'error': 'No file available for retranslation'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Update translation settings if provided
        serializer = TranslationUpdateSerializer(translation, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()

        try:
            # Reset status and clear previous results
            translation.status = 'pending'
            translation.total_cells_count = 0
            translation.translated_cells_count = 0
            translation.error_cells_count = 0
            translation.processing_time = 0.0
            translation.translation_report = None
            translation.error_log = None
            translation.save()

            # Try async retranslation first, but fallback to sync
            async_success = False
            try:
                # Check if Celery/Redis is available
                from celery import current_app
                current_app.control.inspect().stats()

                # If we get here, Celery is working
                task = translate_file_async.delay(str(translation.id))
                print(f"Started async retranslation task {task.id} for file {translation.original_filename}")
                async_success = True

                return Response({
                    'message': 'Retranslation started successfully (async mode)',
                    'task_id': task.id,
                    'results': TranslationSerializer(translation).data
                })

            except Exception as e:
                print(f"Async retranslation not available, using sync: {str(e)}")

            # If async failed or not available, use sync processing
            if not async_success:
                try:
                    print(f"🔄 Starting sync retranslation...")
                    result = translate_file_sync(str(translation.id))
                    print(f"✅ Sync retranslation completed: {result}")

                    # Refresh translation from database
                    translation.refresh_from_db()

                    return Response({
                        'message': 'Retranslation completed successfully (sync mode)',
                        'results': TranslationSerializer(translation).data
                    })
                except Exception as sync_error:
                    return Response(
                        {'error': f'Retranslation failed: {str(sync_error)}'},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR
                    )

        except Exception as e:
            return Response(
                {'error': f'Retranslation failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class DownloadTranslatedFileView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, pk):
        """Download the translated file"""
        translation = get_object_or_404(Translation, pk=pk)

        if not translation.uploaded_file:
            return Response(
                {'error': 'No file available for download'},
                status=status.HTTP_404_NOT_FOUND
            )

        if translation.status != 'completed':
            return Response(
                {'error': f'Translation is not completed. Current status: {translation.status}'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            file_path = translation.uploaded_file.path

            if not os.path.exists(file_path):
                return Response(
                    {'error': 'Translated file not found'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Determine content type
            if file_path.endswith('.csv'):
                content_type = 'text/csv'
            else:
                content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

            # Create response with file
            response = FileResponse(
                open(file_path, 'rb'),
                content_type=content_type
            )

            # Set filename for download
            filename = f"translated_{translation.original_filename}"
            response['Content-Disposition'] = f'attachment; filename="{filename}"'

            return response

        except Exception as e:
            return Response(
                {'error': f'Download failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class TranslationTaskStatusView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, task_id):
        """Check the status of a translation task"""
        try:
            task_result = AsyncResult(task_id)

            response_data = {
                'task_id': task_id,
                'status': task_result.status,
                'ready': task_result.ready(),
                'successful': task_result.successful() if task_result.ready() else None,
                'result': None,
                'error': None
            }

            if task_result.ready():
                if task_result.successful():
                    response_data['result'] = task_result.result
                else:
                    response_data['error'] = str(task_result.result)

            return Response(response_data)

        except Exception as e:
            return Response(
                {'error': f'Failed to get task status: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class TranslationLanguagesView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        """Get list of supported languages"""
        languages = [
            {'code': choice[0], 'name': choice[1]}
            for choice in Translation.LANGUAGE_CHOICES
        ]

        return Response({
            'supported_languages': languages,
            'total_languages': len(languages)
        })
