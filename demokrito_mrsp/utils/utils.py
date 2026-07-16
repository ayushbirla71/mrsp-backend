"""core.utils.utils"""

import logging
import string
import secrets
import os
import datetime
import re
import jwt
import pytz
import plotly.graph_objects as go
from reportlab.lib.styles import ParagraphStyle
import pandas as pd
from cryptography.fernet import Fernet
from django.core.files.base import ContentFile
from accounts.models import AccountsBlacklistTokensModel
from demokrito_mrsp.settings import (CRYPT_KEY, MEDIA_PATH, SECRET_KEY,
                           logger, MEDIA_URL)
                           # AZURE_CONTAINER_NAME,  # REMOVED: Azure not used
                           # AZURE_CONTAINER_CLIENT,  # REMOVED: Azure not used
                           # AZURE_URL)  # REMOVED: Azure not used

logger = logging.LoggerAdapter(logger, {"app_name": "core.utils.utils"})

def generate_random_password() -> str:
    """
        This function generate 8 digit random password
    """
    # ? Define character sets
    upper_case = string.ascii_uppercase
    lower_case = string.ascii_lowercase
    special_chars = string.punctuation
    digits = string.digits

    # ? Generate one character from each character set
    password = secrets.choice(upper_case)
    password += ''.join(secrets.choice(lower_case) for _ in range(3))
    password += secrets.choice(special_chars)
    password += ''.join(secrets.choice(digits) for _ in range(3))

    # ? Fill the rest of the password with random characters
    remaining_length = 8 - len(password)
    password += ''.join(secrets.choice(
        string.ascii_letters +
        digits +
        special_chars) for _ in range(remaining_length))

    # ? Shuffle the password to randomize the order
    password_list = list(password)
    secrets.SystemRandom().shuffle(password_list)
    password = ''.join(password_list)
    return password


def extract_serializer_error(serializer: object) -> str | dict:
    """
        This function takes serializer object and
        iterator the error & return's error string or 
        dict if error is too nested
    """
    print(serializer.errors)
    for key in serializer.errors.keys():
        error = serializer.errors[key]
        if isinstance(error, list):
            error = error[0]
        else:
            error = serializer.errors
    return error

def create_path(file_path, sub_path=None):
    """
    Create default media path and a sub-directory if it doesnt exists
    """
    try:
        if not os.path.exists(os.path.join(os.path.abspath(os.curdir), MEDIA_PATH)):
            os.mkdir(os.path.join(os.path.abspath(os.curdir), MEDIA_PATH))
        if not os.path.exists(
            os.path.join(os.path.abspath(os.curdir), MEDIA_PATH, file_path)
        ):
            os.mkdir(os.path.join(os.path.abspath(os.curdir), MEDIA_PATH, file_path))
        if sub_path and (not os.path.exists(
                os.path.join(
                    os.path.abspath(os.curdir), MEDIA_PATH, file_path, sub_path
                )
            )):
            os.mkdir(
                    os.path.join(
                        os.path.abspath(os.curdir), MEDIA_PATH, file_path, sub_path
                    )
                )
    except Exception as e:
        logger.error(f"Error while creating path: {e}")

def save_media(file, path_req=None) -> str:
    """
        Args:
            file(str) -> The file send by the user.
            path_req(None)
        description:
            Custom function for storing the media files (LOCAL STORAGE)
        return:
            media_url
    """
    if path_req:
        file_path = path_req
    else:
        file_path = "CompanyMedia/"
    create_path(file_path)
    curr_date = str(datetime.datetime.now(pytz.utc).timestamp()).replace(".","")
    file_path_name = file_path + curr_date + "." + file.name.split(".")[-1]
    file_name = os.path.join(os.path.abspath(os.curdir), MEDIA_PATH) + file_path_name
    fout = open(file_name, "wb+")
    file_content = ContentFile(file.read())
    for chunk in file_content.chunks():
        fout.write(chunk)
    fout.close()
    # REMOVED: Azure upload - now using local storage
    # with open(file_name, "rb") as data:
    #     AZURE_CONTAINER_CLIENT.upload_blob(file_path_name, data)
    logger.info("File Saved to local storage")
    # Don't remove the file - keep it in local media directory
    # os.remove(file_name)
    media_url = f"{MEDIA_URL}{file_path_name}"
    return media_url


