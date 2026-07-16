from django.contrib import admin
from import_export import resources, fields
from import_export.admin import ImportExportModelAdmin
from import_export.widgets import ManyToManyWidget

from accounts.models import UserModel, Company, Menu, CountConfiguration

# Import-Export Resources
class MenuResource(resources.ModelResource):
    """Resource class for Menu model import/export"""

    class Meta:
        model = Menu
        fields = ('id', 'name', 'slug', 'backend_url', 'frontend_url',
                 'logo_focus', 'logo_un_focus', 'active', 'created', 'modified')
        export_order = ('id', 'name', 'slug', 'backend_url', 'frontend_url',
                       'logo_focus', 'logo_un_focus', 'active', 'created', 'modified')
        import_id_fields = ('id',)
        skip_unchanged = True
        report_skipped = True

    def dehydrate_active(self, menu):
        """Convert active field to human readable format for export"""
        return 'Active' if menu.active == 1 else 'Inactive'

    def before_import_row(self, row, **kwargs):
        """Process row data before import"""
        # Convert human readable active status back to integer
        if 'active' in row:
            if row['active'].lower() in ['active', '1', 'true']:
                row['active'] = 1
            else:
                row['active'] = 0


class CompanyResource(resources.ModelResource):
    """Resource class for Company model import/export"""

    menus = fields.Field(
        column_name='menus',
        attribute='menus',
        widget=ManyToManyWidget(Menu, field='name', separator='|')
    )

    class Meta:
        model = Company
        fields = ('id', 'name', 'address', 'xml_count', 'used_xml_count', 'menus')
        export_order = ('id', 'name', 'address', 'xml_count', 'used_xml_count', 'menus')
        import_id_fields = ('id',)
        skip_unchanged = True
        report_skipped = True

    def before_import_row(self, row, **kwargs):
        """Process row data before import"""
        # Ensure xml_count and used_xml_count are integers
        if 'xml_count' in row and row['xml_count']:
            try:
                row['xml_count'] = int(row['xml_count'])
            except (ValueError, TypeError):
                row['xml_count'] = 0

        if 'used_xml_count' in row and row['used_xml_count']:
            try:
                row['used_xml_count'] = int(row['used_xml_count'])
            except (ValueError, TypeError):
                row['used_xml_count'] = 0


# Register your models here.

class UserResource(resources.ModelResource):
    """Resource class for UserModel import/export"""

    class Meta:
        model = UserModel
        fields = ('id', 'username', 'email', 'user_type', 'company', 'is_active', 'is_staff')
        export_order = ('id', 'username', 'email', 'user_type', 'company', 'is_active', 'is_staff')
        import_id_fields = ('id',)
        skip_unchanged = True
        report_skipped = True

# admin.site.register(UserModel)

@admin.register(UserModel)
class UserModelAdmin(ImportExportModelAdmin):
    resource_class = UserResource
    list_display = ['id', 'username', 'email', 'user_type', 'company', 'is_active', 'is_staff']
    list_filter = ['user_type', 'company', 'is_active', 'is_staff', 'created_at']
    search_fields = ['username', 'email', 'id']
    ordering = ['-created_at']
    readonly_fields = ['created_at', 'updated_at', 'last_login']


# admin.site.register(Company)

@admin.register(Menu)
class MenuAdmin(ImportExportModelAdmin):
    resource_class = MenuResource
    list_display = ['id','name', 'slug', 'backend_url', 'active', 'created', 'modified']
    list_filter = ['active', 'created', 'modified']
    search_fields = ['name', 'slug', 'backend_url']
    ordering = ['-id']
    readonly_fields = ['created', 'modified']

    # Import/Export settings
    import_export_change_list_template = 'admin/import_export/change_list_import_export.html'
    import_export_change_list_template_is_popup = False

    # Customize the form layout
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'slug', 'active')
        }),
        ('URLs', {
            'fields': ('backend_url', 'frontend_url')
        }),
        ('Logo Settings', {
            'fields': ('logo_focus', 'logo_un_focus'),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created', 'modified'),
            'classes': ('collapse',)
        }),
    )


