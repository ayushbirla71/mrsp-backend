# from rest_framework import serializers

# from survey_form.models import NotificationsModel


# class NotificationsUpdateSerializer(serializers.Serializer):
#     clear_all = serializers.BooleanField(default=False)
#     id = serializers.CharField(required=False)

#     def validate(self, attrs):
#         if not attrs["clear_all"] and not attrs.get("id"):
#             raise serializers.ValidationError("Notification ID is required to mark")
#         return attrs

#     def create(self, validated_data):
#         user = self.context["request"].user
#         if validated_data["clear_all"]:
#             NotificationsModel.objects.filter(for_user = user).update(is_read=True)
#         else:
#             NotificationsModel.objects.filter(id = validated_data["id"]).update(is_read=True)
#         return validated_data