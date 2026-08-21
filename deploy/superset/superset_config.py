"""
Minimal Superset config for the didar-insight add-on stack.

Two separate Postgres concerns, deliberately not conflated:
  1. Superset's OWN metadata store (dashboards, charts, its user table) —
     SQLALCHEMY_DATABASE_URI below, a distinct database
     (SUPERSET_METADATA_DB, default 'superset_metadata') on the same
     Postgres server, NOT the application's `didar_insight` database.
  2. The didar_insight application data Superset would query AS A DATA
     SOURCE once connected (added as a "database" inside the Superset UI,
     using the BYPASSRLS platform-admin role — Superset needs to see all
     organizations' rows to apply its OWN per-org Row Level Security rules
     on top, one rule per organization generated at provisioning time,
     filtering every dataset on `organization_id = '<org uuid>'`).

NOT implemented in this build: the provisioning-time RLS rule generation and
the "dynamically generate a dashboard from a rule set's output schema via
the Superset API" feature (section 5). Documented here as the intended
design so the gap is explicit rather than silent — see
docs/architecture/analytics.md "known limitations".
"""
import os

SECRET_KEY = os.environ.get("SUPERSET_SECRET_KEY", "changeme")

SQLALCHEMY_DATABASE_URI = (
    f"postgresql+psycopg2://{os.environ.get('DATABASE_USER')}:{os.environ.get('DATABASE_PASSWORD')}"
    f"@{os.environ.get('DATABASE_HOST')}:{os.environ.get('DATABASE_PORT')}"
    f"/{os.environ.get('SUPERSET_METADATA_DB', 'superset_metadata')}"
)

FEATURE_FLAGS = {
    "EMBEDDED_SUPERSET": True,
}
