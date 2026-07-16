"""Constants to use throughout the application"""

EXCEPTION_MESSAGE = "Something went wrong"
DEFAULT_API_SUCCESS_MESSAGES = {
    "POST": "Created successfully",
    "PUT": "Updated successfully",
    "DELETE": "Deleted successfully",
    "GET" : "Success"
}
SUCCESS_MSG = "Success"

SIGNATURE_EXPIRED_MSG = "Signature has expired."
USER_DOESNT_EXIST_MSG = "User does not exist"
INCORRECT_EMAIL = "Invalid email address entered"
USER_NOT_ACTIVE = "Uh-oh! It appears that the account is not yet active"
INCORRECT_PASSWORD = "Uh-oh! It appears that the password entered is incorrect."

DEAFULT_INCORRECT_ID_ERROR_MESSAGE = "Id does not exist"

PASSWORD_CHANGE_SUCESSFULLY_MESSAGE = {
    "POST": "Link for updating your password has been successfully sent to your email ID",
    "PUT" : "Password Changed Successfully"
}

LOGOUT_SUCESSFULLY_MESSAGE = {
    "POST": "Logged out successfully",
}

PASSWORD_STRING_VALIDATION_MSG = {
   "PUT": "Password must have atleast one special character,one integer and should be between 8 to 16 characters"
}

PASSWORD_STRING_VALIDATION = "Password must have atleast one special character,one integer and should be between 8 to 16 characters"

NEW_PASSWORD_SAME_AS_OLD_PASSWORD = "New password cannot be the same as current one"

INCORRECT_CURRENT_PASSWORD = "Current password is incorrect"

USER_EMAIL_ALREADY_EXISTS_MESSAGE = "User with this email already exists"

USER_USERNAME_ALREADY_EXISTS_MESSAGE = "User with this username already exists"

USER_ID_DOES_NOT_EXIST = "User with this ID does not exist"

USERS_SUCCESS_MESSAGE = {
    "POST": "User created successfully",
    "PUT": "User updated successfully",
    "GET" : "Success",
    "DELETE" : "User deleted successfully"
}


SURVEY_FORM_SUCCESS_MESSAGE = {
    "POST": "Survey created successfully",
    "PUT": "Survey updated successfully",
    "GET" : "Success",
    "DELETE" : "Survey deleted successfully"
}



RES_VALIDATION_SUCCESS_MESSAGE = {
    "POST": "Response validation created successfully",
    "PUT": "Response validation updated successfully",
    "GET" : "Success",
    "DELETE" : "Response validation deleted successfully"
}

RES_VALIDATION_GENERATE = {
    "POST": "ML parsing started for response validation...",
}