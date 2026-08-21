from django.db import migrations

from apps.core.rls import rls_migration_operations

TENANT_TABLES = ["analytics_dashboard", "analytics_dashboardaianalysis"]


class Migration(migrations.Migration):
    dependencies = [("analytics", "0002_initial")]

    operations = [op for table in TENANT_TABLES for op in rls_migration_operations(table)]
