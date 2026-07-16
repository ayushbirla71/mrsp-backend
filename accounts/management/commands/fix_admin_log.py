from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.contrib.admin.models import LogEntry


class Command(BaseCommand):
    help = 'Fix duplicate primary keys in django_admin_log table'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be done without making changes',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']

        self.stdout.write("🔍 Checking admin log table and sequence...")

        with connection.cursor() as cursor:
            # Check current sequence value
            cursor.execute("SELECT last_value FROM django_admin_log_id_seq")
            seq_value = cursor.fetchone()[0]

            # Check maximum ID in table
            cursor.execute("SELECT MAX(id) FROM django_admin_log")
            max_id = cursor.fetchone()[0] or 0

            self.stdout.write(f"📊 Current sequence value: {seq_value}")
            self.stdout.write(f"📊 Maximum ID in table: {max_id}")

            # Find duplicate primary keys
            cursor.execute("""
                SELECT id, COUNT(*) as count
                FROM django_admin_log
                GROUP BY id
                HAVING COUNT(*) > 1
                ORDER BY count DESC
            """)
            duplicates = cursor.fetchall()

            if duplicates:
                self.stdout.write(
                    self.style.WARNING(f"⚠️  Found {len(duplicates)} duplicate admin log IDs")
                )
                for dup_id, count in duplicates:
                    self.stdout.write(f"  - ID {dup_id}: {count} entries")
            else:
                self.stdout.write("✅ No duplicate entries found")

            # Check if sequence is out of sync
            if seq_value <= max_id:
                self.stdout.write(
                    self.style.WARNING(f"⚠️  Sequence is out of sync! Sequence: {seq_value}, Max ID: {max_id}")
                )
                needs_fix = True
            else:
                needs_fix = len(duplicates) > 0

            if not needs_fix:
                self.stdout.write(
                    self.style.SUCCESS("✅ Admin log table is healthy!")
                )
                return
            
            self.stdout.write(
                self.style.WARNING(f"⚠️  Found {len(duplicates)} duplicate admin log IDs")
            )
            
            for dup_id, count in duplicates:
                self.stdout.write(f"  - ID {dup_id}: {count} entries")
            
            if dry_run:
                self.stdout.write(
                    self.style.WARNING("🔍 DRY RUN - No changes made")
                )
                return
            
            # Fix the issues
            self.stdout.write("🔧 Fixing admin log issues...")

            with transaction.atomic():
                if duplicates:
                    # Remove duplicate entries (keep the first occurrence)
                    self.stdout.write("🗑️  Removing duplicate entries...")
                    cursor.execute("""
                        DELETE FROM django_admin_log
                        WHERE ctid NOT IN (
                            SELECT MIN(ctid)
                            FROM django_admin_log
                            GROUP BY id
                        )
                    """)
                    deleted_count = cursor.rowcount
                    self.stdout.write(f"✅ Removed {deleted_count} duplicate entries")

                # Fix sequence regardless (this is the main issue)
                self.stdout.write("🔧 Fixing sequence...")
                cursor.execute("SELECT MAX(id) FROM django_admin_log")
                max_id = cursor.fetchone()[0] or 0

                # Reset the sequence to start after the maximum ID
                cursor.execute(f"""
                    SELECT setval('django_admin_log_id_seq', {max_id + 1}, false)
                """)

                # Get new sequence value to confirm
                cursor.execute("SELECT last_value FROM django_admin_log_id_seq")
                new_seq_value = cursor.fetchone()[0]

                self.stdout.write(
                    self.style.SUCCESS(
                        f"✅ Fixed sequence! New value: {new_seq_value} (Max ID: {max_id})"
                    )
                )

                # Final verification
                cursor.execute("""
                    SELECT id, COUNT(*) as count
                    FROM django_admin_log
                    GROUP BY id
                    HAVING COUNT(*) > 1
                """)
                remaining_duplicates = cursor.fetchall()

                if remaining_duplicates:
                    self.stdout.write(
                        self.style.ERROR(
                            f"❌ Still have {len(remaining_duplicates)} duplicates remaining"
                        )
                    )
                else:
                    self.stdout.write(
                        self.style.SUCCESS("✅ All issues resolved!")
                    )
