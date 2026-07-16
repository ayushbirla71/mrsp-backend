from django.shortcuts import render
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.pagination import PageNumberPagination
from rest_framework.authentication import SessionAuthentication, BasicAuthentication
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404
from django.http import HttpResponse
from django.core.files.storage import default_storage
from django.conf import settings
import pandas as pd
import json
import time
import os
import tempfile
import traceback
import openpyxl
from io import BytesIO
import logging

from .models import BadOpenEnds
from .serializers import BadOpenEndsSerializer, BadOpenEndsCreateSerializer, ExcelDataSerializer
from .qa_analyzer import QAAnalyzer, load_question_map, optimize_dataframe_loading, run_ai_written_detection
from accounts.client.v1.utils.auth_utils import CustomAuthentication
from rest_framework import permissions
from wisper.transcribe import transcribe_to_english
from accounts.models import CountConfiguration
from django.db.models import F

logger = logging.getLogger(__name__)

class BasePermissionMixin:
    """Base mixin for permission checks"""

    def _has_permission(self, user, instance):
        """Check if user has permission to access this instance"""
        if user.is_superuser or user.user_type == "ADMIN":
            return True
        elif user.user_type == "PROJECT_MANAGER":
            return instance.created_by.company == user.company
        else:
            return instance.created_by == user

class BadOpenEndsPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100

