from rest_framework import serializers
from .models import Translation


class TranslationSerializer(serializers.ModelSerializer):
    success_percentage = serializers.SerializerMethodField()
    
    class Meta:
        model = Translation
        fields = [
            'id', 'original_filename', 'file_type', 'uploaded_file',
            'status', 'source_language', 'target_language',
            'total_cells_count', 'translated_cells_count', 'error_cells_count',
            'processing_time', 'success_percentage', 'translation_report',
            'error_log', 'created_at', 'updated_at', 'created_by'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'created_by']
    
    def get_success_percentage(self, obj):
        return obj.get_success_percentage()


class TranslationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Translation
        fields = [
            'original_filename', 'uploaded_file', 'source_language', 'target_language'
        ]
    
    def validate_uploaded_file(self, value):
        if value:
            if not value.name.endswith(('.xlsx', '.xls', '.csv')):
                raise serializers.ValidationError(
                    "Only Excel files (.xlsx, .xls) and CSV files (.csv) are supported"
                )
        return value
    
    def validate(self, data):
        # Ensure source and target languages are different (unless source is auto)
        if (data.get('source_language') != 'auto' and 
            data.get('source_language') == data.get('target_language')):
            raise serializers.ValidationError(
                "Source and target languages cannot be the same"
            )
        return data


class TranslationUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Translation
        fields = [
            'source_language', 'target_language', 'status'
        ]
