from rest_framework import serializers
from .models import DocumentValidation
from django.contrib.auth.models import User

class DocumentValidationSerializer(serializers.ModelSerializer):
    assigned_user_name = serializers.CharField(source='assigned_user.username', read_only=True)
    
    class Meta:
        model = DocumentValidation
        fields = [
            'id', 'validation_title', 'assigned_user', 'assigned_user_name', 
            'tags', 'status', 'excel_file', 'validation_report', 
            'validation_errors', 'total_errors', 'users_with_errors',
            'validation_rules', 'is_processing', 'use_ai_report',
            'excel_data', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'assigned_user_name']

class DocumentValidationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentValidation
        fields = [
            'validation_title', 'assigned_user', 'tags', 'excel_file', 'use_ai_report'
        ]
    
    def validate_excel_file(self, value):
        if value:
            if not value.name.endswith(('.xlsx', '.xls')):
                raise serializers.ValidationError("Only Excel files (.xlsx, .xls) are allowed.")
        return value

class DocumentValidationUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentValidation
        fields = [
            'validation_title', 'assigned_user', 'tags', 'status', 
            'validation_report', 'validation_errors', 'total_errors',
            'users_with_errors', 'validation_rules', 'use_ai_report'
        ]
