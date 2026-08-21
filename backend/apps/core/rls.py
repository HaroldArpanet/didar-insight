"""
Row-Level Security helpers.

Every tenant table gets:
  - RLS enabled AND forced (FORCE ROW LEVEL SECURITY matters because
    didar_app, the role Django connects as, OWNS the tables it creates via
    migrate — Postgres exempts owners from RLS unless it is forced).
  - A single USING + WITH CHECK policy comparing `organization_id` to the
    session variable `app.current_org_id`, set per-request by
    apps.tenancy.middleware.TenantScopeMiddleware via `SET LOCAL`.
  - NULLIF(...,'')::uuid so an unset/empty session variable resolves to NULL,
    and `organization_id = NULL` is always false — i.e. fail CLOSED (no rows
    visible) rather than fail open, if the middleware ever fails to run.

Used from each app's migrations, e.g.:

    from apps.core.rls import rls_migration_operations
    operations = [
        migrations.CreateModel(...),
        *rls_migration_operations("datapipeline_customer"),
    ]
"""
from django.db import migrations

_ENABLE_SQL = """
ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON {table}
    USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
    WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
"""

_DISABLE_SQL = """
DROP POLICY IF EXISTS tenant_isolation ON {table};
ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
"""


def rls_migration_operations(table_name: str) -> list:
    return [
        migrations.RunSQL(
            sql=_ENABLE_SQL.format(table=table_name),
            reverse_sql=_DISABLE_SQL.format(table=table_name),
        )
    ]


def set_session_org_context(organization_id):
    """
    For code paths that don't go through TenantScopeMiddleware — one-shot
    management commands (load_golden_dataset, setup/run_golden_ruleset) and
    Celery tasks (apps.datapipeline.tasks, apps.rules_engine.tasks). Uses
    session-scoped set_config (is_local=false) since these aren't
    necessarily inside one request-lifetime transaction the way a view is.
    """
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('app.current_org_id', %s, false)", [str(organization_id)])
