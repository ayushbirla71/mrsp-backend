"""
Management command to test import-export functionality
"""
import os
from django.core.management.base import BaseCommand
from django.conf import settings
from accounts.admin import MenuResource, CompanyResource
from accounts.models import Menu, Company


class Command(BaseCommand):
    help = 'Test import-export functionality for Menu and Company models'

    def add_arguments(self, parser):
        parser.add_argument(
            '--model',
            type=str,
            choices=['menu', 'company', 'both'],
            default='both',
            help='Which model to test (menu, company, or both)'
        )
        parser.add_argument(
            '--action',
            type=str,
            choices=['import', 'export', 'both'],
            default='both',
            help='Which action to test (import, export, or both)'
        )

    def handle(self, *args, **options):
        model = options['model']
        action = options['action']
        
        self.stdout.write(
            self.style.SUCCESS(f'Testing import-export for {model} with action {action}')
        )
        
        if model in ['menu', 'both']:
            self.test_menu_operations(action)
            
        if model in ['company', 'both']:
            self.test_company_operations(action)
            
        self.stdout.write(
            self.style.SUCCESS('Import-export test completed successfully!')
        )

    def test_menu_operations(self, action):
        """Test Menu model import-export operations"""
        self.stdout.write('Testing Menu model operations...')
        
        resource = MenuResource()
        
        if action in ['export', 'both']:
            # Test export
            dataset = resource.export()
            self.stdout.write(f'✅ Menu export successful: {len(dataset)} records')
            
            # Save export to file for verification
            export_file = os.path.join(settings.BASE_DIR, 'sample_data', 'menu_export_test.csv')
            with open(export_file, 'w', encoding='utf-8') as f:
                f.write(dataset.csv)
            self.stdout.write(f'✅ Menu export saved to: {export_file}')
        
        if action in ['import', 'both']:
            # Test import with sample data
            sample_file = os.path.join(settings.BASE_DIR, 'sample_data', 'menu_sample.csv')
            if os.path.exists(sample_file):
                with open(sample_file, 'r', encoding='utf-8') as f:
                    dataset = resource.import_data(f.read(), format='csv')
                    
                if dataset.has_errors():
                    self.stdout.write(
                        self.style.ERROR(f'❌ Menu import errors: {dataset.errors}')
                    )
                else:
                    self.stdout.write(f'✅ Menu import successful: {len(dataset)} records')
            else:
                self.stdout.write(
                    self.style.WARNING(f'⚠️  Sample file not found: {sample_file}')
                )

    def test_company_operations(self, action):
        """Test Company model import-export operations"""
        self.stdout.write('Testing Company model operations...')
        
        resource = CompanyResource()
        
        if action in ['export', 'both']:
            # Test export
            dataset = resource.export()
            self.stdout.write(f'✅ Company export successful: {len(dataset)} records')
            
            # Save export to file for verification
            export_file = os.path.join(settings.BASE_DIR, 'sample_data', 'company_export_test.csv')
            with open(export_file, 'w', encoding='utf-8') as f:
                f.write(dataset.csv)
            self.stdout.write(f'✅ Company export saved to: {export_file}')
        
        if action in ['import', 'both']:
            # Test import with sample data
            sample_file = os.path.join(settings.BASE_DIR, 'sample_data', 'company_sample.csv')
            if os.path.exists(sample_file):
                with open(sample_file, 'r', encoding='utf-8') as f:
                    dataset = resource.import_data(f.read(), format='csv')
                    
                if dataset.has_errors():
                    self.stdout.write(
                        self.style.ERROR(f'❌ Company import errors: {dataset.errors}')
                    )
                else:
                    self.stdout.write(f'✅ Company import successful: {len(dataset)} records')
            else:
                self.stdout.write(
                    self.style.WARNING(f'⚠️  Sample file not found: {sample_file}')
                )

    def get_model_stats(self):
        """Display current model statistics"""
        menu_count = Menu.objects.count()
        company_count = Company.objects.count()
        
        self.stdout.write('\n📊 Current Model Statistics:')
        self.stdout.write(f'   Menus: {menu_count}')
        self.stdout.write(f'   Companies: {company_count}')
        self.stdout.write('')
