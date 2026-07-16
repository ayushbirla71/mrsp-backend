from rest_framework import serializers
from .models import BadOpenEnds

class BadOpenEndsSerializer(serializers.ModelSerializer):
    flagged_percentage = serializers.SerializerMethodField()
    has_excel_data = serializers.SerializerMethodField()

    class Meta:
        model = BadOpenEnds
        fields = [
            'id', 'original_filename', 'file_type', 'uploaded_file',
            'status', 'qa_analysis_report', 'excel_data', 'flagged_rows_count',
            'total_rows_count', 'processing_time', 'flagged_percentage',
            'has_excel_data', 'created_at', 'updated_at', 'created_by'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'created_by']

    def get_flagged_percentage(self, obj):
        return obj.get_flagged_percentage()

    def get_has_excel_data(self, obj):
        """Check if excel_data is available"""
        return obj.excel_data is not None and len(obj.excel_data) > 0

class BadOpenEndsCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = BadOpenEnds
        fields = ['original_filename', 'uploaded_file']
    
    def validate_uploaded_file(self, value):
        if value:
            if not value.name.endswith(('.xlsx', '.xls')):
                raise serializers.ValidationError("Only Excel files (.xlsx, .xls) are supported")
        return value

class ExcelDataSerializer(serializers.Serializer):
    excel_data = serializers.JSONField()
