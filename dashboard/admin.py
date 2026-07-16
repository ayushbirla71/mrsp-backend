from django.contrib import admin
from dashboard.models import DashboardAnalyticsModel


@admin.register(DashboardAnalyticsModel)
class DashboardAnalyticsAdmin(admin.ModelAdmin):
    """Admin interface for DashboardAnalyticsModel"""
    list_display = ('metric_name', 'metric_value', 'metric_date', 'created_at')
    list_filter = ('metric_name', 'metric_date')
    search_fields = ('metric_name', 'notes')
    ordering = ('-metric_date',)
