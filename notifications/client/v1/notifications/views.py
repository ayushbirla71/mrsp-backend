from rest_framework.response import Response
from rest_framework import status, generics
from notifications.models import NotificationsModel


class NotificationsUpdateAPIView(generics.UpdateAPIView):
    """NotificationsUpdateAPIView"""
    queryset = NotificationsModel.objects.all()

    def put(self, request, *args, **kwargs):
        try:
            notification_id = request.data.get('id')
            notification = self.queryset.get(id=notification_id)
            notification.is_read = True
            notification.save()
            return Response(
                {"message": "Notification updated successfully"},
                status=status.HTTP_200_OK
            )
        except NotificationsModel.DoesNotExist:
            return Response(
                {"message": "Notification not found"},
                status=status.HTTP_404_NOT_FOUND
            )
# def notifications_stream(request):
#     def event_stream(request):
#         initial_notifications = []
#         first_loop = True
#         user_id, is_valid = decode_and_validate_jwt_token(request.GET.dict().get("token"))
#         if not is_valid:
#             return Response({"message": "Failed to connect"}, status=status.HTTP_400_BAD_REQUEST)

#         try:
#             while True:
#                 # Get only new notifications for the specific user since last check
#                 notification_query = NotificationsModel.objects.filter(for_user_id=user_id, is_read=False).order_by("-created_at")
#                 notifications = list(notification_query.values("id", "message", "created_at", "is_new", "notification_type", "route_data"))
#                 convert_uuids_and_datetimes_to_str(notifications)
#                 broadcast_data = {
#                     "unread_count": notification_query.count(),
#                     "data": notifications
#                 }

#                 if not first_loop and notifications != initial_notifications:
#                     initial_notifications = notifications
#                     if notification_query.first() and notification_query.first().is_new:
#                         broadcast_data["popup_data"] = {
#                             "title": notification_query.first().title,
#                             "message": notification_query.first().message
#                         }
#                     yield f"data: {json.dumps(broadcast_data)}\n\n"
#                     notification_query.update(is_new=False)

#                 if first_loop:
#                     first_loop = False
#                     yield f"data: {json.dumps(broadcast_data)}\n\n"

#                 # Close the database connection after each iteration
#                 connection.close()

#                 # Sleep to reduce unnecessary queries (prevents high CPU usage)
#                 time.sleep(1)  # Adjust as needed
#         except GeneratorExit:
#             print("SSE connection closed by client")
#         finally:
#             # Ensure the database connection is closed when the connection ends
#             connection.close()

#     response = StreamingHttpResponse(
#         event_stream(request),
#         content_type='text/event-stream'
#     )
#     response['Cache-Control'] = 'no-cache'
#     response['Access-Control-Allow-Credentials'] = 'true'
#     return response



# class NotificationsUpdateAPIView(
#     CoreGenericPutAPIView,
#     generics.GenericAPIView
# ):
#     permission_classes = [permissions.IsAuthenticated]
#     authentication_classes = [CustomAuthentication]
#     logger = logging.LoggerAdapter(
#         logger, {"app_name": "NotificationsUpdateAPIView"}
#     )
#     queryset = NotificationsModel.objects.all().order_by("created_at")


#     def get_serializer_class(self):
#         """
#         Return the serializer class dynamicaly w.r.t to API method.
#         """
#         serializer_class = {
#             "PUT" : NotificationsUpdateSerializer,   
#         }
#         return serializer_class.get(self.request.method)