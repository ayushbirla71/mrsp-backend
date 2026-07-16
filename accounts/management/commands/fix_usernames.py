from django.core.management.base import BaseCommand
from django.db import connection
from accounts.models import UserModel


class Command(BaseCommand):
    help = 'Fix users with empty usernames and fix admin log sequence'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be done without making changes',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        
        self.stdout.write("🔍 Finding users without usernames...")
        
        # Find users without username
        users_without_username = UserModel.objects.filter(username__isnull=True) | UserModel.objects.filter(username='')
        
        if users_without_username.count() == 0:
            self.stdout.write(self.style.SUCCESS("✅ All users have usernames!"))
        else:
            self.stdout.write(
                self.style.WARNING(f"⚠️  Found {users_without_username.count()} users without usernames")
            )
            
            for user in users_without_username:
                self.stdout.write(f"  - ID: {user.id}, Email: {user.email}, Username: {user.username}")
                
                if not dry_run and user.email:
                    # Generate username from email
                    base_username = user.email.split('@')[0]
                    username = base_username
                    counter = 1
                    while UserModel.objects.filter(username=username).exclude(id=user.id).exists():
                        username = f'{base_username}_{counter}'
                        counter += 1
                    user.username = username
                    user.save()
                    self.stdout.write(
                        self.style.SUCCESS(f"    ✅ Fixed: username set to '{username}'")
                    )
        
        # Fix admin log sequence
        self.stdout.write("\n🔍 Checking admin log sequence...")
        
        with connection.cursor() as cursor:
            cursor.execute("SELECT MAX(id) FROM django_admin_log")
            max_id = cursor.fetchone()[0] or 0
            
            cursor.execute("SELECT last_value FROM django_admin_log_id_seq")
            seq_value = cursor.fetchone()[0]
            
            self.stdout.write(f"📊 Max admin log ID: {max_id}")
            self.stdout.write(f"📊 Current sequence value: {seq_value}")
            
            if seq_value <= max_id:
                self.stdout.write(
                    self.style.WARNING(f"⚠️  Sequence is out of sync!")
                )
                if not dry_run:
                    new_val = max_id + 1
                    cursor.execute(
                        "SELECT setval('django_admin_log_id_seq', %s, false)",
                        [new_val]
                    )
                    self.stdout.write(
                        self.style.SUCCESS(f"✅ Sequence fixed to: {new_val}")
                    )
            else:
                self.stdout.write(self.style.SUCCESS("✅ Sequence is correct!"))
        
        if dry_run:
            self.stdout.write(
                self.style.WARNING("\n🔍 DRY RUN - No changes made")
            )
        else:
            self.stdout.write(
                self.style.SUCCESS("\n✅ All fixes applied!")
            )

