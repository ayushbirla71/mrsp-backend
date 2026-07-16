from django.contrib import admin
from django.utils.html import format_html
from .models import BadOpenEnds

@admin.register(BadOpenEnds)
class BadOpenEndsAdmin(admin.ModelAdmin):
    list_display = [
        'original_filename',
        'status_badge',
        'file_type',
        'flagged_percentage',
        'total_rows_count',
        'flagged_rows_count',
        'processing_time_display',
        'created_by',
        'created_at',
        'file_link'
    ]

    list_filter = [
        'status',
        'file_type',
        'created_at',
        'created_by'
    ]

    search_fields = [
        'original_filename',
        'created_by__username',
        'created_by__email'
    ]

    readonly_fields = [
        'id',
        'created_at',
        'updated_at',
        'processing_time',
        'flagged_rows_count',
        'total_rows_count',
        'qa_analysis_preview',
        'excel_data_preview'
    ]

    fieldsets = (
        ('File Information', {
            'fields': ('id', 'original_filename', 'file_type', 'uploaded_file')
        }),
        ('Processing Status', {
            'fields': ('status', 'processing_time', 'created_by')
        }),
        ('Analysis Results', {
            'fields': (
                'total_rows_count',
                'flagged_rows_count',
                'qa_analysis_preview',
                'excel_data_preview'
            ),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        })
    )

    def status_badge(self, obj):
        """Display status with colored badge"""
        colors = {
            'pending': '#ffc107',
            'processing': '#17a2b8',
            'completed': '#28a745',
            'failed': '#dc3545',
            'approved': '#6f42c1'
        }
        color = colors.get(obj.status, '#6c757d')
        return format_html(
            '<span style="background-color: {}; color: white; padding: 3px 8px; border-radius: 3px; font-size: 12px;">{}</span>',
            color,
            obj.get_status_display()
        )
    status_badge.short_description = 'Status'

    def flagged_percentage(self, obj):
        """Display flagged percentage with color coding"""
        percentage = obj.get_flagged_percentage()
        if percentage == 0:
            color = '#28a745'  # Green
        elif percentage < 10:
            color = '#ffc107'  # Yellow
        else:
            color = '#dc3545'  # Red

        return format_html(
            '<span style="color: {}; font-weight: bold;">{}%</span>',
            color,
            percentage
        )
    flagged_percentage.short_description = 'Flagged %'

    def processing_time_display(self, obj):
        """Display processing time in a readable format"""
        if obj.processing_time > 0:
            return f"{obj.processing_time:.2f}s"
        return "-"
    processing_time_display.short_description = 'Processing Time'

    def file_link(self, obj):
        """Display download link for the uploaded file"""
        if obj.uploaded_file:
            return format_html(
                '<a href="{}" target="_blank">Download</a>',
                obj.uploaded_file.url
            )
        return "-"
    file_link.short_description = 'File'

    def qa_analysis_preview(self, obj):
        """Display a preview of QA analysis report"""
        if obj.qa_analysis_report:
            # Truncate long reports
            preview = obj.qa_analysis_report[:500]
            if len(obj.qa_analysis_report) > 500:
                preview += "..."
            return format_html('<pre style="white-space: pre-wrap;">{}</pre>', preview)
        return "No analysis report available"
    qa_analysis_preview.short_description = 'QA Analysis Preview'

    def excel_data_preview(self, obj):
        """Display a preview of Excel data"""
        if obj.excel_data:
            try:
                # Show first few keys/structure
                if isinstance(obj.excel_data, dict):
                    keys = list(obj.excel_data.keys())[:5]
                    preview = f"Keys: {', '.join(keys)}"
                    if len(obj.excel_data.keys()) > 5:
                        preview += f" ... ({len(obj.excel_data.keys())} total)"
                else:
                    preview = str(obj.excel_data)[:200]
                    if len(str(obj.excel_data)) > 200:
                        preview += "..."
                return format_html('<code>{}</code>', preview)
            except:
                return "Invalid JSON data"
        return "No Excel data available"
    excel_data_preview.short_description = 'Excel Data Preview'

    def get_queryset(self, request):
        """Optimize queryset with select_related"""
        return super().get_queryset(request).select_related('created_by')

    actions = ['mark_as_approved', 'mark_as_pending']

    def mark_as_approved(self, request, queryset):
        """Bulk action to mark selected items as approved"""
        updated = queryset.update(status='approved')
        self.message_user(request, f'{updated} items marked as approved.')
    mark_as_approved.short_description = 'Mark selected items as approved'

    def mark_as_pending(self, request, queryset):
        """Bulk action to mark selected items as pending"""
        updated = queryset.update(status='pending')
        self.message_user(request, f'{updated} items marked as pending.')
    mark_as_pending.short_description = 'Mark selected items as pending'
