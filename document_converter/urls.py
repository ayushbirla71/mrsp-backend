from django.urls import path
from .views import (
    DocumentUploadAPIView,
    ConversionStatusAPIView,
    DownloadXMLAPIView,
    GetXMLContentAPIView,
    UpdateXMLContentAPIView,
    DocumentPreviewAPIView,
    DocumentConversionListAPIView,
    CompanyXMLCountAPIView,
    ChatbotAPIView,
)

urlpatterns = [
    path('upload/', DocumentUploadAPIView.as_view(), name='document_upload'),
    path('status/<uuid:conversion_id>/', ConversionStatusAPIView.as_view(), name='conversion_status'),
    path('download/<uuid:conversion_id>/', DownloadXMLAPIView.as_view(), name='download_xml'),
    path('xml/<uuid:conversion_id>/', GetXMLContentAPIView.as_view(), name='get_xml_content'),
    path('xml/<uuid:conversion_id>/update/', UpdateXMLContentAPIView.as_view(), name='update_xml_content'),
    path('preview/<uuid:conversion_id>/', DocumentPreviewAPIView.as_view(), name='document_preview'),
    path('all-conversions/', DocumentConversionListAPIView.as_view(), name='document_conversion_list'),
    path('conversions/<str:pk>/', DocumentConversionListAPIView.as_view()),
    path('<str:menu_name>/company-counts/', CompanyXMLCountAPIView.as_view(), name='company_xml_counts'),
    path('chatbot/', ChatbotAPIView.as_view(), name='chatbot_api'),
]
