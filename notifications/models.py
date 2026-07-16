from django.db import models
from demokrito_mrsp.utils.generic_models import CoreGenericModel


class NotificationsModel(CoreGenericModel):
    """NotificationsModel"""
    notification = models.CharField(max_length=500)
    user_id = models.IntegerField()
    is_read = models.BooleanField(default=False)
    is_delete = models.BooleanField(default=False)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        """Meta"""
        db_table = "notifications"
        verbose_name = "Notification"
        verbose_name_plural = "Notifications"
