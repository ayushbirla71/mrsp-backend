import datetime
import logging
from accounts.client.v1.auth.serializers import AccountsAuthForgotPasswordSerializer, AccountsAuthForgotPasswordUpdateSerializer, AccountsAuthLogoutSerializer, AccountsCreateUserSerializer, AccountsDeleteUserSerializer, AccountsGetUserDataSerializer, AccountsUpdateUserSerializer, AccountsUserListPaginatedSerializer, AccountsUserListSerializer
from accounts.client.v1.utils.auth_utils import CustomAuthentication
from demokrito_mrsp.utils.constants import LOGOUT_SUCESSFULLY_MESSAGE, PASSWORD_CHANGE_SUCESSFULLY_MESSAGE, USERS_SUCCESS_MESSAGE
from demokrito_mrsp.utils.generic_views import (
    CoreGenericCustomPaginationAPIView,
    CoreGenericGetAPIView,
    CoreGenericPutAPIView,
    CoreGenericPostAPIView,
    CoreGenericDeleteAPIView,
    CoreGenericPaginatedAPIView,
    CoreGenericGETNonPaginateAPIView
)
from django.db.models import Q
from django.contrib.auth import get_user_model
from rest_framework import generics, permissions, views
from demokrito_mrsp.settings import logger
from demokrito_mrsp.utils.utils import is_filter_required
from accounts.models import Company
from accounts.client.v1.auth.serializers import CompanySerializer
from rest_framework.response import Response

class AccountsAuthForgotPasswordAPIView(
    CoreGenericPostAPIView,
    CoreGenericPutAPIView,
    generics.GenericAPIView
):
    """
       POST, PUT Functionality for Change Password in Forgot Password Page API
    """
    success_message = PASSWORD_CHANGE_SUCESSFULLY_MESSAGE
    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsAuthForgotPasswordAPIView"}
    )

    def get_serializer_class(self):
        """
        Return the serializer class dynamicaly w.r.t to API method.
        """
        serializer_class = {
            "POST": AccountsAuthForgotPasswordSerializer,
            "PUT" : AccountsAuthForgotPasswordUpdateSerializer
        }
        return serializer_class.get(self.request.method)


class AccountsAuthLogoutAPIView(
    CoreGenericPostAPIView,
    generics.GenericAPIView
):
    """
       POST Functionality for Logout Page API
    """
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]
    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsAuthLogoutAPIView"}
    )
    success_message = LOGOUT_SUCESSFULLY_MESSAGE

    def get_serializer_class(self):
        """
        Return the serializer class dynamicaly w.r.t to API method.
        """
        serializer_class = {
            "POST": AccountsAuthLogoutSerializer,
        }
        return serializer_class.get(self.request.method)


class CompanyListAPIView(generics.ListAPIView):
    queryset = Company.objects.all().order_by("name")
    serializer_class = CompanySerializer
    permission_classes = []  # 👈 No authentication

    def get(self, request, *args, **kwargs):
        companies = self.get_queryset()
        return Response(self.get_serializer(companies, many=True).data)

class AccountsUsersAPIView(
    CoreGenericPostAPIView,
    CoreGenericPutAPIView,
    CoreGenericDeleteAPIView,
    CoreGenericGetAPIView,
    generics.GenericAPIView
):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]
    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsUsersAPIView"}
    )
    queryset = get_user_model().objects.all().exclude(user_type="SUPERADMIN").order_by("created_at")
    success_message = USERS_SUCCESS_MESSAGE

    def get_queryset(self):
        params = self.request.GET.dict()
        user = self.request.user
        queryset = self.queryset.all()
        if user.user_type == "TEAM":
            queryset = queryset.none()
            return queryset
        if user.user_type == "PROJECT_MANAGER":
            queryset = queryset.filter(Q(company_id = user.company.id)).exclude(username = user.username)
        if "search" in params:
            queryset = queryset.filter(Q(username__icontains = params["search"]) | Q(email__icontains = params["search"]))
        else:
            queryset = queryset.all()
        return queryset


    def get_serializer_class(self):
        """
        Return the serializer class dynamicaly w.r.t to API method.
        """
        serializer_class = {
            "POST" : AccountsCreateUserSerializer,
            "PUT" : AccountsUpdateUserSerializer,
            "GET" : AccountsUserListPaginatedSerializer,
            "DELETE" : AccountsDeleteUserSerializer
        }
        return serializer_class.get(self.request.method)

    def get_serializer(self, *args, **kwargs):
        """
        Override get_serializer to pass queryset to the serializer in GET requests.
        """
        if self.request.method == "GET":
            queryset = self.get_queryset().all()  
            kwargs['context']['queryset'] = queryset
        return super().get_serializer(*args, **kwargs)

class AccountsGetUserDataAPIView(
    CoreGenericGetAPIView,
    generics.GenericAPIView
):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]
    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsGetUserDataAPIView"}
    )
    queryset = get_user_model().objects.all()
    success_message = USERS_SUCCESS_MESSAGE

    def get_serializer_class(self):
        """
        Return the serializer class dynamicaly w.r.t to API method.
        """
        serializer_class = {
            "GET" : AccountsGetUserDataSerializer,
        }
        return serializer_class.get(self.request.method)


class AccountsGetUsersAPIView(
    CoreGenericGETNonPaginateAPIView,
    generics.GenericAPIView
):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]
    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsGetUsersAPIView"}
    )
    queryset = get_user_model().objects.all().order_by("-created_at")

    def get_queryset(self):
        params = self.request.GET.dict()
        user = self.request.user
        queryset = self.queryset.all()
        if user.user_type == "TEAM":
            queryset = queryset.filter(id = user.id)
            return queryset
        if user.user_type == "PROJECT_MANAGER":
            # queryset = queryset.filter(Q(id = user.id) | Q(created_by_manager_id = user.id))
            queryset = queryset.filter(Q(company_id = user.company.id)).exclude(username = user.username)
        # if "search" in params:
        #     queryset = queryset.filter(Q(username__icontains = params["search"]) | Q(email__icontains = params["search"]))
        # else:
        #     queryset = queryset.all()
        return queryset

    def get_serializer_class(self):
        """
        Return the serializer class dynamicaly w.r.t to API method.
        """
        serializer_class = {
            "GET" : AccountsUserListSerializer,
            
        }
        return serializer_class.get(self.request.method)

