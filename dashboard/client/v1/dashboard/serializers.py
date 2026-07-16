import datetime
import json
import requests
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.db.models import Q
from demokrito_mrsp.settings import SERVER_HOST
from demokrito_mrsp.utils.utils import is_filter_required
# from survey_form.models import SurveyFormResponseValidationModel, SurveyFormSurveyModel
from document_converter.models import DocumentConversion

class SurveyFormGetDashboardCountDataSerializer(serializers.Serializer):
    data = serializers.JSONField(required=False)

    # def get_admin_data(self):
    #     survey_forms = SurveyFormSurveyModel.objects.all()
    #     response_validations = SurveyFormResponseValidationModel.objects.all()
    #     total_approvals = (survey_forms.filter(status = "DONE").count() + response_validations.filter(status = "DONE").count())
    #     team_members = get_user_model().objects.filter(user_type = "TEAM").count()
    #     res_data = {
    #         "survey_forms" : survey_forms.count(),
    #         "response_validations" : response_validations.count(),
    #         "total_approvals" : total_approvals,
    #         "team_members" : team_members
    #     }
    #     return res_data

    def get_admin_data(self):
        try:
            survey_forms = DocumentConversion.objects.all()
            total_approved = survey_forms.filter(status='approved').count() or 0
            all_survey_forms = survey_forms.count() or 0
            response_validations = 0  # TODO: need to update
            team_members = get_user_model().objects.filter(user_type="TEAM").count() or 0

            res_data = {
                "survey_forms": int(all_survey_forms),
                "response_validations": int(response_validations),
                "total_approvals": int(total_approved),
                "team_members": int(team_members)
            }
            return res_data
        except Exception as e:
            # Return default zero values if any error occurs
            return {
                "survey_forms": 0,
                "response_validations": 0,
                "total_approvals": 0,
                "team_members": 0
            }

    # def get_project_manager_data(self):
    #     user = self.context["request"].user
    #     survey_forms = SurveyFormSurveyModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.id))
    #     response_validations = SurveyFormResponseValidationModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.id))
    #     total_approvals = (survey_forms.filter(status = "DONE").count() + response_validations.filter(status = "DONE").count())
    #     team_members = get_user_model().objects.filter(created_by_manager_id = user.id, user_type = "TEAM").count()
    #     res_data = {
    #         "survey_forms" : survey_forms.count(),
    #         "response_validations" : response_validations.count(),
    #         "total_approvals" : total_approvals,
    #         "team_members" : team_members
    #     }
    #     return res_data

    def get_project_manager_data(self):
        try:
            user = self.context["request"].user

            # Handle case where user might not have company
            if not hasattr(user, 'company') or not user.company:
                return {
                    "survey_forms": 0,
                    "response_validations": 0,
                    "total_approvals": 0,
                    "team_members": 0
                }

            survey_forms = DocumentConversion.objects.filter(Q(created_by__company=user.company))
            all_survey_forms = survey_forms.count() or 0
            total_approved = survey_forms.filter(status='approved').count() or 0
            response_validated = 0  # TODO: need to update
            team_members = get_user_model().objects.filter(company=user.company, user_type="TEAM").count() or 0

            res_data = {
                "survey_forms": int(all_survey_forms),
                "response_validations": int(response_validated),
                "total_approvals": int(total_approved),
                "team_members": int(team_members)
            }
            return res_data
        except Exception:
            # Return default zero values if any error occurs
            return {
                "survey_forms": 0,
                "response_validations": 0,
                "total_approvals": 0,
                "team_members": 0
            }

    # def get_team_member_data(self):
    #     user = self.context["request"].user
    #     survey_forms = SurveyFormSurveyModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.created_by_manager_id))
    #     response_validations = SurveyFormResponseValidationModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.created_by_manager_id))
    #     total_approvals = (survey_forms.filter(status = "DONE").count() + response_validations.filter(status = "DONE").count())
    #     team_members = get_user_model().objects.filter(created_by_manager_id = user.created_by_manager_id, user_type = "TEAM").count()
    #     res_data = {
    #         "survey_forms" : survey_forms.count(),
    #         "response_validations" : response_validations.count(),
    #         "total_approvals" : total_approvals,
    #         "team_members" : team_members
    #     }
    #     return res_data

    def get_team_member_data(self):
        try:
            user = self.context["request"].user

            # Handle case where user might not have company
            if not hasattr(user, 'company') or not user.company:
                return {
                    "survey_forms": 0,
                    "response_validations": 0,
                    "total_approvals": 0,
                    "team_members": 0
                }

            survey_forms = DocumentConversion.objects.filter(
                Q(created_by__company=user.company) | Q(created_by__user_type="TEAM")
            )
            all_survey_forms = survey_forms.count() or 0
            response_validated = 0  # TODO: Need to update
            total_approved = survey_forms.filter(status='approved').count() or 0
            team_members = get_user_model().objects.filter(company=user.company, user_type="TEAM").count() or 0

            res_data = {
                "survey_forms": int(all_survey_forms),
                "response_validations": int(response_validated),
                "total_approvals": int(total_approved),
                "team_members": int(team_members)
            }
            return res_data
        except Exception:
            # Return default zero values if any error occurs
            return {
                "survey_forms": 0,
                "response_validations": 0,
                "total_approvals": 0,
                "team_members": 0
            }
    
    def create(self, validated_data):
        try:
            user = self.context["request"].user

            # Handle anonymous users
            if user.is_anonymous or not hasattr(user, 'user_type'):
                validated_data["data"] = self.get_admin_data()
            elif user.user_type == "SUPERADMIN":
                validated_data["data"] = self.get_admin_data()
            elif user.user_type == "PROJECT_MANAGER":
                validated_data["data"] = self.get_project_manager_data()
            else:
                validated_data["data"] = self.get_team_member_data()

        except Exception:
            # Return default zero values if any error occurs
            validated_data["data"] = {
                "survey_forms": 0,
                "response_validations": 0,
                "total_approvals": 0,
                "team_members": 0
            }

        return validated_data


