from django.urls import path
from .views import (
    AudioUploadAPIView,
    TranscriptionStatusAPIView,
    GetTranscribedTextAPIView,
    DownloadTranscribedTextAPIView,
    TranscriptionListAPIView,
)

urlpatterns = [
    path('upload/', AudioUploadAPIView.as_view(), name='audio_upload'),
    path('status/<uuid:transcription_id>/', TranscriptionStatusAPIView.as_view(), name='transcription_status'),
    path('text/<uuid:transcription_id>/', GetTranscribedTextAPIView.as_view(), name='get_transcribed_text'),
    path('download/<uuid:transcription_id>/', DownloadTranscribedTextAPIView.as_view(), name='download_transcribed_text'),
    path('all-transcriptions/', TranscriptionListAPIView.as_view(), name='transcription_list'),
    path('transcriptions/<str:pk>/', TranscriptionListAPIView.as_view(), name='transcription_delete'),
]