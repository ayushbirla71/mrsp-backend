"""Serializers for Code Map APIs"""
from rest_framework import serializers
from .models import CodebookUpload, MappedResponses, CodeMapReport


class CodebookUploadSerializer(serializers.ModelSerializer):
    """Serializer for codebook upload"""

    class Meta:
        model = CodebookUpload
        fields = [
            'id', 'codebook_id', 'uploaded_file', 'original_filename',
            'response_column', 'codebook_json', 'status', 'error_message',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'codebook_id', 'codebook_json', 'status', 'created_at', 'updated_at']


class CodebookGenerateSerializer(serializers.Serializer):
    """Serializer for codebook generation request"""
    uploaded_file = serializers.FileField(required=True)
    response_column = serializers.CharField(required=True, max_length=255)

    def validate_uploaded_file(self, value):
        """Validate that the file is an Excel file"""
        if not value.name.endswith(('.xlsx', '.xls')):
            raise serializers.ValidationError("File must be an Excel file (.xlsx or .xls)")
        return value


class MappedResponsesSerializer(serializers.ModelSerializer):
    """Serializer for mapped responses"""
    codebook_id = serializers.CharField(source='codebook.codebook_id', read_only=True)

    class Meta:
        model = MappedResponses
        fields = [
            'id', 'codebook_id', 'mapped_json', 'status', 'error_message',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'codebook_id', 'mapped_json', 'status', 'created_at', 'updated_at']


class MappingGenerateSerializer(serializers.Serializer):
    """Serializer for mapping generation request"""
    codebook_id = serializers.CharField(required=True, max_length=255)


# =========================================================
# UPDATE SERIALIZERS
# =========================================================

class CodebookUpdateSerializer(serializers.Serializer):
    """Serializer for updating codebook categories"""
    codebook_json = serializers.ListField(required=False, help_text="Updated codebook categories")
    status = serializers.ChoiceField(
        choices=['pending', 'processing', 'completed', 'failed'],
        required=False
    )


class CodebookCategoryUpdateSerializer(serializers.Serializer):
    """Serializer for updating a single category in codebook"""
    id = serializers.CharField(required=True, help_text="Category ID to update")
    category = serializers.CharField(required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    numericCode = serializers.IntegerField(required=False, allow_null=True)
    active = serializers.ChoiceField(choices=['Y', 'N'], required=False)


class MappedResponseUpdateSerializer(serializers.Serializer):
    """Serializer for updating mapped responses"""
    mapped_json = serializers.ListField(required=False, help_text="Updated mapped responses")
    status = serializers.ChoiceField(
        choices=['pending', 'processing', 'completed', 'failed'],
        required=False
    )


class SingleMappedResponseUpdateSerializer(serializers.Serializer):
    """Serializer for updating a single mapped response"""
    responseId = serializers.CharField(required=True, help_text="Response ID to update")
    codes = serializers.DictField(required=False, help_text="Updated codes dict")
    confidence = serializers.FloatField(required=False, min_value=0, max_value=1)
    reason = serializers.CharField(required=False, allow_blank=True)


# =========================================================
# REPORT SERIALIZERS
# =========================================================

class CodeMapReportSerializer(serializers.ModelSerializer):
    """Full serializer for report data"""
    codebook_id = serializers.CharField(source='codebook.codebook_id', read_only=True)

    class Meta:
        model = CodeMapReport
        fields = [
            'id', 'codebook_id',
            # Summary metrics
            'total_responses', 'total_categories', 'total_net_categories',
            'total_sub_categories', 'avg_codes_per_response', 'avg_confidence',
            # Report data
            'category_usage', 'code_position_report', 'control_summary',
            'parent_category_summary', 'confidence_distribution', 'sentiment_summary',
            'top_categories', 'response_length_stats', 'chart_data',
            # Metadata
            'report_version', 'status', 'error_message',
            'created_at', 'updated_at'
        ]
        read_only_fields = fields


class CodeMapReportSummarySerializer(serializers.ModelSerializer):
    """Light serializer for report summary only"""
    codebook_id = serializers.CharField(source='codebook.codebook_id', read_only=True)

    class Meta:
        model = CodeMapReport
        fields = [
            'id', 'codebook_id',
            'total_responses', 'total_categories', 'total_net_categories',
            'total_sub_categories', 'avg_codes_per_response', 'avg_confidence',
            'top_categories', 'sentiment_summary',
            'report_version', 'status', 'updated_at'
        ]
        read_only_fields = fields


class ReportChartDataSerializer(serializers.Serializer):
    """Serializer for chart-specific data requests"""
    chart_type = serializers.ChoiceField(
        choices=['pie', 'bar', 'horizontal_bar', 'confidence', 'sentiment', 'all'],
        required=False,
        default='all'
    )

