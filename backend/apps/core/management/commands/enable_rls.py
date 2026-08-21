"""
Safety-net command: verifies every TenantScopedModel subclass has RLS
enabled + forced + policy present, and fixes any that don't. The real
enabling happens in each app's migrations (apps.core.rls); this command
exists so `entrypoint.sh` and CI can assert the invariant holds rather than
trusting that every migration remembered to call it.
"""
from django.apps import apps as django_apps
from django.core.management.base import BaseCommand
from django.db import connection

from apps.core.models import TenantScopedModel


class Command(BaseCommand):
    help = "Ensure Postgres RLS is enabled+forced with a tenant_isolation policy on every tenant-scoped table."

    def handle(self, *args, **options):
        fixed = []
        checked = 0
        with connection.cursor() as cursor:
            for model in django_apps.get_models():
                if not (issubclass(model, TenantScopedModel) and not model._meta.abstract):
                    continue
                checked += 1
                table = model._meta.db_table
                cursor.execute(
                    "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = %s::regclass",
                    [table],
                )
                row = cursor.fetchone()
                if not row:
                    self.stderr.write(f"  ! table {table} does not exist yet, skipping")
                    continue
                rowsecurity, forcerowsecurity = row
                cursor.execute(
                    "SELECT 1 FROM pg_policies WHERE tablename = %s AND policyname = 'tenant_isolation'",
                    [table],
                )
                has_policy = cursor.fetchone() is not None

                if rowsecurity and forcerowsecurity and has_policy:
                    continue

                if not has_policy:
                    cursor.execute(
                        f"""
                        CREATE POLICY tenant_isolation ON {table}
                            USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
                            WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
                        """
                    )
                if not rowsecurity:
                    cursor.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
                if not forcerowsecurity:
                    cursor.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
                fixed.append(table)

        self.stdout.write(self.style.SUCCESS(f"Checked {checked} tenant-scoped tables."))
        if fixed:
            self.stdout.write(self.style.WARNING(f"Fixed RLS on: {', '.join(fixed)}"))
        else:
            self.stdout.write(self.style.SUCCESS("All tenant tables already had RLS enabled+forced+policy."))
