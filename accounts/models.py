import uuid
from django.db import models
from django.contrib.auth.models import (
    AbstractBaseUser,
    PermissionsMixin,
    BaseUserManager,
)
from demokrito_mrsp.utils.enums import UserTypeEnums
from demokrito_mrsp.utils.generic_models import CoreGenericModel

# Create your models here.
class CustomUserManager(BaseUserManager):
    """Custom user manager to create superuser or user"""

    def create_superuser(self, email, password):
        """for super user creation"""
        if email is None:
            raise ValueError("email")

        email = self.normalize_email(email)
        user = self.model(email=email)
        user.is_superuser = True
        user.is_active = True
        user.is_staff = True
        user.user_type = "SUPERADMIN"

        user.set_password(password)

        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        """for user creation"""
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password is not None:
            user.set_password(password)
        user.save(using=self._db)
        return user


class Company(models.Model):
    name = models.CharField(max_length=255 ,  unique=True , db_index= True)
    address =  models.CharField(max_length=255 , null = True , blank=True)
    xml_count =  models.IntegerField(default=0) # Allowed xml count for the company
    used_xml_count =  models.IntegerField(default=0) # Used xml count for the company
    menus = models.ManyToManyField('Menu', blank=True, related_name='companies')

    class Meta:
        ordering = ['-id']
    
    def __str__(self):
        return f"{self.name}"

class Menu(models.Model):
    ACTIVE_CHOICES = [
        (1, 'Active'),
        (0, 'Inactive'),
    ]
    
    name = models.CharField(max_length=255, unique=True, db_index=True)
    slug = models.CharField(max_length=255, null=True, blank=True)
    backend_url = models.CharField(max_length=255, null=True, blank=True)
    frontend_url = models.CharField(max_length=255, null=True, blank=True)
    logo_focus = models.CharField(max_length=255, null=True, blank=True)
    logo_un_focus = models.CharField(max_length=255, null=True, blank=True)
    active = models.IntegerField(choices=ACTIVE_CHOICES, default=1)
    created = models.DateTimeField(auto_now_add=True)  # This will only set during creation
    modified = models.DateTimeField(auto_now=True)  # This will update on every save

    class Meta:
        ordering = ['-id']
    
    def __str__(self):
        return f"{self.name}"


# Configuration for each menu for each company
class CountConfiguration(models.Model):
    ACTIVE_CHOICES = [
        (1, 'Active'),
        (0, 'Inactive'),
    ]
    name = models.CharField(max_length=255, null=True, blank=True)
    company = models.ForeignKey(Company,on_delete=models.CASCADE, related_name='count_configurations')
    menu = models.ForeignKey(Menu,on_delete=models.CASCADE ,)
    total_count = models.IntegerField(default=0)
    count_used = models.IntegerField(default=0)
    active = models.IntegerField(choices=ACTIVE_CHOICES, default=1)
    created = models.DateTimeField(auto_now_add=True)  # This will only set during creation
    modified = models.DateTimeField(auto_now=True)  # This will update on every save

    class Meta:
        ordering = ['-id']
    
    def __str__(self):
        return f"{self.company.name} - {self.menu.name}"

class UserModel(AbstractBaseUser, PermissionsMixin, CoreGenericModel):
    """User model"""
    id = models.UUIDField(default=uuid.uuid1, unique=True, primary_key=True, editable=False)
    username = models.CharField(max_length=100, null=True, blank=True, unique=True)
    email = models.EmailField(blank=True, max_length=255, null=True, unique=True)
    profile_picture = models.FileField(null=True,blank=True ,upload_to="user-profile-pictures")
    country_code = models.CharField(max_length=20, null=True, blank=True)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    last_login = models.DateTimeField(null=True, blank=True)
    timezone_info = models.CharField(max_length=50, null=True, blank=True)
    user_type = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        choices=UserTypeEnums.choices(),
    )
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    is_admin = models.BooleanField(default=False)
    # created_by_manager_id = models.CharField(max_length=100, null=True, blank=True)
    # company_name = models.CharField(max_length=255, null=True, blank=True)
    company = models.ForeignKey(Company,on_delete=models.CASCADE, null=True, blank=True)
    groups = models.ManyToManyField(
        'auth.Group',
        related_name='UserModel_groups',
        blank=True,
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        related_name='UserModel_user_permissions',
        blank=True,
    )

    USERNAME_FIELD = "email"

    objects = CustomUserManager()

    class Meta:
        db_table = "USERS"

    def __str__(self):
        return str(self.email)

    def has_perm(self, perm, obj=None):
        return True

    def has_module_perms(self, app_label):
        return True


class AccountsBlacklistTokensModel(CoreGenericModel):
    token = models.CharField(max_length=500)
    user = models.ForeignKey(
        UserModel, related_name="BlacklistTokensModel_user", on_delete=models.CASCADE
    )
    is_login = models.BooleanField(default=True)
    is_delete = models.BooleanField(default=False)


    class Meta:
        db_table = "BLACKLIST_TOKENS"
        unique_together = ("token", "user")
        verbose_name = "Blacklist Token Model"
        verbose_name_plural = "Blacklist Token Models"


class AccountsLoginAnalyticsModel(CoreGenericModel):
    """AccountsLoginAnalyticsModel"""
    ip_address = models.CharField(max_length=500, null=True, blank=True)
    user = models.ForeignKey(
        UserModel, on_delete=models.CASCADE, related_name="LoginAnalyticsModel_user"
    )
    login_count = models.IntegerField(default=0)
    device_name = models.CharField(max_length=500, null=True, blank=True)
    token = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "LOGIN_ANALYTICS"
        verbose_name = "Login Analytics Model"
        verbose_name_plural = "Login Analytics Model"

