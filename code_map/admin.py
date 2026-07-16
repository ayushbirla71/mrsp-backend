"""Admin configuration for Code Map models"""
from django.contrib import admin
from .models import CodebookUpload, MappedResponses, CodeMapReport


@admin.register(CodebookUpload)
class CodebookUploadAdmin(admin.ModelAdmin):
    list_display = ['codebook_id', 'original_filename', 'response_column', 'status', 'created_by', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['codebook_id', 'original_filename', 'response_column']
    readonly_fields = ['id', 'codebook_id', 'created_at', 'updated_at', 'codebook_json']

    fieldsets = (
        ('Basic Information', {
            'fields': ('id', 'codebook_id', 'original_filename', 'response_column', 'created_by')
        }),
        ('File', {
            'fields': ('uploaded_file',)
        }),
        ('Status', {
            'fields': ('status', 'error_message')
        }),
        ('Generated Codebook', {
            'fields': ('codebook_json',),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        }),
    )


@admin.register(MappedResponses)
class MappedResponsesAdmin(admin.ModelAdmin):
    list_display = ['id', 'get_codebook_id', 'status', 'created_by', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['codebook__codebook_id']
    readonly_fields = ['id', 'created_at', 'updated_at', 'mapped_json']

    def get_codebook_id(self, obj):
        return obj.codebook.codebook_id
    get_codebook_id.short_description = 'Codebook ID'

    fieldsets = (
        ('Basic Information', {
            'fields': ('id', 'codebook', 'created_by')
        }),
        ('Status', {
            'fields': ('status', 'error_message')
        }),
        ('Mapped Responses', {
            'fields': ('mapped_json',),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        }),
    )


@admin.register(CodeMapReport)
class CodeMapReportAdmin(admin.ModelAdmin):
    list_display = ['id', 'get_codebook_id', 'total_responses', 'total_categories', 'status', 'report_version', 'created_by', 'updated_at']
    list_filter = ['status', 'updated_at']
    search_fields = ['codebook__codebook_id']
    readonly_fields = [
        'id', 'created_at', 'updated_at', 'report_version',
        'codebook_version_hash', 'mapping_version_hash',
        'category_usage', 'code_position_report', 'control_summary',
        'parent_category_summary', 'confidence_distribution', 'sentiment_summary',
        'top_categories', 'response_length_stats', 'chart_data'
    ]

    def get_codebook_id(self, obj):
        return obj.codebook.codebook_id
    get_codebook_id.short_description = 'Codebook ID'

    fieldsets = (
        ('Basic Information', {
            'fields': ('id', 'codebook', 'created_by')
        }),
        ('Summary Metrics', {
            'fields': (
                'total_responses', 'total_categories', 'total_net_categories',
                'total_sub_categories', 'avg_codes_per_response', 'avg_confidence'
            )
        }),
        ('Status', {
            'fields': ('status', 'error_message', 'report_version')
        }),
        ('Report Data', {
            'fields': (
                'category_usage', 'code_position_report', 'control_summary',
                'parent_category_summary', 'confidence_distribution', 'sentiment_summary',
                'top_categories', 'response_length_stats', 'chart_data'
            ),
            'classes': ('collapse',)
        }),
        ('Version Tracking', {
            'fields': ('codebook_version_hash', 'mapping_version_hash'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at')
        }),
    )