# class SurveyFormGetDashboardGraphDataSerializer(serializers.Serializer):
#     data = serializers.JSONField(required=False)

#     def create(self, validated_data):
#         user = self.context["request"].user
#         if user.user_type == "SUPERADMIN":
#             survey_forms = SurveyFormSurveyModel.objects.all()
#             response_validations = SurveyFormResponseValidationModel.objects.all()
#         elif user.user_type == "PROJECT_MANAGER":
#             survey_forms = SurveyFormSurveyModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.id))
#             response_validations = SurveyFormResponseValidationModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.id))
#         else:
#             survey_forms = SurveyFormSurveyModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.created_by_manager_id))
#             response_validations = SurveyFormResponseValidationModel.objects.filter(Q(created_by = user) | Q(assigned_user__created_by_manager_id = user.created_by_manager_id))
#         cur_date = datetime.datetime.now()
#         months = [(datetime.datetime(cur_date.year, i, 1)) for i in range(1, 13)]
#         validations_timeline = []
#         surveys_timeline = []
#         for month_date in months:
#             validations_timeline.append(response_validations.filter(created_at__month = month_date.month).count())
#             surveys_timeline.append(survey_forms.filter(created_at__month = month_date.month).count())
#             if month_date.month == cur_date.month:
#                 break
#         validated_data["data"] = {
#             "validations_timeline" : validations_timeline,
#             "surveys_timeline" : surveys_timeline
#         }
#         return validated_data



class SurveyFormGetDashboardGraphDataSerializer(serializers.Serializer):
    data = serializers.JSONField(required=False)

    def create(self, validated_data):
        try:
            user = self.context["request"].user

            # Handle anonymous users or users without user_type
            if user.is_anonymous or not hasattr(user, 'user_type'):
                survey_forms = DocumentConversion.objects.all()
            elif user.user_type == "SUPERADMIN":
                survey_forms = DocumentConversion.objects.all()
            elif user.user_type == "PROJECT_MANAGER":
                if hasattr(user, 'company') and user.company:
                    survey_forms = DocumentConversion.objects.filter(Q(created_by__company=user.company))
                else:
                    survey_forms = DocumentConversion.objects.none()
            else:
                if hasattr(user, 'company') and user.company:
                    survey_forms = DocumentConversion.objects.filter(
                        Q(created_by__company=user.company) | Q(created_by__user_type="TEAM")
                    )
                else:
                    survey_forms = DocumentConversion.objects.none()

            cur_date = datetime.datetime.now()
            months = [(datetime.datetime(cur_date.year, i, 1)) for i in range(1, 13)]
            validations_timeline = []
            surveys_timeline = []

            for month_date in months:
                # Always append 0 for validations_timeline (TODO: need to update)
                validations_timeline.append(0)
                # Ensure count is always an integer
                month_count = survey_forms.filter(created_at__month=month_date.month).count() or 0
                surveys_timeline.append(int(month_count))
                if month_date.month == cur_date.month:
                    break

            validated_data["data"] = {
                "validations_timeline": validations_timeline,
                "surveys_timeline": surveys_timeline
            }

        except Exception:
            # Return default empty arrays if any error occurs
            validated_data["data"] = {
                "validations_timeline": [0],
                "surveys_timeline": [0]
            }

        return validated_data