@admin.register(Company)
class CompanyAdmin(ImportExportModelAdmin):
    resource_class = CompanyResource
    list_display = ['id', 'name', 'address', 'xml_count', 'used_xml_count', 'get_menus_count']
    list_filter = ['name', 'xml_count']
    search_fields = ['name', 'id', 'address']
    ordering = ['-id']
    filter_horizontal = ['menus']  # Better UI for ManyToMany field

    # Import/Export settings
    import_export_change_list_template = 'admin/import_export/change_list_import_export.html'
    import_export_change_list_template_is_popup = False

    # Customize the form layout
    fieldsets = (
        ('Company Information', {
            'fields': ('name', 'address')
        }),
        ('XML Quota Management', {
            'fields': ('xml_count', 'used_xml_count'),
            'description': 'Manage XML conversion quotas for this company'
        }),
        ('Menu Access', {
            'fields': ('menus',),
            'description': 'Select which menus this company has access to'
        }),
    )

    def get_menus_count(self, obj):
        """Display count of menus associated with the company"""
        return obj.menus.count()
    get_menus_count.short_description = 'Menus Count'
    get_menus_count.admin_order_field = 'menus__count'


class CountConfigurationResource(resources.ModelResource):
    """Resource class for CountConfiguration model import/export"""

    company_name = fields.Field(
        column_name='company_name',
        attribute='company',
        widget=fields.widgets.ForeignKeyWidget(Company, 'name')
    )
    menu_name = fields.Field(
        column_name='menu_name',
        attribute='menu',
        widget=fields.widgets.ForeignKeyWidget(Menu, 'name')
    )

    class Meta:
        model = CountConfiguration
        fields = ('id','name' ,'company_name', 'menu_name', 'total_count', 'count_used', 'active', 'created', 'modified')
        export_order = ('id','name' ,'company_name', 'menu_name', 'total_count', 'count_used', 'active', 'created', 'modified')
        import_id_fields = ('id',)
        skip_unchanged = True
        report_skipped = True

    def dehydrate_active(self, config):
        """Convert active field to human readable format for export"""
        return 'Active' if config.active == 1 else 'Inactive'

    def before_import_row(self, row, **kwargs):
        """Process row data before import"""
        # Convert human readable active status back to integer
        if 'active' in row:
            if str(row['active']).lower() in ['active', '1', 'true']:
                row['active'] = 1
            else:
                row['active'] = 0

        # Ensure counts are integers
        if 'total_count' in row and row['total_count']:
            try:
                row['total_count'] = int(row['total_count'])
            except (ValueError, TypeError):
                row['total_count'] = 0

        if 'count_used' in row and row['count_used']:
            try:
                row['count_used'] = int(row['count_used'])
            except (ValueError, TypeError):
                row['count_used'] = 0


@admin.register(CountConfiguration)
class CountConfigurationAdmin(ImportExportModelAdmin):
    resource_class = CountConfigurationResource
    list_display = ['id','name' ,'company', 'menu', 'total_count', 'count_used', 'get_remaining_count', 'active', 'created', 'modified']
    list_filter = ['company', 'menu', 'active', 'created']
    search_fields = ['company__name', 'menu__name']
    ordering = ['-id']
    readonly_fields = ['created', 'modified']
    autocomplete_fields = ['company', 'menu']

    # Import/Export settings
    import_export_change_list_template = 'admin/import_export/change_list_import_export.html'
    import_export_change_list_template_is_popup = False

    # Customize the form layout
    fieldsets = (
        ('Company & Menu', {
            'fields':  ('name','company', 'menu')
        }),
        ('Count Configuration', {
            'fields': ('total_count', 'count_used'),
            'description': 'Configure usage limits for this company-menu combination'
        }),
        ('Status', {
            'fields': ('active',)
        }),
        ('Timestamps', {
            'fields': ('created', 'modified'),
            'classes': ('collapse',)
        }),
    )

    def get_remaining_count(self, obj):
        """Display remaining count"""
        return obj.total_count - obj.count_used
    get_remaining_count.short_description = 'Remaining'
    get_remaining_count.admin_order_field = 'total_count'
    