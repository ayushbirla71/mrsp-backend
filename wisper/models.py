from django.db import models
import uuid
from django.utils import timezone
from django.contrib.auth import get_user_model


class AudioTranscription(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=20)  # 'mp3', 'mp4', 'wav', 'webm', etc.
    uploaded_file = models.FileField(upload_to='audio_files/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    transcribed_text = models.TextField(blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        get_user_model(),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="AudioTranscription_created_by"
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.original_filename} - {self.status}"
