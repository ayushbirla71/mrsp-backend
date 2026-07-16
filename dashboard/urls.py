from django.urls import path, include

urlpatterns = [
    path('api/v1/', include('dashboard.client.v1.urls')),
]
