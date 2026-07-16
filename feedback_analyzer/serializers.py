from rest_framework import serializers
from .models import FeedbackAnalysis


class FeedbackAnalysisSerializer(serializers.ModelSerializer):
    success_percentage = serializers.SerializerMethodField()
    
    class Meta:
        model = FeedbackAnalysis
        fields = [
            'id', 'original_filename', 'file_type', 'uploaded_file',
            'status', 'text_column', 'total_responses', 'valid_responses',
            'discovered_subnets', 'processing_time', 'success_percentage',
            'analysis_report', 'error_log', 'structured_output',
            'subnet_summary', 'analysis_metadata', 'created_at',
            'updated_at', 'created_by'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'created_by']
    
    def get_success_percentage(self, obj):
        return obj.get_success_percentage()


class FeedbackAnalysisCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeedbackAnalysis
        fields = [
            'original_filename', 'uploaded_file', 'text_column'
        ]
    
    def validate_uploaded_file(self, value):
        if value:
            if not value.name.endswith(('.xlsx', '.xls')):
                raise serializers.ValidationError(
                    "Only Excel files (.xlsx, .xls) are supported"
                )
        return value
    
    def validate_text_column(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError(
                "Text column name is required"
            )
        return value.strip()


class FeedbackAnalysisUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = FeedbackAnalysis
        fields = [
            'text_column', 'status'
        ]


class FeedbackAnalysisListSerializer(serializers.ModelSerializer):
    success_percentage = serializers.SerializerMethodField()
    
    class Meta:
        model = FeedbackAnalysis
        fields = [
            'id', 'original_filename', 'status', 'text_column',
            'total_responses', 'valid_responses', 'discovered_subnets',
            'processing_time', 'success_percentage', 'created_at'
        ]
    
    def get_success_percentage(self, obj):
        return obj.get_success_percentage()
