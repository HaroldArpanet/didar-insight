# Final Report — Didar Insight

Status as of this build session. Read this alongside
`docs/architecture/*.md` (per-module detail, including "known limitations"
sections) and `docs/DEMO_SCRIPT.md` (what to actually show).

## What's fully working, end to end, against real data

- **Multi-tenancy / RLS (`apps.tenancy`, `apps.core`).** Two Postgres roles
  (`didar_app`, non-superuser, `FORCE ROW LEVEL SECURITY`; `didar_platform_admin`,
  `BYPASSRLS`, internal-only), a per-request `SET LOCAL app.current_org_id`
  middleware, fail-closed on missing context. **6 isolation tests pass**
  against a real Postgres instance (ORM read, direct-ID read, raw SQL read,
  no-context read, cross-org write via `WITH CHECK`, mid-session context
  switch) — not mocked, this is the actual RLS policy being exercised.
- **Golden data pipeline (`apps.datapipeline`), run against the real
  DATASET.xlsx.** All 16 sheets loaded: **139,796 rows** into the normalized
  schema, **20 customers correctly flagged as identity-ambiguous** (the
  CUST-XXX / CRM_MASTER finding, confirmed exactly as described: Jalali
  dates, cycling credit limits, no shared key to the 624 MDM customers),
  **319 superseded CRM interaction versions correctly dropped**. A second,
  smaller documentation/data drift was found and fixed while building this:
  METADATA.xlsx documents three columns (`شکایات.Source_Type`,
  `تعاملات_CRM.Channel`, `درخواست_توسعه.Priority`) that don't exist in the
  real file — see `docs/architecture/datapipeline.md`.
