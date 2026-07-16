from django.urls import path
from . import views

urlpatterns = [
    # Main translation endpoints
    path('', views.TranslationListCreateView.as_view(), name='translation_list_create'),
    path('<uuid:pk>/', views.TranslationDetailView.as_view(), name='translation_detail'),
    
    # Translation actions
    path('<uuid:pk>/retranslate/', views.RetranslateView.as_view(), name='retranslate'),
    path('<uuid:pk>/download/', views.DownloadTranslatedFileView.as_view(), name='download_translated_file'),
    
    # Task monitoring
    path('task-status/<str:task_id>/', views.TranslationTaskStatusView.as_view(), name='translation_task_status'),
    
    # Utility endpoints
    path('languages/', views.TranslationLanguagesView.as_view(), name='supported_languages'),
]
