from django.urls import path
from accounts.client.v1.auth import views as auth_views
from accounts.client.v1.auth.serializers import CustomJWTSerializer
from rest_framework_jwt.views import ObtainJSONWebTokenView


urlpatterns = [
    path(
        'user-login-api/',
        ObtainJSONWebTokenView.as_view(serializer_class=CustomJWTSerializer),
        name="LoginAPIView",
    ),
    path(
        "forgot-password-api/",
        auth_views.AccountsAuthForgotPasswordAPIView.as_view(),
        name="AccountsAuthForgotPasswordAPIView",
    ),
    path(
        "logout-api/",
        auth_views.AccountsAuthLogoutAPIView.as_view(),
        name="AccountsAuthLogoutAPIView",
    ),
    path(
        'users-api/',
        auth_views.AccountsUsersAPIView.as_view(),
        name="AccountsUsersAPIView"
    ),
    path(
        'get-user-data-api/',
        auth_views.AccountsGetUserDataAPIView.as_view(),
        name="AccountsGetUserDataAPIView"
    ),
    path(
        'get-users-api/',
        auth_views.AccountsGetUsersAPIView.as_view(),
        name="AccountsGetUsersAPIView"
    ),
    path(
        'company-list-api',
        auth_views.CompanyListAPIView.as_view(),
        name="CompanyListAPIView"
    )
]

