from django.urls import path
from .views import (
    FeedbackAnalysisListCreateView,
    FeedbackAnalysisDetailView,
    ReanalyzeView,
    DownloadAnalyzedFileView,
    FeedbackAnalysisStatsView
)

urlpatterns = [
    # Main CRUD operations
    path('', FeedbackAnalysisListCreateView.as_view(), name='feedback-analysis-list-create'),
    path('<uuid:pk>/', FeedbackAnalysisDetailView.as_view(), name='feedback-analysis-detail'),
    
    # Analysis operations
    path('<uuid:pk>/reanalyze/', ReanalyzeView.as_view(), name='feedback-analysis-reanalyze'),
    path('<uuid:pk>/download/', DownloadAnalyzedFileView.as_view(), name='feedback-analysis-download'),
    
    # No task monitoring needed - using synchronous processing
    
    # Statistics
    path('stats/', FeedbackAnalysisStatsView.as_view(), name='feedback-analysis-stats'),
]
