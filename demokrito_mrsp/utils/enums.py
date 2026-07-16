"""Enums"""

from demokrito_mrsp.utils.generic_enum_utils import EnumChoices

class UserTypeEnums(EnumChoices):
    """UserTypeEnums"""
    SUPERADMIN = "SUPERADMIN"
    PROJECT_MANAGER = "PROJECT_MANAGER"
    TEAM = "TEAM"

