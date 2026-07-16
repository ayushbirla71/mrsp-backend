from django.db import migrations, models


def create_menu_data(apps, schema_editor):
    Menu = apps.get_model('accounts', 'Menu')
    menu_items = [
        {
            'name': 'Accounts',
            'slug': 'accounts',
            'backend_url': '/api/accounts/',
            'frontend_url': '/accounts',
            'logo_focus': 'accountsFocus',
            'logo_on_focus': 'accountsUnfocus',
            'active': True
        },
        {
            'name': 'Dashboard',
            'slug': 'dashboard',
            'backend_url': '/api/dashboard/',
            'frontend_url': '/dashboard',
            'logo_focus': 'dashboardFocus',
            'logo_on_focus': 'dashboardUnfocus',
            'active': True
        },
        {
            'name': 'Document Converter',
            'slug': 'document-converter',
            'backend_url': '/api/document-converter/',
            'frontend_url': '/document-converter',
            'logo_focus': 'document_converter_focus',
            'logo_on_focus': 'document_converter_on_focus',
            'active': True
        },
        {
            'name': 'Notifications',
            'slug': 'notifications',
            'backend_url': '/api/notifications/',
            'frontend_url': '/notifications',
            'logo_focus': 'notifications_focus',
            'logo_on_focus': 'notificationsUnfocus',
            'active': True
        }
    ]
    
    for item in menu_items:
        Menu.objects.create(**item)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_menu'),
    ]

    operations = [
        migrations.AddField(
            model_name='menu',
            name='frontend_url',
            field=models.CharField(max_length=200, null=True),
        ),
        migrations.RunPython(create_menu_data),
    ]
