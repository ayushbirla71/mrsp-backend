from django.urls import path
from dashboard.client.v1.dashboard import views

urlpatterns = [
    path('dashboard/count/', views.DashboardCountDataAPIView.as_view(), name='dashboard-count'),
    path('dashboard/graph/', views.SurveyFormGetDashboardGraphDataAPIView.as_view(), name='dashboard-graph'),
]
