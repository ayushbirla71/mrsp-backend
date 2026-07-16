from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser
from django.http import HttpResponse, FileResponse
from django.shortcuts import get_object_or_404
from django.conf import settings
from .models import DocumentConversion
from rest_framework import serializers
import os
import logging
import threading
import mimetypes
from django.utils import timezone
from django.contrib.auth import get_user_model
from accounts.models import CountConfiguration
from django.db.models import F

logger = logging.getLogger(__name__)

def process_document_async(conversion_id,script_type):
    """
    Background function to process document asynchronously
    """
    try:
        conversion = DocumentConversion.objects.get(id=conversion_id)
        conversion.status = 'processing'
        conversion.save()

        logger.info(f"Starting async processing for document: {conversion.uploaded_file.path}")

        # Import here to avoid circular imports
        from .document_processor import process_document

        # Process the document
        xml_content = process_document(conversion.uploaded_file.path, conversion.file_type,script_type)

        # Update the conversion record
        conversion.xml_content = xml_content
        conversion.status = 'completed'
        conversion.save()

        # Increment company's used XML count only for regular users (not superuser/admin)
        if (conversion.created_by and 
            not (conversion.created_by.is_superuser or conversion.created_by.user_type == "ADMIN") and
            hasattr(conversion.created_by, 'company') and conversion.created_by.company):
            company = conversion.created_by.company
            updated = (
                CountConfiguration.objects
                .filter(company=company, menu__name='scriptKrito')
                .update(count_used=F('count_used') + 1)
            )

            if updated == 0:
                logger.error(f"CountConfiguration not found for scriptKrito")
                raise ValueError("CountConfiguration not found for scriptKrito")
            
            logger.info(f"Incremented XML count for company {company.name}: {company.used_xml_count}/{company.xml_count}")

        logger.info(f"Document processed successfully: {conversion.id}")

    except DocumentConversion.DoesNotExist:
        logger.error(f"Conversion record not found: {conversion_id}")
    except Exception as e:
        logger.error(f"Async document processing error: {str(e)}")
        try:
            conversion = DocumentConversion.objects.get(id=conversion_id)
            conversion.status = 'failed'

            # Handle specific errors with user-friendly messages
            error_msg = str(e)
            if 'insufficient_quota' in error_msg or 'quota' in error_msg.lower():
                user_friendly_error = """OpenAI API quota exceeded. This means:
1. Your OpenAI account has reached its usage limit
2. Your billing method may need to be updated
3. You may need to add credits to your account

Please check your OpenAI account at https://platform.openai.com/account/billing
For now, you can use Demo Mode to test the functionality."""
            elif 'api_key' in error_msg.lower():
                user_friendly_error = "OpenAI API configuration issue. Please contact support."
            elif 'timeout' in error_msg.lower():
                user_friendly_error = "Processing timeout. Please try with a smaller document."
            else:
                user_friendly_error = f"Document processing failed: {error_msg}"

            conversion.error_message = user_friendly_error
            conversion.save()
        except Exception as save_error:
            logger.error(f"Failed to save error state: {str(save_error)}")

# from rest_framework.permissions import IsAuthenticated
# from rest_framework.authentication import SessionAuthentication, BasicAuthentication
# from rest_framework_simplejwt.authentication import JWTAuthentication  # if using JWT
from accounts.client.v1.utils.auth_utils import CustomAuthentication
from rest_framework import permissions

