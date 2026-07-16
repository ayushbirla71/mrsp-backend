from django.contrib import admin
from .models import Translation


@admin.register(Translation)
class TranslationAdmin(admin.ModelAdmin):
    list_display = [
        'original_filename', 'source_language', 'target_language',
        'status', 'success_percentage', 'created_at'
    ]
    list_filter = ['status', 'source_language', 'target_language', 'created_at']
    search_fields = ['original_filename', 'created_by__username']
    readonly_fields = [
        'id', 'created_at', 'updated_at', 'processing_time',
        'total_cells_count', 'translated_cells_count', 'error_cells_count'
    ]

    fieldsets = (
        ('File Information', {
            'fields': ('original_filename', 'uploaded_file', 'file_type')
        }),
        ('Translation Settings', {
            'fields': ('source_language', 'target_language', 'status')
        }),
        ('Results', {
            'fields': (
                'total_cells_count', 'translated_cells_count', 'error_cells_count',
                'processing_time', 'translation_report', 'error_log'
            )
        }),
        ('Metadata', {
            'fields': ('id', 'created_by', 'created_at', 'updated_at')
        }),
    )

    def success_percentage(self, obj):
        return f"{obj.get_success_percentage()}%"
    success_percentage.short_description = 'Success Rate'
