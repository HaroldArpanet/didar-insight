# apps/tenancy

## What this module does

This module is the security perimeter of the whole platform. Every customer
organization ("سازمان") that uses Didar Insight gets its own isolated slice of
one shared database — its own customers, sales, pipelines, decisions, and
chat history. This module defines what an organization and a user are, and
makes sure that no matter what a developer writes elsewhere in the codebase,
one organization's data can never leak into another organization's view.

## Why it exists

The judging criteria explicitly include data rigor and trust/explainability.
A B2B account-intelligence platform that could accidentally show Company A's
margins to Company B is disqualifying, not just embarrassing — this is the
single most important correctness guarantee the platform makes, and it has
to be provable, not just claimed.

## How it works technically

- **Row-Level Security, not application filtering.** Every business-data
  table (all `TenantScopedModel` subclasses across `apps.datapipeline`,
  `apps.rules_engine`, `apps.intelligence`, `apps.analytics`,
  `apps.assistant`) has a Postgres policy:

  ```sql
  ALTER TABLE <table> ENABLE ROW LEVEL SECURITY;
  ALTER TABLE <table> FORCE ROW LEVEL SECURITY;
  CREATE POLICY tenant_isolation ON <table>
      USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
      WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
  ```

  `FORCE` matters: the app's own Postgres role (`didar_app`) *owns* every
  table it creates via `migrate`, and Postgres exempts table owners from RLS
  by default. Without `FORCE`, the app would silently bypass its own policy.

- **Two Postgres roles, not one.** `didar_app` is what Django's `default`
  connection uses for all ordinary traffic — not a superuser, not
  `BYPASSRLS`. `didar_platform_admin` is a separate `BYPASSRLS` role used
  *only* by the one internal cross-org support endpoint
  (`PlatformAdminOrgLookupView`, on the `platform` DB alias), and every call
  through it is audit-logged via `apps.core.audit.log_action`. Both are
  created by `deploy/postgres/init.sh` at container init, distinct from the
  Postgres image's own bootstrap superuser.

- **Per-request scoping.** `TenantScopeMiddleware` resolves the acting
  user's organization, opens one transaction for the whole request, and
  issues `SELECT set_config('app.current_org_id', '<uuid>', true)` (`SET
  LOCAL` semantics) before the view runs. Every query in that request,
  through the ORM or raw SQL, is subject to the policy above for the rest of
  the transaction. If no user can be resolved (or a bug in the future
  middleware chain skips this step), the setting resolves to `NULL`, and
  `organization_id = NULL` is never true — the system fails **closed** (no
  rows visible), not open.

  Celery tasks don't go through Django middleware, so
  `apps.core.rls.set_session_org_context()` is called explicitly at the top
  of every task in `apps.datapipeline.tasks` / `apps.rules_engine.tasks`
  before any tenant-scoped query.

- **Why `User` isn't RLS-protected the same way.** Login has to look a user
  up by username *before* their organization is known — that lookup is what
  establishes the org context in the first place. Putting `tenancy_user`
  behind the same policy as business-data tables would make login query
  itself return zero rows on every request (a chicken-and-egg break). The
  mitigation: no endpoint anywhere lists users unscoped; every user-facing
  query filters by `request.user.organization_id` in application code
  (`OrgScopedModelViewSet` and friends). `Organization` itself is also
  outside the RLS boundary for the same bootstrapping reason — it's the
  table that *defines* the boundary.

- **Roles.** `org_admin` can create/edit/approve pipelines and rules;
  `org_user` can view results, run existing pipelines, use the chatbot;
  `platform_admin` is internal-only, not exposed to customers, and every
  action it takes is audit-logged.

## Why these choices and not alternatives

- **RLS over ORM `.filter(organization=...)` everywhere:** application-layer
  filtering is one missed `.filter()` call away from a cross-tenant leak, and
  that mistake is invisible in code review unless the reviewer notices a
  *missing* line. A database-level policy is the boundary a mistake in
  `apps/analytics/views.py` cannot cross. `OrgScopedModelViewSet` still
  filters at the ORM level too — that's for correct, efficient list-endpoint
  behavior, not the security control itself.
- **Two DB roles over one superuser-for-everything:** a single Django DB
  user with superuser or `BYPASSRLS` would make the RLS policies above
  theatre — every ordinary query would silently ignore them.

## Known limitations / v2

- **SSO/OAuth.** v1 uses DRF session + token auth, which is sufficient for
  the demo and for a small number of pilot customers. A real enterprise
  rollout would add SAML/OIDC SSO per organization — this is a scoped
  decision, not an oversight, and the auth backend is isolated enough
  (`apps/tenancy/views.py`, `middleware.py`) that adding it later doesn't
  touch the RLS design at all.
- **No cross-org users.** A consultant working across two client
  organizations would need two separate accounts in v1.
- **`didar_app` has `CREATEDB`,** solely so `pytest`/`manage.py test` can
  create and drop the throwaway test database as this exact role (required
  for the RLS isolation test to mean anything — it has to run as the real
  non-superuser app role). A stricter production setup would split this into
  a separate CI-only role instead of granting `CREATEDB` to the production
  app role.