class DocumentUploadAPIView(APIView):
    """
    API endpoint for uploading documents for conversion
    No authentication required
    """

    # authentication_classes = [SessionAuthentication, BasicAuthentication]  # choose what you use
    # permission_classes = [IsAuthenticated]

    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        try:
            user = request.user
            if not user or not user.is_authenticated:
                print(user , "------user no details")
                return Response(
                    {"error": "Authentication required"},
                    status=status.HTTP_401_UNAUTHORIZED
                )
            
            print(user , "------user details")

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
                    .filter(company=company, menu__name='scriptKrito')
                    .only('total_count', 'count_used')
                    .first()
                )

                if not count_config:
                    logger.error(f"CountConfiguration not found for scriptKrito")
                    raise ValueError("CountConfiguration not found for scriptKrito")
                
                remaining_count = max(
                    0,
                    (count_config.total_count or 0) - (count_config.count_used or 0)
                )
                
                if remaining_count <= 0:
                    return Response(
                        {
                            "error": "XML conversion limit exceeded",
                            "message": f"Your company has used all {count_config.total_count} XML conversions. Please contact support to increase your limit.",
                            "xml_count": count_config.total_count,
                            "used_xml_count": count_config.count_used,
                            "remaining_count": 0
                        },
                        status=status.HTTP_403_FORBIDDEN
                    )
            else:
                # For superuser/admin, set unlimited remaining count
                remaining_count = 999999

            if 'file' not in request.FILES:
                return Response(
                    {'error': 'No file provided'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            uploaded_file = request.FILES['file']

            # Validate file type
            file_extension = os.path.splitext(uploaded_file.name)[1].lower()
            if file_extension not in ['.docx', '.pdf']:
                return Response(
                    {'error': 'Only DOCX and PDF files are supported'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Get script_type from request data
            script_type = request.data.get('script_type', 'decipher')  # default to 'decipher' if not passed
            logger.info(f"Received script_type: {script_type}")
            logger.info(f"Request data: {request.data}")

            # Create conversion record
            conversion = DocumentConversion.objects.create(
                original_filename=uploaded_file.name,
                file_type=file_extension[1:],  # Remove the dot
                uploaded_file=uploaded_file,
                status='pending',
                script_type=script_type,
                created_by = user
            )
            logger.info(f"Created conversion with script_type: {conversion.script_type}")

            # Check for demo mode
            demo_mode = request.GET.get('demo', 'false').lower() == 'true'

            if demo_mode:
                # Generate demo XML content immediately
                xml_content = f"""<html label="intro">
<radio label="Q1">
    <title>Sample question extracted from {conversion.original_filename}</title>
    <row label="r1" value="1">This</row>
    <row label="r2" value="2">is </row>
    <row label="r3" value="3">Test XML</row>
    <row label="r4" value="4">Generated in Demo Mode</row>
</radio>
<suspend/>

<text label="Q2">
    <title>Please provide additional comments:</title>
</text>
<suspend/>
</html>"""
                conversion.xml_content = xml_content
                conversion.status = 'completed'
                conversion.save()

                return Response({
                    'conversion_id': str(conversion.id),
                    'filename': uploaded_file.name,
                    'status': conversion.status,
                    'message': 'Demo file processed successfully.',
                    'demo_mode': True
                }, status=status.HTTP_201_CREATED)
            else:
                # Start async processing for real documents
                print("SCRIPT TYPE------------------->",script_type)
                thread = threading.Thread(
                    target=process_document_async,
                    args=(conversion.id, script_type)
                )
                thread.daemon = True
                thread.start()

                # Return immediately with pending status
                return Response({
                    'conversion_id': str(conversion.id),
                    'filename': uploaded_file.name,
                    'status': 'pending',
                    'message': 'File uploaded successfully. Processing started.',
                    'polling_url': f'/document_converter/status/{conversion.id}/',
                    'estimated_time': '2-5 minutes',
                    'remaining_conversions': remaining_count - 1 if not (user.is_superuser or user.user_type == "ADMIN") else "unlimited"
                }, status=status.HTTP_202_ACCEPTED)

        except Exception as e:
            return Response(
                {'error': f'Upload failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class ConversionStatusAPIView(APIView):
    """
    API endpoint to check conversion status
    No authentication required
    """

    def get(self, request, conversion_id):
        try:
            conversion = get_object_or_404(DocumentConversion, id=conversion_id)

            response_data = {
                'conversion_id': str(conversion.id),
                'filename': conversion.original_filename,
                'status': conversion.status,
                'script_type': conversion.script_type,
                'created_at': conversion.created_at,
                'updated_at': conversion.updated_at,
            }

            # Add status-specific information
            if conversion.status == 'pending':
                response_data['message'] = 'Document is queued for processing'
                response_data['estimated_time'] = '2-5 minutes'
            elif conversion.status == 'processing':
                response_data['message'] = 'Document is currently being processed'
                response_data['estimated_time'] = '1-3 minutes remaining'
            elif conversion.status == 'failed':
                response_data['error_message'] = conversion.error_message
                response_data['message'] = 'Processing failed'
            elif conversion.status == 'completed':
                response_data['xml_available'] = True
                response_data['message'] = 'Processing completed successfully'
                response_data['download_url'] = f'/document_converter/download/{conversion.id}/'
                response_data['preview_url'] = f'/document_converter/xml/{conversion.id}/'

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {'error': f'Failed to get status: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class DownloadXMLAPIView(APIView):
    """
    API endpoint to download the generated XML
    No authentication required
    """

    def get(self, request, conversion_id):
        try:
            conversion = get_object_or_404(DocumentConversion, id=conversion_id)

            if conversion.status in ['failed','processing','pending']:
                return Response(
                    {'error': 'Conversion not completed yet'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not conversion.xml_content:
                return Response(
                    {'error': 'No XML content available'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Create HTTP response with XML content
            response = HttpResponse(
                conversion.xml_content,
                content_type='application/xml'
            )

            # Set filename for download - use .mdd extension for Dimensions, .xml for Decipher
            base_filename = os.path.splitext(conversion.original_filename)[0]
            logger.info(f"Download - Conversion ID: {conversion.id}, script_type: {conversion.script_type}")

            if conversion.script_type == 'dimensions':
                output_filename = base_filename + '.mdd'
                logger.info(f"Using .mdd extension for Dimensions")
            else:
                output_filename = base_filename + '.xml'
                logger.info(f"Using .xml extension for Decipher")

            response['Content-Disposition'] = f'attachment; filename="{output_filename}"'

            return response

        except Exception as e:
            return Response(
                {'error': f'Download failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class GetXMLContentAPIView(APIView):
    """
    API endpoint to get XML content for preview
    No authentication required
    """

    def get(self, request, conversion_id):
        try:
            conversion = get_object_or_404(DocumentConversion, id=conversion_id)

            if conversion.status in ['failed'] :
                return Response(
                    {'error': 'Conversion not completed yet'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not conversion.xml_content:
                return Response(
                    {'error': 'No XML content available'},
                    status=status.HTTP_404_NOT_FOUND
                )

            return Response({
                'conversion_id': str(conversion.id),
                'filename': conversion.original_filename,
                'xml_content': conversion.xml_content,
                'status': conversion.status,
                'script_type': conversion.script_type
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {'error': f'Failed to get XML content: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class UpdateXMLContentAPIView(APIView):
    """
    API endpoint to update XML content
    No authentication required
    """

    def put(self, request, conversion_id):
        try:
            conversion = get_object_or_404(DocumentConversion, id=conversion_id)

            if conversion.status != 'completed':
                return Response(
                    {'error': 'Cannot update XML content for incomplete conversion'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            xml_content = request.data.get('xml_content')
            if not xml_content:
                return Response(
                    {'error': 'XML content is required'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Update the XML content
            conversion.xml_content = xml_content
            conversion.save()

            return Response({
                'conversion_id': str(conversion.id),
                'message': 'XML content updated successfully',
                'status': 'success'
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {'error': f'Failed to update XML content: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class DocumentPreviewAPIView(APIView):
    """
    API endpoint to serve the original uploaded document for preview
    No authentication required
    """

    def get(self, request, conversion_id):
        try:
            conversion = get_object_or_404(DocumentConversion, id=conversion_id)

            # Check if file exists
            if not conversion.uploaded_file or not os.path.exists(conversion.uploaded_file.path):
                return Response(
                    {'error': 'Original document file not found'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Get the file path
            file_path = conversion.uploaded_file.path

            # Determine content type
            content_type, _ = mimetypes.guess_type(file_path)
            if not content_type:
                if conversion.file_type == 'docx':
                    content_type = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
                elif conversion.file_type == 'pdf':
                    content_type = 'application/pdf'
                else:
                    content_type = 'application/octet-stream'

            # Return the file
            response = FileResponse(
                open(file_path, 'rb'),
                content_type=content_type
            )

            # Set headers for proper display
            response['Content-Disposition'] = f'inline; filename="{conversion.original_filename}"'
            response['Access-Control-Allow-Origin'] = '*'
            response['Access-Control-Allow-Headers'] = '*'

            return response

        except Exception as e:
            logger.error(f"Error serving document preview: {str(e)}")
            return Response(
                {'error': f'Failed to serve document: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

class DocumentConversionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentConversion
        fields = "__all__"

class DocumentConversionListAPIView(APIView):
    def get(self, request):

        user = request.user
        queryset = DocumentConversion.objects.all()

        if user.user_type == "TEAM":
            queryset = queryset.filter(created_by = user)
        elif user.user_type == "PROJECT_MANAGER":
            queryset = queryset.filter(created_by__company=user.company)
        elif user.is_superuser or user.user_type == "ADMIN":
           pass
        else:
            queryset = queryset.filter(created_by=user)

        serializer = DocumentConversionSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, pk):
        conversion = get_object_or_404(DocumentConversion, pk=pk)
        serializer = DocumentConversionSerializer(conversion, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, pk):
        conversion = get_object_or_404(DocumentConversion, pk=pk)
        conversion.delete()
        return Response({'message': 'Deleted successfully.'}, status=status.HTTP_204_NO_CONTENT)

# api_key = "openai-key-aA5HPRqzPqufP1gsq29Hsvt2bWt7KLTulVc9vwCPnYXXVgwEPfnRoA"

# OPENAI STATUS API - COMMENTED OUT FOR PRODUCTION
# class OpenAIStatusAPIView(APIView):
#     """
#     API endpoint to check OpenAI API status
#     No authentication required
#     """

#     def get(self, request):
#         try:
#             from openai import OpenAI
#             from django.conf import settings

#             client = OpenAI(api_key=api_key)

#             # Test with a minimal request
#             response = client.chat.completions.create(
#                 model='gpt-4o',
#                 messages=[{'role': 'user', 'content': 'Test'}],
#                 max_tokens=1
#             )

#             return Response({
#                 'status': 'success',
#                 'message': 'OpenAI API is working correctly',
#                 'model': 'gpt-4o'
#             }, status=status.HTTP_200_OK)

#         except Exception as e:
#             error_msg = str(e)
#             if 'insufficient_quota' in error_msg or 'quota' in error_msg.lower():
#                 return Response({
#                     'status': 'quota_exceeded',
#                     'message': 'OpenAI API quota exceeded',
#                     'details': 'Please check your OpenAI account billing at https://platform.openai.com/account/billing',
#                     'suggestion': 'Use Demo Mode for testing'
#                 }, status=status.HTTP_402_PAYMENT_REQUIRED)
#             else:
#                 return Response({
#                     'status': 'error',
#                     'message': f'OpenAI API error: {error_msg}'
#                 }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class CompanyXMLCountAPIView(APIView):
    """
    API endpoint to get company XML counts
    Authentication required
    """
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]

    def get(self, request, menu_name):
        try:
            user = request.user
            if not menu_name:
                return Response(
                    {"error": "Menu name is required in url like /api/document-converter/scriptKrito/company-counts/"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not user or not user.is_authenticated:
                return Response(
                    {"error": "Authentication required"},
                    status=status.HTTP_401_UNAUTHORIZED
                )

            # For superuser/admin, return unlimited counts
            if user.is_superuser or user.user_type == "ADMIN":
                return Response({
                    'company_name': 'Admin Account',
                    'total_count': 999999,
                    'used_count': 0,
                    'remaining_count': 999999
                }, status=status.HTTP_200_OK)

            # Get user's company for regular users
            if not hasattr(user, 'company') or not user.company:
                return Response(
                    {"error": "User is not associated with any company"},
                    status=status.HTTP_400_BAD_REQUEST
                )

            company = user.company
            count_config = (
                CountConfiguration.objects
                .filter(company=company, menu__name=menu_name)
                .only('total_count', 'count_used')
                .first()
            )
            remaining_count = max(
                0,
                (count_config.total_count or 0) - (count_config.count_used or 0)
            )
            if not count_config:
                raise ValueError("CountConfiguration not found for kritoCoder")

            return Response({
                'company_name': company.name,
                'total_count': count_config.total_count,
                'used_count': count_config.count_used,
                'remaining_count': remaining_count
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {'error': f'Failed to get company counts: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class ChatbotAPIView(APIView):
    """
    API endpoint for chatbot XML conversion
    No authentication required
    """
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        """
        Convert survey text to XML using chatbot_api

        Request body:
        {
            "survey_text": "Your survey text here",
            "model": "ft:gpt-4o-2024-08-06:demokrito:xml-gpt-4o-markdown:Bvaj4n8V" (optional)
        }
        """
        try:
            survey_text = request.data.get('survey_text')
            model = request.data.get('model', 'ft:gpt-4o-2024-08-06:demokrito:xml-gpt-4o-markdown:Bvaj4n8V')

            if not survey_text:
                return Response(
                    {'error': 'survey_text is required'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            logger.info(f"Chatbot API called with survey_text length: {len(survey_text)}")

            # Import chatbot_api function
            from .v1_xml_post_processor import chatbot_api

            # Process the survey text
            xml_output = chatbot_api(survey_text, model=model)

            logger.info("Chatbot API processing completed successfully")

            return Response({
                'xml_output': xml_output,
                'status': 'success'
            }, status=status.HTTP_200_OK)

        except Exception as e:
            logger.error(f"Chatbot API error: {str(e)}", exc_info=True)
            return Response(
                {'error': f'Failed to process survey text: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
