from django.contrib import admin
from .models import DocumentValidation

@admin.register(DocumentValidation)
class DocumentValidationAdmin(admin.ModelAdmin):
    list_display = ['validation_title', 'status', 'assigned_user', 'created_at', 'updated_at']
    list_filter = ['status', 'created_at', 'assigned_user']
    search_fields = ['validation_title', 'tags']
    readonly_fields = ['id', 'created_at', 'updated_at']
    ordering = ['-created_at']
    
    fieldsets = (
        ('Validation Information', {
            'fields': ('id', 'validation_title', 'assigned_user', 'tags')
        }),
        ('File & Status', {
            'fields': ('excel_file', 'status', 'is_processing', 'use_ai_report')
        }),
        ('Validation Results', {
            'fields': ('validation_report', 'validation_errors', 'total_errors', 'users_with_errors', 'validation_rules'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
