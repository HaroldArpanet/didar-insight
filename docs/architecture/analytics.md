# apps/analytics

## What this module does

This is where a sales manager actually looks at the output: a searchable,
color-coded table of every customer's current category, a click-through to
that customer's full decision trace, and a one-click AI summary of what the
current results mean.

## Why it exists

A correct decision engine that nobody can browse isn't a product. This
module is the "answer first" surface the demo script leads with — the
judging criteria's "decision value" question is answered by what's on this
screen, not by the pipeline or rule-engine internals.

## How it works technically

- **Native results browser is the primary surface, not a fallback bolted on
  later.** `DecisionRecordViewSet` (in `apps.rules_engine`, reused here
  rather than duplicated) serves the searchable/paginated/color-coded table
  directly from Postgres; the React `ResultsBrowserPage` renders it with
  `CategoryBadge` (GROW=green/PROTECT=blue/FIX=amber/REDUCE=red, using the
  master palette's status colors, never the WordPress preset palette) and
  opens a trace modal per customer via `DecisionRecordViewSet.trace`.
- **Superset is deliberately an enhancement layer on top**, per the master
  spec's explicit instruction not to let a Superset integration issue block
  the rest of the platform from being demoable. `apps.analytics.Dashboard`
  is a thin link record (name, optional `superset_dashboard_id`, an LLM-
  proposed `definition`) that the results browser does not depend on.
- **"تحلیل داشبورد‌ها با هوش مصنوعی"** (`services.generate_dashboard_analysis`)
  sends structured aggregate results from the latest successful `RuleRun` —
  category counts, low-confidence customer count, run metadata — to the
  runtime LLM and returns a ~5-line plain-Persian summary, logged as a
  `DashboardAIAnalysis` row. The results-browser page calls a
  `quick-analysis` endpoint that lazily creates a default Dashboard row so
  this works without requiring a pre-built Superset dashboard first.

## Why these choices and not alternatives

- **Structured query results over a screenshot** for the AI analysis
  feature: an LLM reading a screenshot has to re-derive numbers it might get
  wrong; sending the actual aggregate query result means every number in the
  summary is traceable to a real query, and it's dramatically cheaper in
  tokens.
- **Reusing `DecisionRecordViewSet` instead of a parallel analytics-owned
  read model:** the master spec explicitly warns against the assistant (and
  by the same logic, analytics) duplicating business logic other pages
  already have. One query surface, one source of truth for "what is this
  customer's current category."

## Known limitations and v2

- **Superset itself is a scaffold, not a working integration** in this
  build: `deploy/superset/docker-compose.superset.yml` and
  `superset_config.py` exist and describe the intended design (per-org Row
  Level Security rules generated at organization-provisioning time,
  connecting with the `BYPASSRLS` platform-admin role so Superset can apply
  its *own* RLS layer on top), but were not stood up and wired end-to-end in
  this session — this was a deliberate scope cut per the master spec's own
  "build the fallback first" instruction, not an oversight. See
  `docs/FINAL_REPORT.md` for exact status.
- **"Dynamically generate a dashboard from a rule set's output schema"** via
  the Superset API is therefore also not implemented — `Dashboard.definition`
  models the data shape for it but nothing populates it yet.
- **Customer search is by `Customer_ID` substring only** — no fuzzy match or
  search-by-attribute (segment, category) beyond the existing category
  filter on the results table.