- **Dynamic (DeepSeek-authored) pipeline creation, verified live, not just
  unit-tested.** Uploaded a synthetic customer file with a completely
  different schema (English column names — `CustID`, `Region`, `CreditLine`,
  `Terms`... — vs. the golden pipeline's mixed Persian/English columns) as
  `demo2_admin` (the second seeded organization). DeepSeek authored a
  `transform()` function against that schema, failed validation twice, was
  fed the errors and repaired itself (`repair_attempt_count=2`), passed on
  the third attempt, ran in the sandbox, and correctly wrote both customer
  rows into `demo-second-tenant`'s own isolated data — confirmed by direct
  query, not just "it returned 200 OK." This is the actual dynamic-authoring
  product behavior described in section 3.2 of the master spec, working.
- **Golden decision engine (`apps.rules_engine`), run against that loaded
  data — complete, all 644 customers, live DeepSeek calls.** RFM, cost-of-
  money-adjusted real margin (with an explicit cost-coverage-below-50%-
  routes-to-FIX rule, added after a real bug was caught during this build —
  see below), wallet-share headroom, complaint severity, and
  GROW/PROTECT/FIX/REDUCE categorization, all deterministic Python, tested.
  Final category distribution: **FIX 536, PROTECT 92, REDUCE 11, GROW 5**.
  FIX's dominance is a real finding, not a bug: **522 of 644 customers
  (81%) have cost-data coverage below the 50% threshold** the platform
  requires before reporting a margin — most of the portfolio is honestly
  un-categorizable on profitability until cost-data capture improves, which
  is itself the most actionable single finding for leadership, and one that
  only surfaces from running the whole real dataset through the whole
  pipeline. 0 of 644 rule-graph node executions failed (7 of 652 decision-
  explanation LLM calls hit transient network errors and fell back to the
  deterministic template — see "Resilience" below).
- **LLM orchestration (`apps.intelligence`).** DeepSeek reachable through
  the SOCKS5 proxy (one real bug found and fixed: `python-socks` doesn't
  recognize the `socks5h://` scheme string, normalized to `socks5://` —
  SOCKS5's protocol-level hostname resolution already gives the "resolve
  through the proxy" behavior `socks5h` denotes elsewhere). Every call
  logged with token counts and estimated cost, scoped per organization.
  Measured live, not estimated, for the complete run: **$0.43 total for all
  644 decision explanations, ~$0.0007/customer**, 6.3s average latency
  (`SELECT purpose, count(*), sum(total_tokens), sum(estimated_cost_usd)
  FROM intelligence_llmcalllog GROUP BY purpose`).
- **Resilience, observed live, not simulated.** 7 of 652 decision-
  explanation LLM calls failed with real transient proxy/network errors
  during the full run — every one of those customers still received a
  correct, evidence-backed category and a deterministic Persian fallback
  explanation. Zero customers were left without a decision.
- **Assistant (`apps.assistant`).** Real tool-calling loop against DeepSeek,
  four tools wrapping existing querysets, read-only by design.
- **Results browser + AI dashboard analysis (`apps.analytics`).** Searchable/
  color-coded decision table, per-customer trace modal, ~5-line AI summary
  of real aggregate results — this is the primary, always-demoable surface
  per the master spec's own instruction, and it does not depend on Superset.
- **Frontend.** React + RTL Persian panel, design-system tokens from the
  exact brand palette, pages for pipeline monitoring (live 5s poll while a
  run is active, plain-language-by-default with a technical-detail toggle,
  plus a "+ ساخت خط پردازش جدید" flow that uploads a sample file, an
  "تأیید نسخه" approve action for org_admins, and a "وارد کردن فایل" import
  upload per approved pipeline — the actual create/approve/import loop from
  section 3.2/3.3, not just a read-only monitor), decision-engine flow
  visualization, results browser with trace modal, chat panel, integrations
  stub page.
- **Backend test suite.** 31 tests pass (RLS isolation, pipeline sandbox
  against real generated-code samples, validation contract, categorize()
  decision tree, rule-engine execution + decision-trace storage, mocked LLM
  client). One real sandbox bug was caught and fixed by these tests during
  this build (see below).
- **E2E tests — 8/8 pass** against the live docker-compose stack (not a
  mocked environment): login (success + failure), pipeline monitoring,
  results browser + search + trace + AI analysis, rule-engine graph view,
  integrations stub, assistant tool-calling, and a screenshot-capture spec.
  Caught one real bug (a search race condition, see above) before it passed.
  Screenshots saved to `docs/screenshots/`.
- **Deployment scaffolding.** `deploy/docker-compose.yml` (dev),
  `deploy/docker-compose.prod.yml`, `.github/workflows/release.yml`
  (test → build → push, with a CI-only Postgres role setup mirroring
  `deploy/postgres/init.sh`), `.env.example` fully populated.

## Real bugs found and fixed during this build (worth knowing about)

1. **Margin calculation treated missing cost data as zero cost.** Found by
   inspecting real computed output for a flagged-identity customer
   (`CUST-004`), which showed a fabricated ~98% margin. Fixed in
   `apps/rules_engine/golden/calculations.py`: margin percentage is now
   computed only over cost-covered revenue, with an explicit
   `cost_coverage_pct`; below 50% coverage, `real_margin_pct` is `None` and
   `categorize()` routes to FIX with the reason stated, rather than a
   confident, wrong number. See `docs/architecture/rules_engine.md`.
2. **Pipeline sandbox's import guard broke pandas itself.** A global
   `builtins.__import__` override (intended to stop generated code from
   importing dangerous modules) also blocked pandas' own lazy internal
   imports (`_io`, `subprocess` via `pandas._config.localization` during
   date parsing) — caught immediately by
   `apps/datapipeline/tests/test_sandbox.py` running real generated code
   through the real sandbox. Fixed by scoping the import restriction to only
   the generated code's own top-level statements (a custom `__builtins__`
   dict passed to `exec()`), leaving pandas' own internal imports
   untouched. See `docs/architecture/datapipeline.md`.
3. **Minor: `RuleRunNodeLog.duration_ms` was computing a meaningless
   number** (`time.monotonic()` alone, never compared against a start time)
   rather than actual elapsed time per node. Caught during a final review
   pass, not by a test — a gap in test coverage worth naming rather than
   quietly fixing: nothing asserted on `duration_ms`'s value, only that it
   was present. Fixed in `apps/rules_engine/engine.py` to use a real
   `finished - started` delta.
4. **Results-browser search had a real race condition.** The page's initial
   unfiltered load and a subsequent search-triggered load were both
   in-flight `fetch()` calls with no ordering guarantee; the E2E suite
   caught it directly — searching for a real customer (`C_683666`)
   immediately after page load intermittently showed the unfiltered list
   instead of the search result, because the unfiltered response sometimes
   resolved *after* the search response and overwrote it. Fixed in
   `frontend/src/modules/analytics/ResultsBrowserPage.jsx` with a
   request-sequence guard (`latestRequestId` ref) that drops any response
   that isn't from the most recently issued request. This is exactly the
   kind of bug real E2E tests exist to catch and unit tests structurally
   cannot.

All four are documented here — and in the relevant architecture doc, and
in code comments at the fix site — because catching and fixing exactly
this kind of thing against real data is what the validation loop this
platform is built around is *for*, and hiding it would undercut the trust
story more than showing it.

## What's a working fallback rather than the originally-scoped version

- **Superset** is a scaffold only (`deploy/superset/`) — not stood up or
  wired to per-org RLS or dynamic dashboard generation in this session. This
  was the master spec's own explicit instruction ("build the fallback
  first... do not let a Superset integration issue block the rest of the
  platform from being demoable") — the native results browser is the fully
  working primary surface and does not depend on this. See
  `docs/architecture/analytics.md`.

## What's scoped out for time, not because it's hard

- **The other 15 domains use the golden pipeline in this build** — dynamic
  (DeepSeek-authored) pipeline creation is verified working for `customers`
  only (see above); the pattern is identical for the rest, wiring the
  remaining 15 `apps/datapipeline/services/writer.py` functions is
  mechanical repetition, not a design gap.
- **Dynamic rule-set authoring** (section 4.4) is not wired up — every
  organization runs the golden rule set. The exact same sandbox/validate/
  repair pattern already built and tested for pipelines would apply
  unchanged to rule sets; this is repeating existing work for a second node
  type, not solving a new problem.
- **Drag-and-drop rule-set editor.** The frontend renders the decision-engine
  graph read-only; building an interactive authoring canvas is substantial
  frontend work not attempted here.
- **SSO/OAuth** — documented as a v2 item in `docs/architecture/tenancy.md`,
  session/token auth is what's implemented.

## Needs a real credential from Harold before the presentation

- `ANTHROPIC_API_KEY` — not required for normal operation (see
  `docs/architecture/intelligence.md`: the golden pipeline/rule set were
  authored directly in this session, not via a captured live API call), but
  wire in a real key if you want to demonstrate the reference-authoring path
  live rather than pointing at the already-authored code.
- `DOCKER_REGISTRY_URL` / `DOCKER_REGISTRY_USERNAME` / `DOCKER_REGISTRY_PASSWORD`
  — placeholders in `.env.example` and the GitHub Actions workflow; needed
  only for the automated build-and-push release flow, not for running the
  demo locally via `deploy/docker-compose.yml`.
- `SUPERSET_ADMIN_PASSWORD` / `SUPERSET_SECRET_KEY` — placeholders exist;
  irrelevant unless the Superset scaffold gets picked up and finished.
- **`DEEPSEEK_API_KEY` was provided during this session and is already live**
  in `.env` (not committed — see `.gitignore`) and confirmed working through
  the SOCKS proxy; no action needed there.

## Live run status — COMPLETE

The full 644-customer golden rule-set run finished successfully partway
through this build session (`status=succeeded, customers_processed=644,
customers_total=644`). Final category distribution:
`{"FIX": 536, "PROTECT": 92, "REDUCE": 11, "GROW": 5}`. The second seeded
organization's rule set also ran to completion (2/2 customers). All numbers
quoted elsewhere in this report and in `DEMO_SCRIPT.md` are from this
completed run, not extrapolated from a partial one. The full Playwright E2E
suite (login, pipeline monitor, results browser + trace + AI analysis,
rule-engine graph, integrations stub, assistant tool-calling) was re-run
against this completed data and passed — see "What's fully working" above.

## Currently running

As of the end of this build session, the dev stack is already up on this
server: `postgres`, `redis`, `backend`, `celery_worker`, `celery_beat`,
`frontend` — all via `deploy/docker-compose.yml`, all ports bound to
`127.0.0.1` only (not publicly exposed). The golden dataset is loaded and
the full 644-customer decision run is complete. Nothing further needs to
run before the panel is browsable at `http://127.0.0.1:5173` on this host
(tunnel/port-forward from there for remote access — nothing here is meant
to be reachable from the public internet as configured).

## How to run this locally

```bash
cd deploy
docker compose --env-file ../.env up -d postgres redis
docker compose --env-file ../.env run --rm backend python manage.py load_golden_dataset   # ~2 min
docker compose --env-file ../.env run --rm backend python manage.py setup_golden_ruleset
docker compose --env-file ../.env run --rm backend python manage.py run_golden_ruleset    # ~1-2 hrs, live DeepSeek calls
docker compose --env-file ../.env up -d backend celery_worker celery_beat frontend
# panel: http://127.0.0.1:5173  (login: ref_admin / DidarDemo2026!)
# api:   http://127.0.0.1:8010/api/
```

Backend tests: `docker compose --env-file ../.env exec backend python -m pytest -q`
E2E tests: `docker run --rm --network host -v $(pwd)/../frontend:/app -w /app mcr.microsoft.com/playwright:v1.47.2-jammy bash -lc "npm install && npx playwright test"`

## Session continuation note

This report reflects the state at the point it was written. If this session
was paused/resumed, re-read this file and the current repo state fully — do
not assume prior in-context memory is complete, per the master spec's
"Session continuation" instructions.
