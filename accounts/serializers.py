from rest_framework import serializers
from .models import Menu

class MenuSerializer(serializers.ModelSerializer):
    class Meta:
        model = Menu
        fields = ('id', 'name', 'slug', 'frontend_url', 'logo_focus', 'logo_un_focus', 'active')
