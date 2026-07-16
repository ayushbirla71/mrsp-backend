from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import permissions, serializers
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from .models import AudioTranscription
from accounts.client.v1.utils.auth_utils import CustomAuthentication
import os
import logging
import threading

logger = logging.getLogger(__name__)

# Supported audio/video file extensions
SUPPORTED_EXTENSIONS = ['.mp3', '.mp4', '.wav', '.webm', '.m4a', '.ogg', '.flac', '.mpeg', '.mpga']


def process_transcription_async(transcription_id):
    """
    Background function to process audio/video transcription asynchronously
    """
    try:
        transcription = AudioTranscription.objects.get(id=transcription_id)
        transcription.status = 'processing'
        transcription.save()

        logger.info(f"Starting async transcription for file: {transcription.uploaded_file.path}")

        # Import the transcribe function
        from .transcribe import transcribe_to_english

        # Process the transcription
        transcribed_text = transcribe_to_english(transcription.uploaded_file.path)

        # Update the transcription record
        transcription.transcribed_text = transcribed_text
        transcription.status = 'completed'
        transcription.save()

        logger.info(f"Transcription completed successfully: {transcription.id}")

    except AudioTranscription.DoesNotExist:
        logger.error(f"Transcription record not found: {transcription_id}")
    except Exception as e:
        print(f"Async transcription error: {str(e)}")
        logger.error(f"Async transcription error: {str(e)}")
        try:
            transcription = AudioTranscription.objects.get(id=transcription_id)
            transcription.status = 'failed'

            # Handle specific errors with user-friendly messages
            error_msg = str(e)
            if 'insufficient_quota' in error_msg or 'quota' in error_msg.lower():
                user_friendly_error = """OpenAI API quota exceeded. This means:
1. Your OpenAI account has reached its usage limit
2. Your billing method may need to be updated
3. You may need to add credits to your account

Please check your OpenAI account at https://platform.openai.com/account/billing"""
            elif 'api_key' in error_msg.lower():
                user_friendly_error = "OpenAI API configuration issue. Please contact support."
            elif 'timeout' in error_msg.lower():
                user_friendly_error = "Processing timeout. Please try with a smaller file."
            else:
                user_friendly_error = f"Transcription failed: {error_msg}"

            transcription.error_message = user_friendly_error
            transcription.save()
        except Exception as save_error:
            logger.error(f"Failed to save error state: {str(save_error)}")