class BadOpenEndsListCreateView(APIView):
    authentication_classes = [CustomAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = BadOpenEndsPagination
    
    def get(self, request):
        """List all bad open ends analyses with filtering and pagination"""
        queryset = BadOpenEnds.objects.all()

        user = request.user

        # Apply user-based filtering
        if user.user_type == "TEAM":
            queryset = queryset.filter(created_by=user)
        elif user.user_type == "PROJECT_MANAGER":
            queryset = queryset.filter(created_by__company=user.company)
        elif user.is_superuser or user.user_type == "ADMIN":
            pass  # Admin/superuser can see all records
        else:
            queryset = queryset.filter(created_by=user)
        
        # Filters
        status_filter = request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        search = request.query_params.get('search')
        if search:
            queryset = queryset.filter(original_filename__icontains=search)
        
        # Pagination
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(queryset, request)
        
        if page is not None:
            serializer = BadOpenEndsSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)
        
        serializer = BadOpenEndsSerializer(queryset, many=True)
        return Response({
            'count': queryset.count(),
            'results': serializer.data
        })
    
    def post(self, request):
        """Create new bad open ends analysis"""
        try:
            serializer = BadOpenEndsCreateSerializer(data=request.data)

            user = request.user
            if not user or not user.is_authenticated:
                logger.warning(f"Unauthenticated access attempt: {user}")
                return Response(
                    {"error": "Authentication required"},
                    status=status.HTTP_401_UNAUTHORIZED
                )
            
            if serializer.is_valid():
                # Extract file info
                uploaded_file = serializer.validated_data['uploaded_file']
                file_extension = os.path.splitext(uploaded_file.name)[1].lower()
                
                # Create instance - original_filename will be auto-set in model.save()
                instance = serializer.save(
                    file_type=file_extension,
                    created_by=user,
                    status='pending'
                )
                
                # Start processing in background
                try:
                    self._process_excel_file(instance)
                except Exception as e:
                    instance.status = 'failed'
                    instance.qa_analysis_report = f"Processing failed: {str(e)}"
                    instance.save()
                
                return Response(
                    BadOpenEndsSerializer(instance).data,
                    status=status.HTTP_201_CREATED
                )
            
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
            
        except Exception as e:
            return Response(
                {'error': f'Request failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    def _process_excel_file(self, instance):
        """Process the uploaded Excel file with QA analysis"""
        start_time = time.time()
        
        try:
            instance.status = 'processing'
            instance.save()
            
            # Get file path
            file_path = instance.uploaded_file.path
            
            # Load dataframe from A1 sheet specifically
            try:
                df = pd.read_excel(file_path, sheet_name='A1', engine='openpyxl')
                if df is None or df.empty:
                    raise Exception("A1 sheet is empty or not found")
            except Exception as e:
                raise Exception(f"Failed to load A1 sheet: {str(e)}")
            
            # Load question map from Datamap sheet (if exists)
            try:
                question_map = load_question_map(file_path, sheet_name="Datamap")
            except Exception as e:
                logger.warning(f"Could not load Datamap sheet: {e}")
                question_map = {}
            
            # Get OpenAI API key from settings
            api_key = getattr(settings, 'OPENAI_API_KEY', None)
            if not api_key:
                logger.error("OpenAI API key not configured in settings")
                raise Exception("OpenAI API key not configured in Django settings. Please set OPENAI_API_KEY in settings.py")

            # Initialize QA Analyzer with error handling
            try:
                logger.info(f"Initializing QAAnalyzer with batch_size=15 and {len(question_map) if question_map else 0} questions")
                analyzer = QAAnalyzer(api_key=api_key, batch_size=15, question_map=question_map)
            except Exception as e:
                # Fallback without OpenAI if API key missing
                logger.error(f"QA Analyzer initialization failed: {e}")
                logger.warning(f"QA Analyzer initialization failed: {e}")
                # Create simple analysis without AI
                df["QA Flag"] = False
                df["QA Flag %"] = "0%"  # Add QA Flag % column in fallback mode
                df["QA Reason"] = "Basic analysis only - OpenAI unavailable"
                # Reorder columns to place QA Flag, QA Flag %, and QA Reason first
                other_columns = [col for col in df.columns if col not in ['QA Flag', 'QA Flag %', 'QA Reason']]
                new_column_order = ['QA Flag', 'QA Flag %', 'QA Reason'] + other_columns
                df_analyzed = df[new_column_order]
            else:
                # Perform full analysis
                logger.info("Starting QA analysis of dataframe")
                df_analyzed = analyzer.analyze_dataframe(df)
                logger.info("QA analysis completed successfully")

            # Reorder columns to place QA Flag, QA Flag %, and QA Reason first
            qa_columns = ['QA Flag', 'QA Flag %', 'QA Reason']
            existing_qa_columns = [col for col in qa_columns if col in df_analyzed.columns]

            if existing_qa_columns:
                # Get all columns except the QA columns
                other_columns = [col for col in df_analyzed.columns if col not in qa_columns]
                # Reorder: QA columns first, then all other columns
                new_column_order = existing_qa_columns + other_columns
                df_analyzed = df_analyzed[new_column_order]
                logger.info(f"Reordered columns: {', '.join(existing_qa_columns)} are now first")

            # Convert to JSON format for storage
            excel_data = []
            for _, row in df_analyzed.iterrows():
                row_data = []
                for col in df_analyzed.columns:
                    cell_value = row[col]
                    if pd.isna(cell_value):
                        cell_value = ""
                    else:
                        cell_value = str(cell_value)
                    
                    # Mark QA columns as read-only
                    is_readonly = col in ['QA Flag', 'QA Flag %', 'QA Reason']
                    row_data.append({
                        'value': cell_value,
                        'readOnly': is_readonly
                    })
                excel_data.append(row_data)
            
            # Add header row
            header_row = []
            for col in df_analyzed.columns:
                header_row.append({
                    'value': col,
                    'readOnly': True
                })
            excel_data.insert(0, header_row)
            
            # Calculate statistics - count rows where QA Flag % >= 20%
            FLAGGED_THRESHOLD = 20  # Threshold percentage to consider a row as flagged

            if "QA Flag %" in df_analyzed.columns:
                # Count rows where QA Flag % >= 20%
                flagged_count = 0
                for idx, row in df_analyzed.iterrows():
                    qa_flag_pct = str(row["QA Flag %"]).replace("%", "").strip()
                    try:
                        pct_value = int(qa_flag_pct)
                        if pct_value >= FLAGGED_THRESHOLD:
                            flagged_count += 1
                    except (ValueError, TypeError):
                        pass
            elif "QA Flag" in df_analyzed.columns:
                # Fallback to old logic if QA Flag % column doesn't exist
                flag_counts = df_analyzed["QA Flag"].value_counts()
                flagged_count = flag_counts.get(True, 0)
            else:
                flagged_count = 0
                
            total_count = len(df_analyzed)
            processing_time = time.time() - start_time
            
            # Generate report
            report = f"""
QA Analysis Report
==================
Total rows analyzed: {total_count}
Flagged rows: {flagged_count}
Clean rows: {total_count - flagged_count}
Flagged percentage: {(flagged_count/total_count)*100:.2f}%
Processing time: {processing_time:.2f} seconds

Top issues found:
"""
            
            # Add sample of flagged reasons
            if "QA Reason" in df_analyzed.columns and "QA Flag" in df_analyzed.columns:
                flagged_reasons = df_analyzed[df_analyzed["QA Flag"] == True]["QA Reason"].head(5)
                for i, reason in enumerate(flagged_reasons, 1):
                    report += f"{i}. {reason}\n"
            
            # Update instance with JSON data (for API responses)
            instance.excel_data = excel_data
            instance.qa_analysis_report = report
            instance.flagged_rows_count = flagged_count
            instance.total_rows_count = total_count
            instance.processing_time = processing_time
            instance.status = 'completed'

            # Save processed Excel file back to storage (A1 + Datamap sheets)
            self._save_processed_excel_file(instance, df_analyzed, file_path)

           # Increment company's used XML count only for regular users (not superuser/admin)
            if (instance.created_by and 
                not (instance.created_by.is_superuser or instance.created_by.user_type == "ADMIN") and
                hasattr(instance.created_by, 'company') and instance.created_by.company):
                company = instance.created_by.company
                company.used_xml_count += 1
                company.save()
                logger.info(f"Incremented XML count for company {company.name}: {company.used_xml_count}/{company.xml_count}")           
            
            # Run AI-written detection to add Row_Level sheet
            if question_map:
                try:
                    logger.info("🚀 Starting AI-written detection pipeline...")
                    output_path = instance.uploaded_file.path
                    run_ai_written_detection(question_map, output_path, api_key=api_key)
                    logger.info("✅ AI-written detection completed - Row_Level sheet added")

                    # Verify sheets
                    wb = openpyxl.load_workbook(output_path)
                    logger.info(f"📊 Final sheets in file: {wb.sheetnames}")
                    wb.close()
                except Exception as e:
                    logger.error(f"❌ AI-written detection failed: {e}")
                    logger.error(f"Traceback: {traceback.format_exc()}")
            else:
                logger.warning("⚠️ No question map - skipping AI-written detection")

            instance.save()

            logger.info(f"Saved excel_data with {len(excel_data)} rows")
            
        except Exception as e:
            logger.error(f"Processing error: {str(e)}")
            instance.status = 'failed'
            instance.qa_analysis_report = f"Processing failed: {str(e)}"
            instance.processing_time = time.time() - start_time
            instance.save()
            raise

    def _save_processed_excel_file(self, instance, df_analyzed, original_file_path):
        """Save the processed DataFrame back to Excel file with original Datamap sheet and yellow highlighting for flagged cells"""
        try:
            from openpyxl.styles import PatternFill
            from openpyxl import load_workbook

            # Create new Excel file with processed data
            output_path = instance.uploaded_file.path

            # First, write the data
            with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
                # Write processed A1 sheet
                df_analyzed.to_excel(writer, sheet_name='A1', index=False)

                # Copy original Datamap sheet if it exists
                try:
                    df_datamap = pd.read_excel(original_file_path, sheet_name='Datamap', engine='openpyxl')
                    df_datamap.to_excel(writer, sheet_name='Datamap', index=False)
                except Exception as e:
                    logger.warning(f"Could not preserve Datamap sheet: {e}")

            # Now apply formatting by reopening the file
            wb = load_workbook(output_path)
            worksheet = wb['A1']
            yellow_fill = PatternFill(start_color='FFFF00', end_color='FFFF00', fill_type='solid')

            # Find _Flagged_Columns column index
            flagged_cols_idx = None
            for idx, col in enumerate(df_analyzed.columns, start=1):
                if col == '_Flagged_Columns':
                    flagged_cols_idx = idx
                    break

            if flagged_cols_idx:
                # Create column name to index mapping
                col_name_to_idx = {col: idx for idx, col in enumerate(df_analyzed.columns, start=1)}

                # Iterate through rows (skip header row)
                highlighted_count = 0
                for row_idx in range(2, len(df_analyzed) + 2):  # +2 because: 1-based + header row
                    # Get flagged columns for this row from dataframe
                    df_row_idx = row_idx - 2  # Convert to 0-based dataframe index
                    flagged_cols_str = str(df_analyzed.iloc[df_row_idx]['_Flagged_Columns']) if df_row_idx < len(df_analyzed) else ""

                    if flagged_cols_str and flagged_cols_str != "nan" and flagged_cols_str != "":
                        # Parse comma-separated column names
                        flagged_col_names = [col.strip() for col in flagged_cols_str.split(",") if col.strip()]

                        logger.debug(f"Row {row_idx}: Flagged columns = {flagged_col_names}")

                        # Highlight only those specific cells
                        for col_name in flagged_col_names:
                            if col_name in col_name_to_idx:
                                col_idx = col_name_to_idx[col_name]
                                cell = worksheet.cell(row=row_idx, column=col_idx)
                                cell.fill = yellow_fill
                                highlighted_count += 1
                                logger.debug(f"  Highlighted cell ({row_idx}, {col_idx}) for column '{col_name}'")

                # Hide the _Flagged_Columns column
                from openpyxl.utils import get_column_letter
                col_letter = get_column_letter(flagged_cols_idx)
                worksheet.column_dimensions[col_letter].hidden = True

                logger.info(f"✅ Applied yellow highlighting to {highlighted_count} flagged cells")

            # Save the workbook with formatting
            wb.save(output_path)
            wb.close()

            logger.info(f"Saved processed Excel file: {output_path}")

        except Exception as e:
            logger.error(f"Error saving processed Excel file: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise

class BadOpenEndsDetailView(BasePermissionMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]
    
    def get(self, request, pk):
        """Get specific bad open ends analysis"""
        instance = get_object_or_404(BadOpenEnds, pk=pk)

        # Check permissions
        if not self._has_permission(request.user, instance):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = BadOpenEndsSerializer(instance)
        return Response({'results': serializer.data})
    
    def put(self, request, pk):
        """Update bad open ends analysis"""
        instance = get_object_or_404(BadOpenEnds, pk=pk)

        # Check permissions
        if not self._has_permission(request.user, instance):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = BadOpenEndsSerializer(instance, data=request.data, partial=True)

        if serializer.is_valid():
            serializer.save()
            return Response({'results': serializer.data})

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    def delete(self, request, pk):
        """Delete bad open ends analysis"""
        instance = get_object_or_404(BadOpenEnds, pk=pk)

        # Check permissions
        if not self._has_permission(request.user, instance):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )

        # Delete associated file
        if instance.uploaded_file:
            try:
                default_storage.delete(instance.uploaded_file.name)
            except Exception as e:
                logger.warning(f"Could not delete file: {e}")

        instance.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

class ReprocessBadOpenEndsView(BasePermissionMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def post(self, request, pk):
        """Reprocess bad open ends analysis"""
        instance = get_object_or_404(BadOpenEnds, pk=pk)

        # Check permissions
        if not self._has_permission(request.user, instance):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )

        if not instance.uploaded_file:
            return Response(
                {'error': 'No file available for reprocessing'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            # Reset status and clear previous results
            instance.status = 'pending'
            instance.excel_data = None
            instance.qa_analysis_report = None
            instance.flagged_rows_count = 0
            instance.total_rows_count = 0
            instance.processing_time = 0.0
            instance.save()
            
            # Reprocess
            view = BadOpenEndsListCreateView()
            view._process_excel_file(instance)
            
            return Response({
                'message': 'Reprocessing completed successfully',
                'results': BadOpenEndsSerializer(instance).data
            })
            
        except Exception as e:
            return Response(
                {'error': f'Reprocessing failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class ExcelDataView(BasePermissionMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, pk):
        """Get Excel data for viewing/editing"""
        instance = get_object_or_404(BadOpenEnds, pk=pk)

        # Check permissions
        if not self._has_permission(request.user, instance):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )

        if not instance.excel_data:
            return Response(
                {'error': 'No Excel data available. Please process the file first.'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        return Response({
            'results': {
                'excel_data': instance.excel_data,
                'filename': instance.original_filename,
                'status': instance.status,
                'flagged_rows_count': instance.flagged_rows_count,
                'total_rows_count': instance.total_rows_count
            }
        })

class UpdateExcelDataView(BasePermissionMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def put(self, request, pk):
        """Update Excel data"""
        instance = get_object_or_404(BadOpenEnds, pk=pk)

        # Check permissions
        if not self._has_permission(request.user, instance):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )

        serializer = ExcelDataSerializer(data=request.data)

        if serializer.is_valid():
            instance.excel_data = serializer.validated_data['excel_data']
            instance.save()

            return Response({
                'message': 'Excel data updated successfully',
                'results': {
                    'excel_data': instance.excel_data,
                    'filename': instance.original_filename
                }
            })

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class ExportExcelFileView(BasePermissionMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def post(self, request, pk):
        """Export Excel data to downloadable file - returns the actual processed file with all sheets"""
        instance = get_object_or_404(BadOpenEnds, pk=pk)

        # Check permissions
        if not self._has_permission(request.user, instance):
            return Response(
                {'error': 'Permission denied'},
                status=status.HTTP_403_FORBIDDEN
            )

        if not instance.uploaded_file:
            return Response(
                {'error': 'No file available for export'},
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            # Return the actual processed file which contains all sheets (A1, Datamap, Row_Level)
            file_path = instance.uploaded_file.path

            if not os.path.exists(file_path):
                return Response(
                    {'error': 'File not found on server'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Read the file into memory
            with open(file_path, 'rb') as f:
                file_content = f.read()

            # Create HTTP response
            response = HttpResponse(
                file_content,
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )

            filename = f"qa_analyzed_{instance.original_filename}"
            response['Content-Disposition'] = f'attachment; filename="{filename}"'

            return response

        except Exception as e:
            logger.error(f"Export error: {str(e)}")
            return Response(
                {'error': f'Export failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class BadOpenEndsWithRephraseView(APIView):
    """
    API endpoint that accepts file upload + user text input for custom question rephrasing.
    Uses the same model and processing as BadOpenEndsListCreateView but with custom rephrasing.
    """
    authentication_classes = [CustomAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        """Create new bad open ends analysis with custom question rephrasing"""
        try:
            # Validate inputs
            if 'uploaded_file' not in request.data:
                return Response(
                    {"error": "uploaded_file is required"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if 'rephrase_prompt' not in request.data:
                return Response(
                    {"error": "rephrase_prompt is required"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            rephrase_prompt = request.data.get('rephrase_prompt', '').strip()
            if not rephrase_prompt:
                return Response(
                    {"error": "rephrase_prompt cannot be empty"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            serializer = BadOpenEndsCreateSerializer(data=request.data)

            user = request.user
            if not user or not user.is_authenticated:
                logger.warning(f"Unauthenticated access attempt: {user}")
                return Response(
                    {"error": "Authentication required"},
                    status=status.HTTP_401_UNAUTHORIZED
                )
            
            logger.debug(f"User details: {user}")

            # Check if user is superuser/superadmin - allow unlimited processing
            if not (user.is_superuser or user.user_type == "ADMIN"):
                # Check user's company and remaining XML count for regular users
                if not hasattr(user, 'company') or not user.company:
                    return Response(
                        {"error": "User is not associated with any company"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                company = user.company
                count_config = (
                    CountConfiguration.objects
                    .filter(company=company, menu__name='senseKrito')
                    .only('total_count', 'count_used')
                    .first()
                )
                
                if not count_config:
                    logger.error(f"CountConfiguration not found for senseKrito")
                    raise ValueError("CountConfiguration not found for senseKrito")
                
                remaining_count = max(
                    0,
                    (count_config.total_count or 0) - (count_config.count_used or 0)
                )

               
                if remaining_count <= 0:
                    return Response(
                        {
                            "error": "Document limit exceeded",
                            "message": f"Your company has used all {count_config.total_count} conversions. Please contact support to increase your limit.",
                            "total_count": count_config.total_count,
                            "used_count": count_config.count_used,
                            "remaining_count": 0
                        },
                        status=status.HTTP_403_FORBIDDEN
                    )
            else:
                # For superuser/admin, set unlimited remaining count
                remaining_count = 999999

            if serializer.is_valid():
                # Extract file info
                uploaded_file = serializer.validated_data['uploaded_file']
                file_extension = os.path.splitext(uploaded_file.name)[1].lower()

                # Create instance
                instance = serializer.save(
                    file_type=file_extension,
                    created_by=user,
                    status='pending'
                )

                # Start processing with custom rephrasing
                try:
                    self._process_excel_file_with_rephrase(instance, rephrase_prompt)
                except Exception as e:
                    instance.status = 'failed'
                    instance.qa_analysis_report = f"Processing failed: {str(e)}"
                    instance.save()

                return Response(
                    {
                        **BadOpenEndsSerializer(instance).data,
                        'remaining_conversions': remaining_count - 1 if not (user.is_superuser or user.user_type == "ADMIN") else "unlimited"
                    },
                    status=status.HTTP_201_CREATED
                )

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response(
                {'error': f'Request failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _process_excel_file_with_rephrase(self, instance, rephrase_prompt):
        """Process the uploaded Excel file with custom question rephrasing"""
        start_time = time.time()

        try:
            instance.status = 'processing'
            instance.save()

            # Get file path
            file_path = instance.uploaded_file.path

            # Load dataframe from A1 sheet
            try:
                df = pd.read_excel(file_path, sheet_name='A1', engine='openpyxl')
                if df is None or df.empty:
                    raise Exception("A1 sheet is empty or not found")
            except Exception as e:
                raise Exception(f"Failed to load A1 sheet: {str(e)}")

            # Get OpenAI API key
            api_key = getattr(settings, 'OPENAI_API_KEY', None)
            if not api_key:
                logger.error("OpenAI API key not configured in settings")
                raise Exception("OpenAI API key not configured")

            # Load question map from Datamap sheet with custom rephrasing
            try:
                question_map = load_question_map(
                    file_path,
                    sheet_name="Datamap",
                    custom_rephrase_prompt=rephrase_prompt,
                    api_key=api_key
                )
            except Exception as e:
                logger.warning(f"Could not load Datamap sheet: {e}")
                question_map = {}

            # Initialize QA Analyzer with rephrased questions
            try:
                logger.info(f"Initializing QAAnalyzer with {len(question_map)} rephrased questions")
                analyzer = QAAnalyzer(api_key=api_key, batch_size=15, question_map=question_map)
            except Exception as e:
                logger.error(f"QA Analyzer initialization failed: {e}")
                df["QA Flag"] = False
                df["QA Flag %"] = "0%"
                df["QA Reason"] = "Basic analysis only - OpenAI unavailable"
                other_columns = [col for col in df.columns if col not in ['QA Flag', 'QA Flag %', 'QA Reason']]
                new_column_order = ['QA Flag', 'QA Flag %', 'QA Reason'] + other_columns
                df_analyzed = df[new_column_order]
            else:
                # Perform full analysis with rephrased questions
                logger.info("Starting QA analysis with rephrased questions")
                df_analyzed = analyzer.analyze_dataframe(df)
                logger.info("QA analysis completed successfully")

            # Reorder columns
            qa_columns = ['QA Flag', 'QA Flag %', 'QA Reason']
            existing_qa_columns = [col for col in qa_columns if col in df_analyzed.columns]

            if existing_qa_columns:
                other_columns = [col for col in df_analyzed.columns if col not in qa_columns]
                new_column_order = existing_qa_columns + other_columns
                df_analyzed = df_analyzed[new_column_order]

            # Save processed file (same as original method)
            original_file_path = file_path
            self._save_processed_excel_file(instance, df_analyzed, original_file_path)

            # Run AI detection with question_map
            if question_map:
                try:
                    logger.info("🚀 Starting AI-written detection pipeline...")
                    output_path = instance.uploaded_file.path
                    run_ai_written_detection(question_map, output_path, api_key=api_key)
                    logger.info("✅ AI-written detection completed - Row_Level sheet added")

                    # Verify sheets
                    wb = openpyxl.load_workbook(output_path)
                    logger.info(f"📊 Final sheets in file: {wb.sheetnames}")
                    wb.close()
                except Exception as e:
                    logger.error(f"❌ AI-written detection failed: {e}")
                    logger.error(f"Traceback: {traceback.format_exc()}")
            else:
                logger.warning("⚠️ No question map - skipping AI-written detection")

            # Generate statistics and report (same as original)
            FLAGGED_THRESHOLD = 20

            if "QA Flag %" in df_analyzed.columns:
                flagged_count = 0
                for _, row in df_analyzed.iterrows():
                    qa_flag_pct = str(row["QA Flag %"]).replace("%", "").strip()
                    try:
                        pct_value = int(qa_flag_pct)
                        if pct_value >= FLAGGED_THRESHOLD:
                            flagged_count += 1
                    except (ValueError, TypeError):
                        pass
            elif "QA Flag" in df_analyzed.columns:
                flag_counts = df_analyzed["QA Flag"].value_counts()
                flagged_count = flag_counts.get(True, 0)
            else:
                flagged_count = 0

            total_count = len(df_analyzed)
            processing_time = time.time() - start_time

            # Convert to JSON format for storage (same as original method)
            excel_data = []
            for _, row in df_analyzed.iterrows():
                row_data = []
                for col in df_analyzed.columns:
                    cell_value = row[col]
                    if pd.isna(cell_value):
                        cell_value = ""
                    else:
                        cell_value = str(cell_value)

                    # Mark QA columns as read-only
                    is_readonly = col in ['QA Flag', 'QA Flag %', 'QA Reason']
                    row_data.append({
                        'value': cell_value,
                        'readOnly': is_readonly
                    })
                excel_data.append(row_data)

            # Add header row
            header_row = []
            for col in df_analyzed.columns:
                header_row.append({
                    'value': col,
                    'readOnly': True
                })
            excel_data.insert(0, header_row)

            # Generate report
            report = f"""
QA Analysis Report (with Custom Rephrasing)
==========================================
Rephrase Prompt: {rephrase_prompt[:100]}...
Total rows analyzed: {total_count}
Flagged rows (>={FLAGGED_THRESHOLD}%): {flagged_count}
Processing time: {processing_time:.2f} seconds
Questions rephrased: {len(question_map)}
"""

            # Update instance with all data
            instance.excel_data = excel_data
            instance.flagged_rows_count = flagged_count
            instance.total_rows_count = total_count
            instance.processing_time = processing_time
            instance.status = 'completed'
            instance.qa_analysis_report = report

            # Increment company's used XML count only for regular users (not superuser/admin)
            
            if (instance.created_by and
                not (instance.created_by.is_superuser or instance.created_by.user_type == "ADMIN") and
                hasattr(instance.created_by, 'company') and instance.created_by.company):
                company = instance.created_by.company
                updated = (
                    CountConfiguration.objects
                    .filter(company=company, menu__name='senseKrito')
                    .update(count_used=F('count_used') + 1)
                )

                if updated == 0:
                    logger.error(f"CountConfiguration not found for senseKrito")
                    raise ValueError("CountConfiguration not found for senseKrito")
                logger.info(f"Incremented XML count for company {company.name}: {updated.used_count}/{updated.total_count}")

            instance.save()

            logger.info(f"✅ Processing completed with custom rephrasing in {processing_time:.2f}s")

        except Exception as e:
            logger.error(f"Processing error: {str(e)}")
            instance.status = 'failed'
            instance.qa_analysis_report = f"Error: {str(e)}"
            instance.save()
            raise

    def _save_processed_excel_file(self, instance, df_analyzed, original_file_path):
        """Reuse the same save method from BadOpenEndsListCreateView"""
        # Import the method from the parent class
        view = BadOpenEndsListCreateView()
        view._save_processed_excel_file(instance, df_analyzed, original_file_path)


class BadOpenEndsWithMediaRephraseView(BasePermissionMixin, APIView):
    """
    API endpoint for processing Excel files with custom question rephrasing
    using text input combined with transcribed audio/video files.

    Accepts:
    - uploaded_file: Excel file (required)
    - rephrase_prompt: Text prompt for rephrasing (optional)
    - media_file: Audio or video file to transcribe (optional)

    The media file is transcribed to text and merged with rephrase_prompt.
    """
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def post(self, request):
        """Handle POST request with Excel file, optional text prompt, and optional media file"""
        try:
            logger.info("=" * 80)
            logger.info("🎬 NEW REQUEST: Bad Open Ends Analysis with Media Transcription")
            logger.info("=" * 80)

            # Get inputs
            rephrase_prompt = request.data.get('rephrase_prompt', '').strip()
            media_file = request.FILES.get('media_file', None)

            # At least one of rephrase_prompt or media_file must be provided
            if not rephrase_prompt and not media_file:
                return Response(
                    {"error": "Either rephrase_prompt or media_file must be provided"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Transcribe media file if provided
            transcribed_text = ""
            if media_file:
                try:
                    logger.info(f"🎤 Transcribing media file: {media_file.name}")

                    # Save media file temporarily
                    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(media_file.name)[1]) as temp_media:
                        for chunk in media_file.chunks():
                            temp_media.write(chunk)
                        temp_media_path = temp_media.name

                    # Transcribe
                    transcribed_text = transcribe_to_english(temp_media_path)
                    logger.info(f"✅ Transcription completed: {len(transcribed_text)} characters")
                    logger.info(f"📝 Transcribed text preview: {transcribed_text[:200]}...")

                    # Clean up temp file
                    os.unlink(temp_media_path)

                except Exception as e:
                    logger.error(f"❌ Transcription failed: {e}")
                    return Response(
                        {"error": f"Media transcription failed: {str(e)}"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            # Merge transcribed text with rephrase_prompt
            if transcribed_text and rephrase_prompt:
                combined_prompt = f"{rephrase_prompt}\n\nAdditional context from audio/video:\n{transcribed_text}"
                logger.info(f"📝 Combined prompt (text + transcription): {len(combined_prompt)} characters")
            elif transcribed_text:
                combined_prompt = transcribed_text
                logger.info(f"📝 Using only transcribed text: {len(combined_prompt)} characters")
            else:
                combined_prompt = rephrase_prompt
                logger.info(f"📝 Using only text prompt: {len(combined_prompt)} characters")

            # Validate Excel file
            serializer = BadOpenEndsCreateSerializer(data=request.data)

            user = request.user
            if not user or not user.is_authenticated:
                logger.warning(f"Unauthenticated access attempt: {user}")
                return Response(
                    {"error": "Authentication required"},
                    status=status.HTTP_401_UNAUTHORIZED
                )

            # Check if user is superuser/superadmin - allow unlimited processing
            if not (user.is_superuser or user.user_type == "ADMIN"):
                # Check user's company and remaining XML count for regular users
                if not hasattr(user, 'company') or not user.company:
                    return Response(
                        {"error": "User is not associated with any company"},
                        status=status.HTTP_400_BAD_REQUEST
                    )

                company = user.company
                remaining_count = company.xml_count - company.used_xml_count

                if remaining_count <= 0:
                    return Response(
                        {
                            "error": "Document limit exceeded",
                            "message": f"Your company has used all {company.xml_count} XML conversions. Please contact support to increase your limit.",
                            "xml_count": company.xml_count,
                            "used_xml_count": company.used_xml_count,
                            "remaining_count": 0
                        },
                        status=status.HTTP_403_FORBIDDEN
                    )

            if serializer.is_valid():
                # Extract file info
                uploaded_file = serializer.validated_data['uploaded_file']
                file_extension = os.path.splitext(uploaded_file.name)[1].lower()

                # Create instance
                instance = serializer.save(
                    file_type=file_extension,
                    created_by=user,
                    status='pending'
                )

                # Start processing with combined prompt
                try:
                    self._process_excel_file_with_rephrase(instance, combined_prompt)
                except Exception as e:
                    instance.status = 'failed'
                    instance.qa_analysis_report = f"Processing failed: {str(e)}"
                    instance.save()

                return Response(
                    BadOpenEndsSerializer(instance).data,
                    status=status.HTTP_201_CREATED
                )

            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            logger.error(f"Request failed: {str(e)}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            return Response(
                {'error': f'Request failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def _process_excel_file_with_rephrase(self, instance, rephrase_prompt):
        """Reuse the same processing method from BadOpenEndsWithRephraseView"""
        view = BadOpenEndsWithRephraseView()
        view._process_excel_file_with_rephrase(instance, rephrase_prompt)
