from django.db import models
from django.contrib.auth import get_user_model
from django.conf import settings
from demokrito_mrsp.utils.generic_models import CoreGenericModel

User = get_user_model()

class DocumentValidation(CoreGenericModel):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
    ]
    
    validation_title = models.CharField(max_length=255)
    assigned_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='validations')
    tags = models.CharField(max_length=500, blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    
    # File fields
    excel_file = models.FileField(upload_to='validation_files/', null=True, blank=True)
    excel_data = models.JSONField(default=list, blank=True)
    
    # Validation results
    validation_report = models.TextField(blank=True, null=True)
    validation_errors = models.JSONField(default=dict, blank=True)
    total_errors = models.IntegerField(default=0)
    users_with_errors = models.IntegerField(default=0)
    validation_rules = models.JSONField(default=dict, blank=True)
    
    # Processing flags
    is_processing = models.BooleanField(default=False)
    use_ai_report = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'document_validation'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.validation_title} - {self.status}"
