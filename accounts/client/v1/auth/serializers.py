import logging
from rest_framework import serializers
from rest_framework_jwt.settings import api_settings
from rest_framework_jwt.serializers import JSONWebTokenSerializer
from django.contrib.auth import get_user_model, authenticate
from django.utils.translation import gettext as _
from django.db.models import Q
from django.db import transaction
from accounts.client.v1.utils.auth_utils import forgot_password_send_email, new_user_send_email
from accounts.models import AccountsBlacklistTokensModel,Company
from demokrito_mrsp.settings import (SERVER_HOST, UI_HOST, logger,)
from demokrito_mrsp.utils.constants import INCORRECT_EMAIL, INCORRECT_PASSWORD, NEW_PASSWORD_SAME_AS_OLD_PASSWORD, PASSWORD_STRING_VALIDATION_MSG, USER_DOESNT_EXIST_MSG, USER_EMAIL_ALREADY_EXISTS_MESSAGE, USER_ID_DOES_NOT_EXIST, USER_NOT_ACTIVE, USER_USERNAME_ALREADY_EXISTS_MESSAGE
from demokrito_mrsp.utils.generic_serializers import CoreGenericIdValidatorSerializer
from demokrito_mrsp.utils.paginators import get_paginated_data
from demokrito_mrsp.utils.utils import check_password_custom, decode_jwt



jwt_payload_handler = api_settings.JWT_PAYLOAD_HANDLER
jwt_encode_handler = api_settings.JWT_ENCODE_HANDLER
jwt_decode_handler = api_settings.JWT_DECODE_HANDLER
jwt_get_username_from_payload = api_settings.JWT_PAYLOAD_GET_USERNAME_HANDLER

api_logger = logging.LoggerAdapter(logger,{"app_name":"accounts.client.v1.auth.serializers"})

class CustomJWTSerializer(JSONWebTokenSerializer):
    """Custom JWT serializer"""
    username_field = "email"
    api_logger = logging.LoggerAdapter(logger, {"app_name": "CustomJWTSerializer"})

    def validate(self, data):
        """validating user input for login"""
        try:
            password = data.get("password")
            email = data.get("email")
            error_list = []
            user_obj = get_user_model().objects.get(Q(email__iexact=email) | Q(username__iexact=email))
            self.api_logger.info(f"User Id: {user_obj.id}")
            if not user_obj.check_password(password):
                error_list.append({
                    "password": INCORRECT_PASSWORD
                    })
                raise serializers.ValidationError({"message": error_list})

            if not user_obj.is_active:
                error_list.append({"email": USER_NOT_ACTIVE})

                raise serializers.ValidationError({"message": error_list})

            credentials = {"username": user_obj.email, "password": password}
            user = authenticate(**credentials)
            if user:
                self.api_logger.info(f"Authenticated user: {user_obj.id}")
                payload = jwt_payload_handler(user)
                return {"token": jwt_encode_handler(payload), "user": user}
            else:
                error_list.append({"authentication": "Failed"})
                raise serializers.ValidationError({"message": "Authentication failed"})

        except get_user_model().DoesNotExist:
            # error_list.append({"email": "User with this email does not exist"})
            raise serializers.ValidationError(
                {"message": {"email": "Uh-oh! It appears that the email entered is incorrect."}}
            )
        except Exception as e:
            if (
                str(e)
                == "{'message': [{'password': ErrorDetail(string='Uh-oh! It appears that the password entered is incorrect.', code='invalid')}]}"
            ):
                raise serializers.ValidationError(
                    {"message": {"password": INCORRECT_PASSWORD}}
                )
            elif (
                str(e)
                == "{'message': [{'email': ErrorDetail(string='Uh-oh! It appears that the account is not yet active', code='invalid')}]}"
            ):
                raise serializers.ValidationError(
                    {"message": {"email": USER_NOT_ACTIVE}}
                )
            raise serializers.ValidationError(str(e))


