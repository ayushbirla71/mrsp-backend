from django.shortcuts import get_object_or_404
from django.core.files.storage import default_storage
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
import os
import tempfile
import pandas as pd

from .models import DocumentValidation
from .serializers import DocumentValidationSerializer
from .validation_rules import SurveyValidator


class DocumentValidationPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100


class DocumentValidationListCreateView(APIView):
    """List all validations or create a new one"""
    
    def get(self, request):
        validations = DocumentValidation.objects.all()
        
        # Apply filters
        status_filter = request.GET.get('status')
        if status_filter:
            validations = validations.filter(status=status_filter)
        
        assigned_user = request.GET.get('assigned_user')
        if assigned_user:
            validations = validations.filter(assigned_user=assigned_user)
        
        search = request.GET.get('search')
        if search:
            validations = validations.filter(validation_title__icontains=search)
        
        # Pagination
        paginator = DocumentValidationPagination()
        paginated_validations = paginator.paginate_queryset(validations, request)
        serializer = DocumentValidationSerializer(paginated_validations, many=True)
        
        return paginator.get_paginated_response(serializer.data)
    
    def post(self, request):
        serializer = DocumentValidationSerializer(data=request.data)
        if serializer.is_valid():
            validation = serializer.save()
            
            # Process validation if Excel file is provided
            if validation.excel_file:
                try:
                    validation.is_processing = True
                    validation.status = 'IN_PROGRESS'
                    validation.save()
                    
                    # Process the validation
                    result = self.process_validation(validation)
                    
                    # Update validation with results
                    validation.validation_report = result['report']
                    validation.validation_errors = result['validation_errors']
                    validation.total_errors = result['total_errors']
                    validation.users_with_errors = result['users_with_errors']
                    validation.validation_rules = result['validation_rules']
                    validation.status = 'COMPLETED'
                    validation.is_processing = False
                    validation.save()
                    
                except Exception as e:
                    validation.status = 'FAILED'
                    validation.is_processing = False
                    validation.validation_report = f"Error during validation: {str(e)}"
                    validation.save()
                    
                    return Response({
                        'message': 'Validation created but processing failed',
                        'error': str(e),
                        'results': DocumentValidationSerializer(validation).data
                    }, status=status.HTTP_201_CREATED)
            
            return Response({
                'message': 'Document validation created successfully',
                'results': DocumentValidationSerializer(validation).data
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    def process_validation(self, validation_instance):
        """Process validation using the SurveyValidator"""
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as temp_file:
            validation_instance.excel_file.seek(0)
            temp_file.write(validation_instance.excel_file.read())
            temp_file_path = temp_file.name
        
        try:
            validator = SurveyValidator(temp_file_path)
            result = validator.run_validation(
                use_ai=validation_instance.use_ai_report,
                debug=False
            )
            return result
        finally:
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)


class DocumentValidationDetailView(APIView):
    """Retrieve, update or delete a validation"""
    
    def get_object(self, pk):
        return get_object_or_404(DocumentValidation, pk=pk)
    
    def get(self, request, pk):
        validation = self.get_object(pk)
        serializer = DocumentValidationSerializer(validation)
        return Response({
            'message': 'Document validation retrieved successfully',
            'results': serializer.data
        })
    
    def put(self, request, pk):
        validation = self.get_object(pk)
        serializer = DocumentValidationSerializer(validation, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response({
                'message': 'Document validation updated successfully',
                'results': DocumentValidationSerializer(validation).data
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    def delete(self, request, pk):
        validation = self.get_object(pk)
        validation.delete()
        return Response({
            'message': 'Document validation deleted successfully'
        }, status=status.HTTP_204_NO_CONTENT)


class ReprocessValidationView(APIView):
    """Reprocess a validation"""
    
    def post(self, request, pk):
        validation = get_object_or_404(DocumentValidation, pk=pk)
        
        if not validation.excel_file:
            return Response({
                'message': 'No Excel file found for reprocessing'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            validation.is_processing = True
            validation.status = 'IN_PROGRESS'
            validation.save()
            
            # Process the validation
            result = self.process_validation(validation)
            
            # Update validation with results
            validation.validation_report = result['report']
            validation.validation_errors = result['validation_errors']
            validation.total_errors = result['total_errors']
            validation.users_with_errors = result['users_with_errors']
            validation.validation_rules = result['validation_rules']
            validation.status = 'COMPLETED'
            validation.is_processing = False
            validation.save()
            
            return Response({
                'message': 'Validation reprocessed successfully',
                'results': DocumentValidationSerializer(validation).data
            })
            
        except Exception as e:
            validation.status = 'FAILED'
            validation.is_processing = False
            validation.validation_report = f"Error during reprocessing: {str(e)}"
            validation.save()
            
            return Response({
                'message': 'Reprocessing failed',
                'error': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def process_validation(self, validation_instance):
        """Process validation using the SurveyValidator"""
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as temp_file:
            validation_instance.excel_file.seek(0)
            temp_file.write(validation_instance.excel_file.read())
            temp_file_path = temp_file.name
        
        try:
            validator = SurveyValidator(temp_file_path)
            result = validator.run_validation(
                use_ai=validation_instance.use_ai_report,
                debug=False
            )
            return result
        finally:
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)


class ExcelDataView(APIView):
    """Get Excel data for viewing/editing"""
    
    def get(self, request, pk):
        validation = get_object_or_404(DocumentValidation, pk=pk)
        
        if not validation.excel_file and not validation.excel_data:
            return Response({
                'message': 'No Excel file or data found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        if validation.excel_data:
            return Response({
                'message': 'Excel data retrieved successfully',
                'results': {
                    'excel_data': validation.excel_data,
                    'validation_id': validation.id
                }
            })
        
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as temp_file:
                validation.excel_file.seek(0)
                temp_file.write(validation.excel_file.read())
                temp_file_path = temp_file.name
            
            df = pd.read_excel(temp_file_path)
            excel_data = []
            headers = df.columns.tolist()
            
            header_row = [{'value': str(header), 'readOnly': False} for header in headers]
            excel_data.append(header_row)
            
            for _, row in df.iterrows():
                data_row = [{'value': str(val) if pd.notna(val) else '', 'readOnly': False} for val in row]
                excel_data.append(data_row)
            
            validation.excel_data = excel_data
            validation.save()
            
            return Response({
                'message': 'Excel data parsed and retrieved successfully',
                'results': {
                    'excel_data': excel_data,
                    'validation_id': validation.id
                }
            })
            
        except Exception as e:
            return Response({
                'message': 'Failed to parse Excel file',
                'error': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        finally:
            if 'temp_file_path' in locals() and os.path.exists(temp_file_path):
                os.unlink(temp_file_path)


class UpdateExcelDataView(APIView):
    """Update Excel data"""
    
    def put(self, request, pk):
        validation = get_object_or_404(DocumentValidation, pk=pk)
        
        excel_data = request.data.get('excel_data')
        if not excel_data:
            return Response({
                'message': 'Excel data is required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            validation.excel_data = excel_data
            validation.save()
            
            return Response({
                'message': 'Excel data updated successfully',
                'results': DocumentValidationSerializer(validation).data
            })
            
        except Exception as e:
            return Response({
                'message': 'Failed to update Excel data',
                'error': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ExportExcelFileView(APIView):
    """Export updated Excel data as downloadable file"""
    
    def post(self, request, pk):
        validation = get_object_or_404(DocumentValidation, pk=pk)
        
        if not validation.excel_data:
            return Response({
                'message': 'No Excel data found to export'
            }, status=status.HTTP_404_NOT_FOUND)
        
        try:
            excel_data = validation.excel_data
            headers = [cell['value'] for cell in excel_data[0]]
            
            data_rows = []
            for row in excel_data[1:]:
                data_row = [cell['value'] for cell in row]
                data_rows.append(data_row)
            
            df = pd.DataFrame(data_rows, columns=headers)
            
            with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as temp_file:
                df.to_excel(temp_file.name, index=False)
                temp_file_path = temp_file.name
            
            filename = f"validation_{validation.id}_updated.xlsx"
            file_path = f"validation_exports/{filename}"
            
            with open(temp_file_path, 'rb') as temp_f:
                saved_path = default_storage.save(file_path, temp_f)
            
            file_url = default_storage.url(saved_path)
            
            return Response({
                'message': 'Excel file exported successfully',
                'results': {
                    'download_url': file_url,
                    'filename': filename
                }
            })
            
        except Exception as e:
            return Response({
                'message': 'Failed to export Excel file',
                'error': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        finally:
            if 'temp_file_path' in locals() and os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
