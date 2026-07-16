from django.urls import path
from notifications.client.v1.notifications import views

urlpatterns = [
    path('notifications/', views.NotificationsAPIView.as_view(), name='notifications'),
]
