import logging
import json
from urllib.parse import parse_qs
from asgiref.sync import async_to_sync
from channels.generic.websocket import WebsocketConsumer
from django.contrib.auth import get_user_model
from demokrito_mrsp.utils.utils import decode_and_validate_jwt_token
from demokrito_mrsp.settings import logger
from notifications.client.v1.utils.notifications import broadcast_notifications
from notifications.models import NotificationsModel

class NotificationConsumer(WebsocketConsumer):

    api_logger = logging.LoggerAdapter(
        logger, {"app_name": "NotificationConsumer"}
    )

    def __init__(self, *args, **kwargs):
        super().__init__(args, kwargs)
        self.conversation_name = None
        self.popup_conversation_name = None

    def connect(self):
        self.accept()
        try:
            query_string_bytes = self.scope.get("query_string", b"")
            query_string = parse_qs(query_string_bytes.decode("utf-8"))
            user_id, is_valid_token = decode_and_validate_jwt_token(query_string["token"][0])
            print(user_id, is_valid_token)
            if not (is_valid_token or user_id):
                self.disconnect("UNAUTHORIZED")
            user = get_user_model().objects.get(id = user_id)
            self.conversation_name = f"notifications_{str(user_id)}"
            self.popup_conversation_name = f"popup_notification_{str(user_id)}"

            print(self.conversation_name)

            async_to_sync(self.channel_layer.group_add)(
                self.conversation_name,
                self.channel_name,
            )
            async_to_sync(self.channel_layer.group_add)(
                self.popup_conversation_name,
                self.channel_name,
            )
            print(2323)
            broadcast_notifications(user_id = user_id)
        except Exception as e:
            self.api_logger.info(f"Notifications Socket was disconnected due to , {str(e)}")
            self.disconnect(code=f"Notifications Socket was disconnected due to , {str(e)}")

    def receive(self, text_data=None, bytes_data=None):
        try:
            text_data_json = json.loads(text_data)
            wss_type = text_data_json["type"]
            query_string_bytes = self.scope.get("query_string", b"")
            query_string = parse_qs(query_string_bytes.decode("utf-8"))
            user_id, is_valid_token = decode_and_validate_jwt_token(query_string["token"][0])
            if not is_valid_token:
                self.disconnect("UNAUTHORIZED")
            user_instance = get_user_model().objects.get(pk = user_id)

            if wss_type == "read_message":
                message_id = text_data_json.get("read_message_id")
                NotificationsModel.objects.filter(id = message_id).update(is_read = True)
                broadcast_notifications(user_id = user_id)

            elif wss_type == "clear_all":
                NotificationsModel.objects.filter(for_user = user_instance).update(is_read = True)
                broadcast_notifications(user_id = user_id)

        except Exception as e:
            self.api_logger.info(f"Notification websocket receive Exception, {str(e)}")

    def disconnect(self, code):
        print("websocket is disconnected", code)
        async_to_sync(self.channel_layer.group_discard)(
            self.conversation_name,
            self.channel_name,
        )

    def notification_list(self, event):
        """notification_list"""
        self.send(text_data=json.dumps(event))

    def read_message(self, event):
        """read_message"""
        self.send(text_data=json.dumps(event))

    def clear_all(self, event):
        """clear_all"""
        self.send(text_data=json.dumps(event))

    def popup_notification(self, event):
        """popup_notification"""
        self.send(text_data=json.dumps(event))