class AccountsAuthForgotPasswordSerializer(serializers.Serializer):
    """AccountsAuthForgotPasswordSerializer"""
    email = serializers.CharField(required=True)   
    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsAuthForgotPasswordSerializer"}
    )

    def validate(self, attrs):
        """Validate forgot password"""
        if not get_user_model().objects.filter(email=attrs["email"]):
            raise serializers.ValidationError(INCORRECT_EMAIL)
        return attrs

    def create(self, validated_data):
        """Creation forgot password"""
        email = validated_data["email"]
        user_instance = get_user_model().objects.get(email__iexact = email)
        forgot_password_send_email(user_instance, UI_HOST)
        return validated_data


class AccountsAuthForgotPasswordUpdateSerializer(serializers.Serializer):

    user_token = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)

    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsAuthForgotPasswordUpdateSerializer"}
    )

    def validate(self, attrs):
        """Validate forgot password"""
        decoded_jwt = decode_jwt(attrs["user_token"])
        if isinstance(decoded_jwt, str):
            raise serializers.ValidationError(decoded_jwt)
        try:
            user_instance = get_user_model().objects.get(id=decoded_jwt["user_id"])
        except get_user_model().DoesNotExist:
            raise serializers.ValidationError(USER_DOESNT_EXIST_MSG)

        if user_instance.check_password(attrs["new_password"]):
            raise serializers.ValidationError(NEW_PASSWORD_SAME_AS_OLD_PASSWORD)

        if not check_password_custom(attrs["new_password"]):
            raise serializers.ValidationError(PASSWORD_STRING_VALIDATION_MSG)
        attrs["user_id"] = decoded_jwt["user_id"]
        return attrs

    def create(self, validated_data):
        user_instance = get_user_model().objects.get(id=validated_data["user_id"])
        user_instance.set_password(validated_data["new_password"])
        user_instance.save()
        return validated_data


class AccountsAuthLogoutSerializer(serializers.Serializer):

    logger = logging.LoggerAdapter(
        logger, {"app_name": "AccountsAuthLogoutSerializer"}
    )

    def validate(self, attrs):
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        with transaction.atomic():
            login_obj = AccountsBlacklistTokensModel.objects.get(user=request.user, is_login=True)
            login_obj.is_login = False
            login_obj.is_delete = True
            login_obj.save()
        return validated_data



class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name"]


class AccountsCreateUserSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    username = serializers.CharField(required=True)
    user_type = serializers.CharField(required=True)
    company = serializers.PrimaryKeyRelatedField(
        queryset=Company.objects.all(), required=False, allow_null=True
    )
    # company_name = serializers.Mode(
    #     required=False, allow_blank=True, allow_null=True, read_only=True
    # )

    class Meta:
        model = get_user_model()
        fields = ["username", "email", "profile_picture", "user_type", "company"]

    def validate(self, data):
        if get_user_model().objects.filter(email=data["email"]).exists():
            raise serializers.ValidationError(USER_EMAIL_ALREADY_EXISTS_MESSAGE)

        if get_user_model().objects.filter(username=data["username"]).exists():
            raise serializers.ValidationError(USER_USERNAME_ALREADY_EXISTS_MESSAGE)

        # Ensure company is required for Project Manager
        if data.get("user_type") == "PROJECT_MANAGER" and not data.get("company"):
            raise serializers.ValidationError({"company": "Company is required for Project Managers."})
        return data

    def create(self, validated_data):
        request = self.context.get("request")
        creator = request.user if request else None

        # If TEAM user → inherit creator's company
        if validated_data.get("user_type") == "TEAM" and creator:
            validated_data["company"] = getattr(creator, "company", None)

        with transaction.atomic():
            user_instance = get_user_model().objects.create(**validated_data)
            new_user_send_email(user_instance, UI_HOST)

        return user_instance



