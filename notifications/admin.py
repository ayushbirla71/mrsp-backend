from django.contrib import admin
from notifications.models import NotificationsModel


@admin.register(NotificationsModel)
class NotificationsAdmin(admin.ModelAdmin):
    """Admin interface for NotificationsModel"""
    list_display = ('notification', 'user_id', 'is_read', 'is_delete', 'timestamp', 'created_at')
    list_filter = ('is_read', 'is_delete', 'created_at')
    search_fields = ('notification', 'user_id')
    ordering = ('-timestamp',)
