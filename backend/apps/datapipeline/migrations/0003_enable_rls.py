from django.db import migrations

from apps.core.rls import rls_migration_operations
from apps.datapipeline.models import TENANT_TABLES


class Migration(migrations.Migration):
    dependencies = [("datapipeline", "0002_initial")]

    operations = [op for table in TENANT_TABLES for op in rls_migration_operations(table)]
