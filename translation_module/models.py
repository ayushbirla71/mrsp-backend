from django.db import models
import uuid
from django.utils import timezone
from django.contrib.auth import get_user_model


class Translation(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    LANGUAGE_CHOICES = [
        ('auto', 'Auto Detect'),
        ('en', 'English'),
        ('es', 'Spanish'),
        ('fr', 'French'),
        ('de', 'German'),
        ('it', 'Italian'),
        ('pt', 'Portuguese'),
        ('ru', 'Russian'),
        ('ja', 'Japanese'),
        ('ko', 'Korean'),
        ('zh', 'Chinese'),
        ('ar', 'Arabic'),
        ('hi', 'Hindi'),
        ('bn', 'Bengali'),
        ('ur', 'Urdu'),
        ('ta', 'Tamil'),
        ('te', 'Telugu'),
        ('ml', 'Malayalam'),
        ('kn', 'Kannada'),
        ('gu', 'Gujarati'),
        ('pa', 'Punjabi'),
        ('mr', 'Marathi'),
        ('or', 'Odia'),
        ('as', 'Assamese'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_filename = models.CharField(max_length=255, blank=True)
    file_type = models.CharField(max_length=10)
    uploaded_file = models.FileField(upload_to='translation_files/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    # Translation settings
    source_language = models.CharField(max_length=10, choices=LANGUAGE_CHOICES, default='auto')
    target_language = models.CharField(max_length=10, choices=LANGUAGE_CHOICES, default='en')

    # Translation results
    total_cells_count = models.IntegerField(default=0)
    translated_cells_count = models.IntegerField(default=0)
    error_cells_count = models.IntegerField(default=0)
    processing_time = models.FloatField(default=0.0)

    # Translation report
    translation_report = models.TextField(blank=True, null=True)
    error_log = models.TextField(blank=True, null=True)

    # Metadata
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        get_user_model(),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="translations_created"
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.original_filename} - {self.source_language} to {self.target_language} - {self.status}"

    def get_success_percentage(self):
        if self.total_cells_count > 0:
            return round((self.translated_cells_count / self.total_cells_count) * 100, 2)
        return 0

    def save(self, *args, **kwargs):
        # Auto-set original_filename from uploaded_file if not provided
        if self.uploaded_file and not self.original_filename:
            self.original_filename = self.uploaded_file.name
        super().save(*args, **kwargs)
