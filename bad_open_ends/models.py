from django.db import models
import uuid
from django.utils import timezone
from django.contrib.auth import get_user_model
import json

class BadOpenEnds(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('approved', 'Approved'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_filename = models.CharField(max_length=255, blank=True)
    file_type = models.CharField(max_length=10) 
    uploaded_file = models.FileField(upload_to='bad_open_ends_files/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    # QA Analysis fields
    qa_analysis_report = models.TextField(blank=True, null=True)
    excel_data = models.JSONField(blank=True, null=True)  # Store processed Excel data
    flagged_rows_count = models.IntegerField(default=0)
    total_rows_count = models.IntegerField(default=0)
    processing_time = models.FloatField(default=0.0)
    
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        get_user_model(),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="BadOpenEnds_created_by"
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.original_filename} - {self.status}"

    def get_flagged_percentage(self):
        if self.total_rows_count > 0:
            return round((self.flagged_rows_count / self.total_rows_count) * 100, 2)
        return 0

    def save(self, *args, **kwargs):
        # Auto-set original_filename from uploaded_file if not provided
        if self.uploaded_file and not self.original_filename:
            self.original_filename = self.uploaded_file.name
        super().save(*args, **kwargs)
