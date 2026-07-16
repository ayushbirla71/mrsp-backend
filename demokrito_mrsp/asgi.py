"""
ASGI config for demokrito_mrsp project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/4.2/howto/deployment/asgi/
"""

import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'demokrito_mrsp.settings')
import django
django.setup()
from django.core.asgi import get_asgi_application
django_asgi_app = get_asgi_application()
from channels.routing import ProtocolTypeRouter, URLRouter
all_websocket_urls = []  # WebSocket routes from survey_form removed

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": 
                URLRouter(all_websocket_urls)            
    }
)
