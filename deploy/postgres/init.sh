#!/usr/bin/env bash
# Runs once, automatically, on first Postgres container init (mounted into
# /docker-entrypoint-initdb.d/, executed by the official postgres image as
# the bootstrap superuser). Creates the two application-facing roles used by
# the platform, distinct from that bootstrap superuser (POSTGRES_USER):
#
#   didar_app            — normal application traffic. NOT superuser, NOT
#                           owner-exempt (tables get FORCE ROW LEVEL SECURITY
#                           in Django migrations), so every query it runs is
#                           subject to the tenant RLS policy, including its
#                           own writes.
#   didar_platform_admin  — internal support/debugging role with BYPASSRLS.
#                           Used ONLY by the platform_admin-only internal
#                           endpoint in apps/tenancy, never by ordinary org
#                           traffic, and every use is audit-logged at the
#                           application layer. See docs/architecture/tenancy.md.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    -- CREATEDB is granted so Django's test runner (manage.py test / pytest-django)
    -- can create+drop its throwaway test database using this same role — the RLS
    -- isolation test (apps/tenancy/tests/test_rls_isolation.py) needs to run as
    -- this exact non-superuser, non-owner-exempt role to prove anything. A
    -- stricter production setup could split this into a separate CI-only role
    -- instead of granting CREATEDB to the app role; not done here for simplicity.
    CREATE ROLE didar_app LOGIN PASSWORD '${POSTGRES_APP_PASSWORD}' NOSUPERUSER CREATEDB NOCREATEROLE NOBYPASSRLS;
    CREATE ROLE didar_platform_admin LOGIN PASSWORD '${POSTGRES_PLATFORM_ADMIN_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE BYPASSRLS;

    GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO didar_app, didar_platform_admin;
    GRANT USAGE, CREATE ON SCHEMA public TO didar_app;
    GRANT USAGE ON SCHEMA public TO didar_platform_admin;

    ALTER DEFAULT PRIVILEGES FOR ROLE didar_app IN SCHEMA public
        GRANT SELECT ON TABLES TO didar_platform_admin;
    ALTER DEFAULT PRIVILEGES FOR ROLE didar_app IN SCHEMA public
        GRANT SELECT, USAGE ON SEQUENCES TO didar_platform_admin;
EOSQL
