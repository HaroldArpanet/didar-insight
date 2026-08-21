from django.db import migrations

from apps.core.rls import rls_migration_operations

TENANT_TABLES = ["assistant_chatsession", "assistant_chatmessage"]


class Migration(migrations.Migration):
    dependencies = [("assistant", "0002_initial")]

    operations = [op for table in TENANT_TABLES for op in rls_migration_operations(table)]
