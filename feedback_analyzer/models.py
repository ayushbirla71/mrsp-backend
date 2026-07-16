from django.db import models
import uuid
from django.utils import timezone
from django.contrib.auth import get_user_model


class FeedbackAnalysis(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_filename = models.CharField(max_length=255, blank=True)
    file_type = models.CharField(max_length=10)
    uploaded_file = models.FileField(upload_to='feedback_analysis_files/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    # Analysis settings
    text_column = models.CharField(max_length=100, default='Q2', help_text="Column name containing text to analyze")

    # Analysis results
    total_responses = models.IntegerField(default=0)
    valid_responses = models.IntegerField(default=0)
    discovered_subnets = models.IntegerField(default=0)
    processing_time = models.FloatField(default=0.0)

    # Analysis report
    analysis_report = models.TextField(blank=True, null=True)
    error_log = models.TextField(blank=True, null=True)

    # JSON fields for storing analysis results
    structured_output = models.JSONField(blank=True, null=True, help_text="Structured analysis results")
    subnet_summary = models.JSONField(blank=True, null=True, help_text="Subnet summary data")
    analysis_metadata = models.JSONField(blank=True, null=True, help_text="Analysis metadata")

    # Metadata
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        get_user_model(),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="feedback_analyses_created"
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Feedback Analysis"
        verbose_name_plural = "Feedback Analyses"

    def __str__(self):
        return f"{self.original_filename} - {self.status}"

    def get_success_percentage(self):
        if self.total_responses > 0:
            return round((self.valid_responses / self.total_responses) * 100, 2)
        return 0

    def save(self, *args, **kwargs):
        # Auto-set original_filename from uploaded_file if not provided
        if self.uploaded_file and not self.original_filename:
            self.original_filename = self.uploaded_file.name
        super().save(*args, **kwargs)
