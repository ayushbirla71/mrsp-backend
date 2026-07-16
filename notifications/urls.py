from django.urls import path
from notifications.client.v1.notifications import views

urlpatterns = [
    path('api/v1/update/', views.NotificationsUpdateAPIView.as_view(), name='notifications-update'),
]
