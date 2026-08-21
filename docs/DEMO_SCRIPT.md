# Demo Script — 10 minutes

Flagship real example used throughout: **customer `C_683666`**, from the
real DATASET.xlsx loaded into the reference organization, categorized
**FIX** by the completed 644-customer run. It's one of the platform's
highest-value relationships (~153,000,000 in total sales, excellent RFM)
and simultaneously has the worst complaint record in the portfolio: 37
complaints, weighted severity score 83 (highest of any customer), 3
critical, 11 still open — and the platform cannot produce a reliable
real-margin number for this account because realized/estimated cost data
covers only 29% of what's been billed to them. Wallet share is 41% —
real headroom, but not worth pursuing before the other two problems are
fixed. This is the platform's own generated explanation, verbatim:

> «این مشتری با وجود سابقه خرید بالا و امتیاز RFM عالی، به دلیل نبود داده
> کافی هزینه‌ها (فقط ۲۹٪ پوشش)، حاشیه سود واقعی قابل اتکا نیست و نیاز به
> بررسی دستی دارد. همچنین ۳۷ شکایت با شدت بالا (۳ مورد بحرانی) و ۱۱ شکایت
> باز وجود دارد که ریسک رابطه را نشان می‌دهد.»
>
> «پیش از هر اقدام فروش، تیم مالی و پشتیبانی باید هزینه‌های واقعی این
> مشتری را تکمیل و شکایت‌های باز را بررسی کنند؛ سپس با توجه به سهم کم از
> کیف پول (۴۱٪)، یک برنامه توسعه حساب با تمرکز بر رفع نگرانی‌ها و افزایش
> سهم ارائه شود.»

That combination — biggest relationship, worst service record, unverifiable
profitability — is exactly the kind of thing that's easy to miss scrolling a
spreadsheet and impossible to miss on this screen.

**A second, larger finding from the completed run, worth leading the
"validation" section with:** across all 644 customers, **522 (81%) have
cost-data coverage below the 50% threshold** the platform requires before
it will report a margin number at all — `FIX: 536, PROTECT: 92, REDUCE: 11,
GROW: 5`. Most of the portfolio isn't being mis-categorized; it's honestly
un-categorizable on profitability until cost-data capture improves. That is
itself the single most actionable finding for leadership, and it's the kind
of insight that requires running the whole real dataset through the whole
pipeline to see — not something visible from any one spreadsheet.

## 0:00–0:45 — Answer first

"This is `C_683666`. It's one of our largest accounts by revenue, and it has
the worst complaint record of any customer we have — 37 complaints, several
still open, three critical. We also can't currently tell you a reliable
profit margin on this account, because our cost records only cover 29% of
what we've billed them. The system caught all three of those facts
automatically, in Persian, with the evidence attached — that's what this
platform does."

## 0:45–1:30 — Scope

"Didar Insight takes the same messy, multi-system Excel exports every
industrial B2B sales team already has — sales, invoices, collections,
complaints, CRM notes, cost estimates — and turns them into one number per
customer a sales manager can act on today: grow this account, protect it,
fix something first, or pull back. Every number is traceable back to the
source row. Nothing is guessed."

## 1:30–5:30 — Live demo

1. **Pipeline monitoring page.** Show the reference organization's pipeline
   run: 16 sheets, ~140,000 rows, the step-by-step Persian narration
   ("بارگذاری و پاک‌سازی مشتریان — شناسایی رکوردهای مبهم هویت"), and flip
   "نمایش جزئیات فنی" to show the raw log underneath. Point out: **20
   customers flagged as ambiguous identity** — a second source system merged
   in with no shared key to the real customer master, Jalali dates, credit
   limits that visibly cycle through six repeating values. The system
   flagged them instead of guessing a match.
2. **Decision engine flow.** Show the graph: input → four calculation nodes
   (RFM, real margin, wallet headroom, complaint severity) → categorize →
   decision/LLM node → output. Say explicitly: "everything up to the decision
   box is plain Python, tested against this real data, no AI involved — the
   AI's only job is turning a number that's already final into a sentence a
   sales manager can read."
3. **Results browser → `C_683666`.** Search it, show the FIX badge, open the
   trace. Read the Persian explanation and recommended action out loud.
   Expand the technical node log to show the actual computed numbers behind
   the sentence (37 complaints, 46% cost coverage, RFM breakdown).
4. **Ask the assistant.** Type: "چرا C_683666 در دسته FIX است؟" — show the
   assistant calling the same trace lookup, same answer, conversational.
5. **AI dashboard analysis.** Click "تحلیل داشبورد‌ها با هوش مصنوعی" on the
   results page, show the ~5-line summary generated from the real category
   counts across all customers.

## 5:30–7:30 — How it works

- One Postgres database, Row-Level Security enforced at the database level
  — not application code — with a policy that fails closed if anything
  upstream forgets to set the org context. Live-run isolation test proves
  organization A's session literally cannot read organization B's rows, via
  the ORM, by direct ID, or via raw SQL.
- Two-tier model strategy: this reference organization's pipeline and rule
  set were hand-authored and reviewed once; every other organization's
  pipelines and rules get authored automatically at runtime by DeepSeek,
  tested against real sample data, and require a human approval click before
  they ever run for real — "the AI drafts, a human approves, then it runs as
  normal code forever after."
- Every LLM call is logged with token counts and estimated cost, scoped to
  the organization that triggered it — the cost-per-customer number is a
  real, queryable figure, not a guess. Measured live, the complete 644-
  customer run: **$0.43 total, ~$0.0007 per customer**, average 6.3s
  latency. That's the number to say out loud if a judge asks "what does the
  AI actually cost here."

## 7:30–9:00 — Validation

- 31 automated backend tests pass, including a suite that proves the tenant
  isolation boundary against real crafted queries (not mocks).
- The golden pipeline was run against the actual DATASET.xlsx, not a
  synthetic fixture: 644 customers, ~140,000 total rows across 16 sheets,
  20 correctly flagged as identity-ambiguous, 319 superseded CRM interaction
  versions correctly dropped.
- Resilience, observed live, not simulated: across the full run, 7 of 652
  DeepSeek calls failed with transient network errors (real proxy hiccups,
  not staged) — every one of those customers still got a correct, evidence-
  backed category and a deterministic Persian explanation from the fallback
  template. Zero customers were left without a decision; 0 node executions
  failed. The category is never at the mercy of the LLM being reachable;
  only the prose quality is.
- One real bug caught and fixed during this build, worth mentioning
  precisely because it shows the validation loop working: an early version
  of the margin calculation treated "no cost data" as "zero cost," which
  would have shown some customers as ~98% margin. Fixed to require at least
  50% cost coverage before reporting a margin at all — otherwise the account
  routes to FIX with the reason stated, rather than a confident, wrong
  number.

## 9:00–10:00 — Value and limits, honestly

What's fully working: the pipeline → decision engine → results browser →
assistant loop, end to end, against real data, with real DeepSeek calls, RLS
proven by test. What's a working fallback rather than the originally-scoped
version: the native results browser (not Superset — built first, on
purpose, per our own plan, so a Superset integration issue could never take
down the demo). What's scoped out for time, not because it's hard: dynamic
rule-set authoring for a second organization (the pipeline side of that
exact pattern is built and tested; repeating it for rule sets is the same
work, not new design), and a drag-and-drop rule-set editor (today it's a
read-only visualization of the same graph the engine executes). Full status
in `docs/FINAL_REPORT.md`.
