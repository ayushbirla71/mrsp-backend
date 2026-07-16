from django.db import models
from demokrito_mrsp.utils.generic_models import CoreGenericModel


class DashboardAnalyticsModel(CoreGenericModel):
    """Model to track dashboard analytics"""
    metric_name = models.CharField(max_length=100)
    metric_value = models.IntegerField()
    metric_date = models.DateField()
    notes = models.TextField(null=True, blank=True)

    class Meta:
        """Meta class"""
        db_table = "dashboard_analytics"
        verbose_name = "Dashboard Analytics"
        verbose_name_plural = "Dashboard Analytics"
        ordering = ['-metric_date']

    def __str__(self):
        return f"{self.metric_name} - {self.metric_date}"