class AudioUploadAPIView(APIView):
    """
    API endpoint for uploading audio/video files for transcription
    Authentication required
    """
    # permission_classes = [permissions.IsAuthenticated]
    # authentication_classes = [CustomAuthentication]
    # parser_classes = (MultiPartParser, FormParser)

    # No authentication required : Postman / test / development
    permission_classes = [AllowAny]
    authentication_classes = []
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        try:
            # user = request.user
            # if not user or not user.is_authenticated:
            #     return Response(
            #         {"error": "Authentication required"},
            #         status=status.HTTP_401_UNAUTHORIZED
            #     )

            if 'file' not in request.FILES:
                return Response(
                    {'error': 'No file provided'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            uploaded_file = request.FILES['file']

            # Validate file type
            file_extension = os.path.splitext(uploaded_file.name)[1].lower()
            if file_extension not in SUPPORTED_EXTENSIONS:
                return Response(
                    {'error': f'Unsupported file format. Supported formats: {", ".join(SUPPORTED_EXTENSIONS)}'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Create transcription record
            transcription = AudioTranscription.objects.create(
                original_filename=uploaded_file.name,
                file_type=file_extension[1:],  # Remove the dot
                uploaded_file=uploaded_file,
                status='pending',
                # created_by=user
            )

            # Start async processing
            thread = threading.Thread(
                target=process_transcription_async,
                args=(transcription.id,)
            )
            thread.daemon = True
            thread.start()

            return Response({
                'transcription_id': str(transcription.id),
                'filename': uploaded_file.name,
                'status': 'pending',
                'message': 'File uploaded successfully. Transcription started.',
                'polling_url': f'/wisper/status/{transcription.id}/',
                'estimated_time': '1-5 minutes'
            }, status=status.HTTP_202_ACCEPTED)

        except Exception as e:
            return Response(
                {'error': f'Upload failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class TranscriptionStatusAPIView(APIView):
    """
    API endpoint to check transcription status
    """

    def get(self, request, transcription_id):
        try:
            transcription = get_object_or_404(AudioTranscription, id=transcription_id)

            response_data = {
                'transcription_id': str(transcription.id),
                'filename': transcription.original_filename,
                'status': transcription.status,
                'created_at': transcription.created_at,
                'updated_at': transcription.updated_at,
            }

            if transcription.status == 'pending':
                response_data['message'] = 'File is queued for transcription'
                response_data['estimated_time'] = '1-5 minutes'
            elif transcription.status == 'processing':
                response_data['message'] = 'File is currently being transcribed'
                response_data['estimated_time'] = '1-3 minutes remaining'
            elif transcription.status == 'failed':
                response_data['error_message'] = transcription.error_message
                response_data['message'] = 'Transcription failed'
            elif transcription.status == 'completed':
                response_data['text_available'] = True
                response_data['message'] = 'Transcription completed successfully'
                response_data['download_url'] = f'/wisper/download/{transcription.id}/'
                response_data['text_url'] = f'/wisper/text/{transcription.id}/'

            return Response(response_data, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {'error': f'Failed to get status: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class GetTranscribedTextAPIView(APIView):
    """
    API endpoint to get transcribed text
    """

    def get(self, request, transcription_id):
        try:
            transcription = get_object_or_404(AudioTranscription, id=transcription_id)

            if transcription.status == 'failed':
                return Response(
                    {'error': 'Transcription failed', 'error_message': transcription.error_message},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if transcription.status in ['pending', 'processing']:
                return Response(
                    {'error': 'Transcription not completed yet', 'status': transcription.status},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not transcription.transcribed_text:
                return Response(
                    {'error': 'No transcribed text available'},
                    status=status.HTTP_404_NOT_FOUND
                )

            return Response({
                'transcription_id': str(transcription.id),
                'filename': transcription.original_filename,
                'transcribed_text': transcription.transcribed_text,
                'status': transcription.status
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response(
                {'error': f'Failed to get transcribed text: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class DownloadTranscribedTextAPIView(APIView):
    """
    API endpoint to download the transcribed text as a .txt file
    """

    def get(self, request, transcription_id):
        try:
            transcription = get_object_or_404(AudioTranscription, id=transcription_id)

            if transcription.status in ['failed', 'processing', 'pending']:
                return Response(
                    {'error': 'Transcription not completed yet'},
                    status=status.HTTP_400_BAD_REQUEST
                )

            if not transcription.transcribed_text:
                return Response(
                    {'error': 'No transcribed text available'},
                    status=status.HTTP_404_NOT_FOUND
                )

            # Create HTTP response with text content
            response = HttpResponse(
                transcription.transcribed_text,
                content_type='text/plain'
            )

            # Set filename for download
            base_filename = os.path.splitext(transcription.original_filename)[0]
            output_filename = base_filename + '.txt'

            response['Content-Disposition'] = f'attachment; filename="{output_filename}"'

            return response

        except Exception as e:
            return Response(
                {'error': f'Download failed: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AudioTranscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AudioTranscription
        fields = "__all__"


class TranscriptionListAPIView(APIView):
    """
    API endpoint to list all transcriptions for a user
    """
    # permission_classes = [permissions.IsAuthenticated]
    # authentication_classes = [CustomAuthentication]

    # No authentication required : Postman / test / development
    permission_classes = [AllowAny]
    authentication_classes = []
    parser_classes = (MultiPartParser, FormParser)

    def get(self, request):
        user = request.user
        queryset = AudioTranscription.objects.all()

        # if user.user_type == "TEAM":
        #     queryset = queryset.filter(created_by=user)
        # elif user.user_type == "PROJECT_MANAGER":
        #     queryset = queryset.filter(created_by__company=user.company)
        # elif user.is_superuser or user.user_type == "ADMIN":
        #     pass
        # else:
        #     queryset = queryset.filter(created_by=user)

        serializer = AudioTranscriptionSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, pk):
        transcription = get_object_or_404(AudioTranscription, pk=pk)
        transcription.delete()
        return Response({'message': 'Deleted successfully.'}, status=status.HTTP_204_NO_CONTENT)