class AccountsUpdateUserSerializer(serializers.Serializer):
    id = serializers.CharField(required=True)
    username = serializers.CharField(required=False)
    email = serializers.EmailField(required=False)
    user_type = serializers.CharField(required=False)

    queryset = get_user_model().objects.all()

    def validate(self, data):
        if not get_user_model().objects.filter(id = data["id"]).exists():
            raise serializers.ValidationError(USER_ID_DOES_NOT_EXIST)

        if (data.get("email") and
            get_user_model().objects.filter(
                email = data["email"]).exclude(id = data["id"]).exists()):
            raise serializers.ValidationError(USER_EMAIL_ALREADY_EXISTS_MESSAGE)

        if (data.get("username") and
            get_user_model().objects.filter(
                username = data["username"]).exclude(id = data["id"]).exists()):
            raise serializers.ValidationError(USER_USERNAME_ALREADY_EXISTS_MESSAGE)

        return data


    def create(self, validated_data):

        initial_data = validated_data.copy()
        request_data = self.context["request"].data
        user_instance = self.queryset.get(id = validated_data["id"])
        with transaction.atomic():
            pk = validated_data.pop("id")
            print("prof", type(request_data.get("profile_picture")))
            print(validated_data)
            self.queryset.filter(id = pk).update(**validated_data)
            user_instance = self.queryset.get(id = pk)
            if "profile_picture" in request_data:
                user_instance.profile_picture = request_data["profile_picture"] if request_data["profile_picture"] != "null" else None
                user_instance.save()
        return initial_data


class AccountsDeleteUserSerializer(CoreGenericIdValidatorSerializer,
                                   serializers.Serializer):
    """
    Serializer for deleting user
    """
    id = serializers.UUIDField(required=True)

    INCORRECT_ID_ERROR_MESSAGE = USER_ID_DOES_NOT_EXIST

    class Meta:
        model = get_user_model()
        fields = ["id"]

    queryset = Meta.model.objects.all()

    def create(self, validated_data):
        self.queryset.filter(
            id=validated_data['id']).delete()
        return validated_data


class AccountsUserListSerializer(serializers.ModelSerializer):
    profile_picture = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = [
            "id",
            "username",
            "email",
            "profile_picture",
            "user_type",
            "can_delete",
            "company"
        ]

    def get_profile_picture(self, obj):
        if not obj.profile_picture:
            return None
        return f"{SERVER_HOST}{obj.profile_picture.url}"

    def get_can_delete(self, obj):
        # Survey form dependency removed
        return True


class AccountsUserListPaginatedSerializer(serializers.Serializer):
    custom_data = serializers.JSONField(required =False)

    def create(self, validated_data):
        try:
            params = self.context["request"].GET.dict()
            page = params.get("page", 1)
            queryset = self.context["queryset"]
            # print('queryset serializer', queryset)
            data = get_paginated_data(
                request= self.context["request"],
                queryset = queryset,
                page=page,
            )
            serializer = AccountsUserListSerializer(data["results"], many = True, context = {"user" : self.context["request"].user})
            data["results"] = serializer.data
        except Exception as e:
            print("messed", str(e))
            data = {}
        validated_data["custom_data"] = data
        return validated_data

class AccountsGetUserDataSerializer(serializers.Serializer):
    data = serializers.JSONField(required=False)

    def validate(self, attrs):
        params = self.context["request"].GET.dict()
        if not get_user_model().objects.filter(id = params["id"]).exists():
            raise serializers.ValidationError(USER_ID_DOES_NOT_EXIST)
        return attrs

    def create(self, validated_data):
        params = self.context["request"].GET.dict()
        instance = get_user_model().objects.get(id = params["id"])
        try:
            serialized_data = AccountsUserListSerializer(instance, many=False).data
        except Exception as e:
            print("failed", str(e))
            serialized_data = {}
        validated_data["data"] = serialized_data
        return validated_data
