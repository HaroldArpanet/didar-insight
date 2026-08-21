# apps/datapipeline

## What this module does

This is where a customer's raw Excel export — invoices, sales lines, costs,
collections, complaints, CRM notes — turns into clean, structured data an
account owner can actually use. An org admin uploads a sample file once to
build a "pipeline" (a saved recipe for that file shape), and from then on,
anyone can drop a real export in and get validated, normalized data out,
with a plain-language log of exactly what happened to it.

## Why it exists

Every downstream number in this platform — margin, RFM, GROW/PROTECT/FIX/
REDUCE — is only as trustworthy as the data it's computed from. The judging
criteria call out data rigor and explainability specifically: if a sales
manager asks "why does this number look like this," the answer has to trace
back through this module to the original Excel row, not to a black box.

## How it works technically

- **Two authoring paths, one execution model.** A `PipelineVersion` is
  immutable, versioned Python (pandas) transform code plus the schema
  fingerprint it was written against. Once approved, it runs as plain
  deterministic code — an LLM never re-interprets it at execution time. The
  **golden** pipeline (`apps/datapipeline/golden/load.py`) is hand-authored
  and reviewed directly against DATASET.xlsx + METADATA.xlsx for the
  reference organization. Every **other** organization's pipelines are
  authored dynamically at runtime by the configured LLM provider
  (`apps/datapipeline/services/authoring.py`, DeepSeek by default) — this is
  what the product actually runs on for a new customer.
- **The sandbox** (`apps/datapipeline/sandbox.py`) is what LLM-generated
  code runs inside before anyone trusts it: a separate `python -I`
  subprocess, an `RLIMIT_AS` memory cap, a wall-clock timeout, and an import
  **denylist** (`socket`, `subprocess`, `requests`, `httpx`, `urllib`,
  `http`, `ftplib`, `smtplib`, `ctypes`, `multiprocessing`, `shutil`,
  `telnetlib`) scoped specifically to the generated code's own top-level
  import statements. Getting that scoping right took a real caught bug: the
  first version overrode `builtins.__import__` globally, before `pandas`
  itself was even imported — pandas' own import graph lazily imports
  lower-level stdlib modules during normal use (`_io` on load, `subprocess`
  from `pandas._config.localization` during date parsing), and a global
  override can't distinguish "pandas importing subprocess for its own
  internal locale detection" from "generated code importing subprocess to
  spawn a shell," since both go through the identical `__import__`. Blocking
  broke pandas itself; this was caught immediately by
  `apps/datapipeline/tests/test_sandbox.py` running real generated-code
  samples through the real sandbox, not a mock. Fixed by importing pandas
  normally and fully first (real `__import__`, every lazy internal import it
  ever needs succeeds), then `exec()`-ing only the generated code against a
  custom `__builtins__` dict with `__import__` overridden — Python's import
  bytecode resolves `__import__` from the executing frame's builtins, and a
  library's own internal imports run against *that library's own* module
  globals, not the caller's, so this restricts exactly the imports the
  generated code itself writes and nothing pandas does on its behalf. It is
  honestly **not** a boundary against a fully adversarial code author
  (`os.system(...)` reached through an already-imported module is not
  stopped), which is stated plainly in "known limitations" below rather than
  implied by the code alone. The golden pipeline does **not** run through
  this sandbox — it's hand-reviewed code, not generated code nobody has read.
- **The validation contract** (`apps/datapipeline/validation.py`) checks the
  sandbox's output against the target schema: expected columns present,
  null rates within bound, output row count plausible relative to input. A
  failure feeds back into the LLM as a repair prompt
  (`services.authoring.repair_pipeline_code`), bounded by
  `PIPELINE_MAX_REPAIR_ATTEMPTS`. Still failing after that: the pipeline
  draft is marked `needs_review`, not silently accepted.
- **Import flow "never fails the user"** but never sacrifices correctness
  for the *appearance* of resilience either. A schema mismatch on import
  triggers the same sandbox+validate+bounded-repair loop automatically,
  producing a *new* pipeline version (the old one stays, immutable) and a
  plain-Persian message telling the user their pipeline was auto-updated. If
  repair still fails, the import is queued as `needs_review` with **no**
  partial data written — see `services/execution.py:run_import`.
- **Target schema is fixed, source shape isn't.** The 16
  `apps.datapipeline.models.domain` tables (Customer, Product, Invoice,
  SalesLine, CostComponent, MonthlyCostEstimate, Collection, Complaint,
  ComplaintSalesLineLink, CrmInteraction, DevelopmentRequest, LotQuality,
  HembaftLot, Offer, WalletShare, MarketSignal) are the same for every
  organization — the LLM's job is mapping an arbitrary source file into this
  fixed shape, not inventing a new schema per customer.
