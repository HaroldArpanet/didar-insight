from django.db import migrations

from apps.core.rls import rls_migration_operations

TENANT_TABLES = [
    "rules_engine_ruleset",
    "rules_engine_rulesetversion",
    "rules_engine_rulerun",
    "rules_engine_decisionrecord",
    "rules_engine_rulerunnodelog",
]


class Migration(migrations.Migration):
    dependencies = [("rules_engine", "0002_initial")]

    operations = [op for table in TENANT_TABLES for op in rls_migration_operations(table)]
