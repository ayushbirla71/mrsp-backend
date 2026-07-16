from django.shortcuts import render
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .models import Menu
from .serializers import MenuSerializer

# Create your views here.

class MenuListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        
        # For admin and superadmin, return all active menus
        if user.is_superuser or user.is_admin or user.user_type in ['SUPERADMIN', 'ADMIN']:
            menus = Menu.objects.filter(active=1)
        # For PM or team members, return only menus configured for their company
        elif user.company:
            menus = user.company.menus.filter(active=1)
        else:
            menus = Menu.objects.none()
        
        menu_data = list(menus.values_list('name', flat=True))
        return Response(menu_data)