def check_password_custom(password : str)->bool:
    """
        Args:
            password(str) -> The password of the user.
        description:
            Custom function for checking password 
        return:
            True 
    """
    if len(password) < 8 or len(password) > 16:
        return False

    if not any(char in "!@#$%^&*()-_+=." for char in password):
        return False

    if not re.search("\d", password):
        return False

    return True


def is_filter_required(input_key : str, data : dict) -> bool:
    """checking if filter is required for the given key"""
    return data.get(input_key) not in [None, "", "undefined"]


def generate_unique_local_file_name(file_path_name, base_file_name):
    """
    Generate unique file name for local storage (replaces Azure version)
    """
    counter = 1
    new_file_path_name = file_path_name
    while True:
        full_path = os.path.join(os.path.abspath(os.curdir), MEDIA_PATH) + new_file_path_name
        if not os.path.exists(full_path):
            break
        new_file_path_name = file_path_name + base_file_name.split('.')[0] + f"({counter})." + base_file_name.split('.')[-1]
        counter += 1
    return new_file_path_name

def get_file_data(file, path_req=None) -> tuple:
    """
    get file data such as size , type , name (LOCAL STORAGE)
    """
    if path_req:
        file_path = path_req
    else:
        file_path = "attachment_files/"
    create_path(file_path)
    base_file_name = file.name
    curr_date = str(datetime.datetime.now(pytz.utc).timestamp()).replace(".","")
    file_type = file.name.split(".")[-1]
    file_path_name = generate_unique_local_file_name(file_path + curr_date + "." + file_type, base_file_name)
    file_name = os.path.join(os.path.abspath(os.curdir), MEDIA_PATH) + file_path_name
    fout = open(file_name, "wb+")
    file_content = ContentFile(file.read())
    for chunk in file_content.chunks():
        fout.write(chunk)
    fout.close()
    # REMOVED: Azure upload - now using local storage
    # with open(file_name, "rb") as data:
    #     AZURE_CONTAINER_CLIENT.upload_blob(file_path_name, data)
    logger.info("Image Saved to local storage")
    # Don't remove the file - keep it in local media directory
    # os.remove(file_name)
    media_url = f"{MEDIA_URL}{file_path_name}"
    return media_url, file_type, file.name, file.size


def crypt_password(password):
    fernet = Fernet(CRYPT_KEY)
    enc_pass = fernet.encrypt(password.encode())
    enc_pass = enc_pass.decode("utf-8")
    return enc_pass


def decrypt_password(password):
    fernet = Fernet(CRYPT_KEY)
    password = str.encode(password)
    dec_pass = fernet.decrypt(password).decode()
    return dec_pass

def decode_jwt(token : str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return "Token has expired"
    except jwt.InvalidTokenError:
        return "Invalid token"


def encode_jwt(user_id : str) -> str:
    payload = {
        'user_id': user_id,
        'exp': datetime.datetime.now() + datetime.timedelta(days=1)
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm='HS256')
    # PyJWT 2.0+ returns str directly, older versions return bytes
    if isinstance(token, bytes):
        return token.decode()
    return token


def decode_and_validate_jwt_token(token : str):
    """Method to decode and validate if the token is of an active session"""

    try:
        # Replace 'verify' with 'True' to enable signature verification if necessary
        decoded_data = jwt.decode(token, SECRET_KEY, verify=True)
        if not (
            AccountsBlacklistTokensModel.objects.filter(
                user_id = decoded_data["user_id"],
                token = token,
                is_login = True
            ).exists()
        ):
            return None, False

        return decoded_data["user_id"], True
    except Exception as e:
        print('decode jwt', e)
        return None, False
