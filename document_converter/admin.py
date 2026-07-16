from django.contrib import admin
from .models import DocumentConversion

@admin.register(DocumentConversion)
class DocumentConversionAdmin(admin.ModelAdmin):
    list_display = ['original_filename', 'file_type', 'script_type', 'status', 'created_at', 'updated_at']
    list_filter = ['status', 'file_type', 'script_type', 'created_at']
    search_fields = ['original_filename']
    readonly_fields = ['id', 'created_at', 'updated_at','created_by']
    ordering = ['-created_at']

    fieldsets = (
        ('File Information', {
            'fields': ('id', 'original_filename', 'file_type', 'uploaded_file', 'created_by')
        }),
        ('Conversion Settings', {
            'fields': ('script_type', 'status', 'error_message')
        }),
        ('XML Content', {
            'fields': ('xml_content',),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
