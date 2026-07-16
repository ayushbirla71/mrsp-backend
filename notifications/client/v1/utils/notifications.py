import datetime
import uuid
from collections import OrderedDict
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from survey_form_removed.models import NotificationsModel

def convert_uuids_and_datetimes_to_str(data):
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, uuid.UUID):
                data[key] = str(value)
            elif isinstance(value, datetime.datetime):
                data[key] = value.isoformat()  
            elif isinstance(value, (dict, list)):
                convert_uuids_and_datetimes_to_str(value)
    elif isinstance(data, list):
        for index, item in enumerate(data):
            if isinstance(item, uuid.UUID):
                data[index] = str(item)
            elif isinstance(item, datetime.datetime):
                data[index] = item.isoformat() 
            elif isinstance(item, (dict, list)):
                convert_uuids_and_datetimes_to_str(item)
    elif isinstance(data, OrderedDict):
        for key, value in data.items():
            if isinstance(value, uuid.UUID):
                data[key] = str(value)
            elif isinstance(value, datetime.datetime):
                data[key] = value.isoformat()  
            elif isinstance(value, (dict, list)):
                convert_uuids_and_datetimes_to_str(value)


def broadcast_notifications(user_id):
    conversation_name = f"notifications_{str(user_id)}"
    channel_layer = get_channel_layer()
    notifications = NotificationsModel.objects.filter(for_user_id = user_id).order_by("-created_at")
    unread_count = notifications.filter(is_read = False).count()
    total_count = notifications.count()
    notification_query = NotificationsModel.objects.filter(for_user_id=user_id, is_read=False).order_by("-created_at")
    notifications = list(notification_query.values("id", "message", "created_at", "notification_type", "route_data"))
    broadcast_data = {
        "type": "notification_list",
        "data" : notifications,
        "unread_count" : unread_count,
        "total_count" : total_count
    }
    convert_uuids_and_datetimes_to_str(broadcast_data)

    async_to_sync(channel_layer.group_send)(
            conversation_name,
            broadcast_data,
        )


def broadcast_popup_notification(user_id):
    """popup notification broadcasting to user."""
    conversation_name = f"popup_notification_{str(user_id)}"
    channel_layer = get_channel_layer()
    notification_query = NotificationsModel.objects.filter(for_user_id=user_id, is_read=False).values("id", "message", "created_at", "notification_type", "route_data")
    if len(notification_query) > 0:
        data = list(notification_query)[-1]
    else:
        data = {}
    broadcast_data = {
        "type": "popup_notification",
        "data" : data
    }

    convert_uuids_and_datetimes_to_str(broadcast_data)

    async_to_sync(channel_layer.group_send)(
            conversation_name,
            broadcast_data,
        )


def create_notification_and_broadcast(
    for_user_id,
    message,
    route_data,
    notification_type):

    NotificationsModel.objects.create(
        for_user_id = for_user_id,
        message = message,
        route_data = route_data,
        notification_type = notification_type,
    )
    broadcast_popup_notification(user_id = for_user_id)
    broadcast_notifications(user_id = for_user_id)