

import logging
import threading
from accounts.models import AccountsBlacklistTokensModel
from demokrito_mrsp.utils.constants import SIGNATURE_EXPIRED_MSG
from demokrito_mrsp.utils.emails import send_an_email
from demokrito_mrsp.utils.utils import encode_jwt
from demokrito_mrsp.settings import logger
from rest_framework_jwt.settings import api_settings
from rest_framework_jwt.authentication import (
    JSONWebTokenAuthentication,
    get_authorization_header,
)
from rest_framework import exceptions
from django.contrib.auth import get_user_model
from django.utils.encoding import smart_str
from django.utils.translation import gettext as _
from django.template.loader import render_to_string

logger = logging.LoggerAdapter(logger, {"app_name": "demokrito_mrsp.utils.utils"})


def forgot_password_send_email(user_instance : get_user_model, ui_host : str)->None:

    token = encode_jwt(str(user_instance.id))
    context = {
        "username": user_instance.username,
        "ui_route": f"{ui_host}auth/signin?action=reset-password&user_token={token}"
    }
    message = render_to_string("auth/forgot_password.html", context)
    
    thread = threading.Thread(
        target=send_an_email,
        kwargs={
            "receiver_email": [user_instance.email],
            "subject": "Demokrito | Forgot password",
            "body": message
        }
    )
    thread.start()


def new_user_send_email(user_instance : get_user_model, ui_host : str)->None:
    token = encode_jwt(str(user_instance.id))
    context = {
        "username": user_instance.username,
        "ui_route": f"{ui_host}auth/signin?action=reset-password&user_token={token}"
    }
    message = render_to_string("auth/create_user.html", context)
    
    thread = threading.Thread(
        target=send_an_email,
        kwargs={
            "receiver_email": [user_instance.email],
            "subject": f"Demokrito | Welcome {user_instance.username}!",
            "body": message
        }
    )
    thread.start()

class CustomAuthentication(JSONWebTokenAuthentication):
    """
    Authentication Class for users
    """

    www_authenticate_realm = "api"

    def get_token_from_request(self, request):
        """
            Extracts the token from the given HTTP request.
        """
        auth = get_authorization_header(request).split()
        auth_header_prefix = api_settings.JWT_AUTH_HEADER_PREFIX.lower()
        try:
            backlist_obj = AccountsBlacklistTokensModel.objects.get(
                token=auth[1].decode("utf-8"), is_login=True)
        except Exception as e:
            msg = _("Signature has expired.")
            logger.warning(e)
            raise exceptions.AuthenticationFailed(msg)

        if not auth:
            if api_settings.JWT_AUTH_COOKIE:
                return request.COOKIES.get(api_settings.JWT_AUTH_COOKIE)
            return None

        if smart_str(auth[0].lower()) != auth_header_prefix:
            return None

        if len(auth) == 1:
            msg = _("Invalid Authorization header. No credentials provided.")
            logger.warning(msg)
            raise exceptions.AuthenticationFailed(msg)
        elif len(auth) > 2:
            msg = _(
                "Invalid Authorization header. Credentials string "
                "should not contain spaces."
            )
            raise exceptions.AuthenticationFailed(msg)

        if not backlist_obj.is_login:
            msg = _(SIGNATURE_EXPIRED_MSG)
            logger.warning(msg)
            raise exceptions.AuthenticationFailed(msg)

        return auth[1]