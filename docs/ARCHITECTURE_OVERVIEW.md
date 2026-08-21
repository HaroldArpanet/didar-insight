# Didar Insight — Architecture Overview

One sentence: an Excel file becomes clean, versioned Postgres tables (apps.datapipeline),
clean tables become a plain-Persian, evidence-backed recommendation per customer
(apps.rules_engine), and every screen in the panel reads from that same,
inspectable trail (apps.analytics, apps.assistant) — all inside one
Postgres database whose Row-Level Security policies make cross-tenant leakage
a database-level impossibility, not an application promise (apps.tenancy).

## System diagram

```mermaid
flowchart TB
    subgraph Client["مرورگر — پنل React (RTL, فارسی)"]
        UI[پنل کاربری]
        Chat[دستیار هوشمند]
    end

    subgraph Django["بک‌اند Django + DRF"]
        MW[TenantScopeMiddleware<br/>SET LOCAL app.current_org_id]
        subgraph Pipeline["apps.datapipeline"]
            Sandbox[Sandbox اجرای کد]
            Golden[خط پردازش مرجع<br/>Claude-authored]
            Dynamic[نویسندگی پویا<br/>DeepSeek]
        end
        subgraph Rules["apps.rules_engine — موتور تصمیم"]
            Calc[گره‌های محاسباتی<br/>قطعی، بدون LLM]
            Decision[گره تصمیم<br/>فقط توضیح، LLM]
        end
        subgraph Intel["apps.intelligence"]
            Client[کلاینت مشترک LLM]
        end
        Analytics[apps.analytics<br/>نتایج و داشبورد]
        Assistant[apps.assistant<br/>ابزار روی همان کوئری‌ها]
    end

    subgraph DB["Postgres — یک پایگاه‌داده"]
        RLS[(RLS: organization_id
        FORCE ROW LEVEL SECURITY)]
    end

    Proxy[SOCKS5 Proxy<br/>172.17.0.1:10809]
    DeepSeek[(DeepSeek / OpenRouter)]

    UI --> MW --> Pipeline
    UI --> Rules
    Chat --> Assistant
    Pipeline --> Sandbox
    Sandbox --> Dynamic
    Golden --> DB
    Dynamic --> DB
    Rules --> DB
    Calc --> Decision
    Decision --> Client
    Analytics --> Client
    Assistant --> Client
    Client --> Proxy --> DeepSeek
    Pipeline --> RLS
    Rules --> RLS
    Analytics --> RLS
    Assistant --> RLS
```

## Guided walkthrough: one customer, Excel to screen

1. **Upload.** An org admin uploads `DATASET.xlsx` (or, for a new
   organization, their own export) in the panel. For the reference
   organization this is the golden, hand-authored pipeline
   (`apps/datapipeline/golden/load.py`) run directly; for any other
   organization it's the dynamic path — schema + a few sample rows go to
   DeepSeek (`apps/datapipeline/services/authoring.py`), the generated
   pandas code runs in a sandboxed subprocess
   (`apps/datapipeline/sandbox.py`), and the output is checked against a
   validation contract (`apps/datapipeline/validation.py`) before anything
   touches Postgres.
2. **Customer `CUST-003`, a real row in the loaded data.** The golden
   pipeline flags this customer as `is_flagged_identity=True` — it's one of
   the 20 `CRM_MASTER`-sourced rows with a Jalali relationship date and a
   credit limit from a repeating cycle of six values, with no key linking it
   to the 624 real `MDM` customers. It is loaded, not dropped or guessed
   into a merge, and every downstream screen carries that flag forward.
3. **Decision engine runs.** `apps/rules_engine/engine.py` walks the golden
   graph for this customer: RFM (recency/frequency/monetary against the
   whole organization's quintiles), real margin (realized cost where
   available, monthly estimate otherwise, cost-of-money-adjusted for
   average days-late on collections — for `CUST-003`, cost data covers only
   46% of revenue, so the margin is explicitly marked unreliable rather than
   guessed), wallet-share headroom, and complaint severity (8 open
   complaints, none critical). `categorize()` — deterministic Python, no
   LLM — routes this profile to **FIX**.
4. **The decision node explains it.** DeepSeek receives the already-fixed
   category and every computed number, never asked to produce or change
   either, and returns a plain-Persian explanation, a recommended action
   (get the finance team to complete cost data for the 5 uncosted invoices,
   and have support follow up on the 8 open complaints), and a step-by-step
   reasoning trace — all stored on `DecisionRecord`.
5. **On screen.** The results browser shows `CUST-003` with a FIX badge and
   a ⚠️ (flagged identity); clicking it opens the explanation, recommendation,
   and reasoning trace; the "نمایش جزئیات فنی" toggle on the pipeline page and
   the node-log expander on this page both go one level deeper into the raw
   trace, for exactly the "why does this number look like this" question a
   judge or a sales manager might ask.
6. **The assistant can be asked the same thing conversationally** —
   "چرا CUST-003 در دسته FIX است؟" — and answers by calling the same
   `get_decision_trace` tool against the same `DecisionRecord`, not a
   separate re-derivation.

## Where the tenant boundary sits

Every arrow into the "Postgres" box in the diagram above crosses through
`TenantScopeMiddleware` (for HTTP requests) or an explicit
`set_session_org_context()` call (for Celery tasks and management commands)
before it can touch a row — see `docs/architecture/tenancy.md` for the full
design and the isolation test that proves it.
