from django.db import models
import uuid
from django.utils import timezone
from django.contrib.auth import get_user_model

class DocumentConversion(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('approved', 'Approved'),
    ]

    SCRIPT_TYPE_CHOICES = [
        ('decipher', 'Decipher'),
        ('dimensions', 'Dimensions'),
        ('decipher_v2', 'Decipher V2'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10)  # 'docx' or 'pdf'
    uploaded_file = models.FileField(upload_to='documents/')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    script_type = models.CharField(max_length=20, choices=SCRIPT_TYPE_CHOICES, default='decipher')
    xml_content = models.TextField(blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        get_user_model(),
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="DocumentConversion_created_by"
    )

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.original_filename} - {self.status}"
