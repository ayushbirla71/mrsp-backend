
import datetime
import logging
from accounts.client.v1.utils.auth_utils import CustomAuthentication
from demokrito_mrsp.utils.constants import RES_VALIDATION_SUCCESS_MESSAGE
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
from dashboard.client.v1.dashboard.serializers import SurveyFormGetDashboardCountDataSerializer, SurveyFormGetDashboardGraphDataSerializer
class DashboardCountDataAPIView(
    CoreGenericGetAPIView,
    generics.GenericAPIView
):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]
    logger = logging.LoggerAdapter(
        logger, {"app_name": "SurveyFormGetDashboardCountDataAPIView"}
    )

    def get_serializer_class(self):
        """
        Return the serializer class dynamicaly w.r.t to API method.
        """
        serializer_class = {
            "GET" : SurveyFormGetDashboardCountDataSerializer,
            
        }
        return serializer_class.get(self.request.method)


class SurveyFormGetDashboardGraphDataAPIView(
    CoreGenericGetAPIView,
    generics.GenericAPIView
):
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [CustomAuthentication]
    logger = logging.LoggerAdapter(
        logger, {"app_name": "SurveyFormGetDashboardGraphDataAPIView"}
    )

    def get_serializer_class(self):
        """
        Return the serializer class dynamicaly w.r.t to API method.
        """
        serializer_class = {
            "GET" : SurveyFormGetDashboardGraphDataSerializer,
            
        }
        return serializer_class.get(self.request.method)