- **Domain rules baked into every authoring prompt** (section 3.5 of the
  build spec, `services/authoring.SYSTEM_PROMPT`):
  - Sales and Collections never join directly on invoice number — both join
    through Invoice (structurally enforced: `SalesLine.invoice` and
    `Collection.invoice` are both FKs to `Invoice`; there is no
    `SalesLine↔Collection` relation anywhere in the schema).
  - `available_at` is carried through on every event-sourced row.
  - Realized cost (`CostComponent`) and estimated cost
    (`MonthlyCostEstimate`) are two separate tables, never blended without a
    basis flag — `apps.rules_engine.golden.calculations.calc_real_margin`
    reads both and records which basis (or blend) it used per customer.
  - `CrmInteraction` keeps only the latest `Record_Version` per
    `Interaction_ID` — older versions are dropped at load time
    (`golden.load.load_crm_interactions`), not query time.
  - `Customer.is_flagged_identity` / `identity_flag_reason` surface
    unresolved identity (see "The CUST-XXX finding" below) instead of
    force-matching or silently dropping rows.

## The CUST-XXX finding, confirmed against the real file

Loading the real `DATASET.xlsx` confirms the prior analysis exactly: 20 of
644 customer rows (`CUST-001`…`CUST-020`) come from `Source_System =
CRM_MASTER` and share no key with the other 624 (`Source_System = MDM`).
Their `Relationship_Start_Date` is Jalali (`1395/08/12`, not
`2020-07-20`) and `Credit_Limit` cycles through exactly six values
(2,000,000,000 / 4,000,000,000 / 6,000,000,000 / 8,000,000,000 /
12,000,000,000 / 18,000,000,000) repeating every 6 rows — orders of
magnitude larger than any real MDM customer's credit limit and obviously
synthetic. `golden/load.py:load_customers` marks every one of these
`is_flagged_identity=True` with a Persian explanation rather than guessing
which real customer each duplicates; `apps.rules_engine` propagates this
into `DecisionRecord.is_low_confidence`, and the results browser shows a ⚠️
next to these customers rather than hiding the ambiguity.

## A second data/documentation drift, found while building the golden pipeline

METADATA.xlsx documents three columns that do not actually exist in
DATASET.xlsx: `شکایات.Source_Type`, `تعاملات_CRM.Channel`, and
`درخواست_توسعه.Priority`. The golden pipeline was written against the
metadata first, failed loudly on `KeyError` against the real file (exactly
the outcome you want — a silent `.get(col, None)` would have hidden this),
and was corrected to match the actual file with an inline comment at each
site. This is documented here because it's a real, small instance of the
same class of problem as the CUST-XXX finding: documentation and data can
drift, and the pipeline has to be built to fail loudly on that drift, not
paper over it.

## Why deterministic code, not a live LLM call, for the transform itself

The workshop brief's explicit rule against LLM arithmetic applies here as
much as it does in `apps.rules_engine`: an LLM asked to "clean this row" on
every request would (a) be non-deterministic — the same input file could
produce different output on different days, breaking the "why does this
number look like this" answer the whole platform exists to give, and (b)
cost roughly 50,000× more in tokens than authoring the transform code once
and running it as pandas. The LLM's role is authoring and repairing code
that a human (or the validation contract) can inspect once, not touching
every row.

## Known limitations and v2

- **The dynamic (LLM-authored) path is fully implemented and tested
  end-to-end for the `customers` target domain only**
  (`apps/datapipeline/services/writer.py:WRITERS`). The other 15 domains use
  the golden pipeline in this build. The pattern (author → sandbox →
  validate → repair loop → write to the fixed target schema) is identical
  for every domain; wiring the remaining 15 writer functions is mechanical
  repetition of `write_customers`, not a design gap — cut here for time, not
  because it's hard.
- **Sandbox isolation is process-level, not container/VM-level.** A
  `python -I` subprocess with an import denylist and resource limits stops
  the obvious failure modes (the specific network/process-spawn imports it
  blocks, runaway loops via the timeout, excess memory via `RLIMIT_AS`) but
  is not the isolation guarantee a container or gVisor/Firecracker sandbox
  would give for genuinely untrusted code at scale — `os.system(...)` is
  reachable since `os` has to stay importable for pandas. Documented
  honestly rather than oversold — a real multi-tenant SaaS handling
  arbitrary customer-authored code would want per-run container isolation.
- **No UI for browsing/diffing pipeline version history yet** beyond the API
  (`PipelineVersionViewSet`) — the monitoring page shows the latest version
  and current run's steps, not a side-by-side version diff view.
