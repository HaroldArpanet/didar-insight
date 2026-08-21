# apps/core

## What this module does

The shared foundation every other app builds on: the base model every
tenant-scoped table inherits from, the code that turns that inheritance into
a real Postgres RLS policy, the audit log, and the base DRF viewset that
scopes list/create endpoints to the caller's organization.

## Why it exists

Without a shared base, "every tenant table gets an RLS policy" would be a
convention developers have to remember per-app instead of a property the
type system (well, the migration system) enforces. Centralizing it here
means a new app can't accidentally forget it — `TenantScopedModel` and
`rls_migration_operations` make the correct thing the easy thing.

## How it works technically

- **`TenantScopedModel`** (`apps/core/models.py`): abstract base with a
  UUID primary key and a non-nullable `organization` FK. Every business-data
  model across every app subclasses this.
- **`apps/core/rls.py`**: `rls_migration_operations(table_name)` returns the
  `ENABLE`/`FORCE ROW LEVEL SECURITY`/`CREATE POLICY` SQL (see
  `docs/architecture/tenancy.md` for the policy itself) as a Django
  `RunSQL` migration operation — every app's `000X_enable_rls.py` migration
  is a one-line loop calling this per table. `set_session_org_context()` is
  the same mechanism used outside the request/middleware context (Celery
  tasks, management commands).
- **`apps/core/management/commands/enable_rls.py`**: a safety-net command
  that introspects every `TenantScopedModel` subclass via Django's app
  registry and verifies (fixing if needed) that RLS is actually
  enabled+forced+policied on its table — belt-and-suspenders against a
  migration that forgot to call `rls_migration_operations`. Run automatically
  by `entrypoint.sh` after `migrate`.
- **`AuditLogEntry`**: append-only, written explicitly (`apps/core/audit.py:
  log_action`) from the specific sensitive call sites the master spec
  requires logged — platform_admin cross-org access, pipeline/rule
  approvals — not a blanket request-logging middleware, which would bury
  the events worth finding under routine traffic.
- **`OrgScopedModelViewSet`**: base DRF viewset that filters list querysets
  to the caller's organization and auto-stamps `organization` on create.
  This is defense-in-depth / correct scoping for list endpoints, not the
  actual security boundary — RLS is.

## Known limitations and v2

- **`AuditLogEntry` has no retention policy or archival** — it grows
  unbounded. Fine for a demo, a real deployment would want a retention/export
  strategy.
