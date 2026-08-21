from django.db import migrations

from apps.core.rls import rls_migration_operations


class Migration(migrations.Migration):
    dependencies = [("intelligence", "0002_initial")]

    operations = rls_migration_operations("intelligence_llmcalllog")
