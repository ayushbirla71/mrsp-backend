from django.urls import path
from notifications.client.v1.notifications import consumers

websocket_url_patterns = [
    path('ws/notifications/', consumers.NotificationConsumer.as_asgi()),
]
