from django.urls import path, include
from .views import MenuListView

urlpatterns = [
    path('api/auth/v1/', include("accounts.client.urls")),
    path('api/v1/menu/', MenuListView.as_view(), name='menu-list'),
]

