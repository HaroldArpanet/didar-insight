# apps/intelligence

## What this module does

This is the one place in the codebase that talks to an LLM. Every other
module — pipeline authoring, rule authoring, decision explanations,
dashboard analysis, the chat assistant — calls through this shared client
instead of hitting an LLM API directly.

## Why it exists

Centralizing this makes three things possible that would otherwise be
scattered and inconsistent: swapping models without touching five other
apps, logging every call's token usage in one place for the demo's cost
narrative, and enforcing "never send the full dataset to an LLM" as a single
reviewable chokepoint instead of an honor system across the codebase.

## How it works technically — the Claude / DeepSeek split

- **Claude (Sonnet) is the one-time reference author.** The golden pipeline
  (`apps/datapipeline/golden/load.py`) and golden rule set
  (`apps/rules_engine/golden/calculations.py`, `categorize.py`) were
  authored directly in this build session — hand-written against the full
  DATASET.xlsx/METADATA.xlsx specification, not produced by a live API call
  captured and replayed. `ANTHROPIC_API_KEY` is wired into settings and the
  client for completeness, but is not required at runtime for normal
  platform operation; every `PipelineVersion`/`RuleSetVersion` produced this
  way is stamped `authored_by=claude_reference` and `model_used="claude-
  sonnet-4-5 (session-authored)"` so this is traceable in the data itself,
  not just in prose.
- **DeepSeek is the default runtime provider** for *dynamic* pipeline
  authoring — every organization other than the golden reference org gets
  its pipelines authored by DeepSeek at runtime
  (`apps/datapipeline/services/authoring.py`), not by a developer. This is
  the actual product behavior for a new customer.
- **Why DeepSeek and not Claude for that runtime path:** pipeline/rule
  authoring happens repeatedly per organization and per schema change — this
  is the token volume that scales with customer count, unlike the one-time
  reference authoring. DeepSeek's list pricing (~$0.27 / $1.10 per 1M
  prompt/completion tokens vs. Claude Sonnet's ~$3 / $15) is roughly an
  order of magnitude cheaper at that volume, and the task — generating
  pandas code against a well-specified target schema from a small sample —
  is structured enough that DeepSeek's capability is sufficient. This isn't
  "DeepSeek is worse so we didn't want to pay for Claude everywhere" — it's
  matching model cost to where the token volume actually is.
- **OpenRouter is a drop-in alternate runtime provider**, same
  OpenAI-compatible client code path
  (`runtime_chat_completion`/`_runtime_provider_config`), selected via
  `LLM_RUNTIME_PROVIDER=openrouter` with no code changes — only
  `OPENROUTER_API_KEY`/`OPENROUTER_BASE_URL`/`OPENROUTER_MODEL` need to be
  set.
- **SOCKS5 proxy.** Both DeepSeek and OpenRouter are reached through a local
  SOCKS5 proxy (`LLM_SOCKS_PROXY_URL`, `httpx` + `httpx-socks`). One real
  wrinkle found and fixed during this build: `python-socks` (which
  `httpx-socks` wraps) only recognizes the bare `socks5` URL scheme, not
  `socks5h` — but its SOCKS5 client implementation always sends the
  destination *hostname* to the proxy for remote resolution regardless
  (that's inherent to the SOCKS5 protocol, unlike SOCKS4), which is exactly
  the "resolve DNS through the proxy, not locally" behavior `socks5h`
  denotes in curl/requests. `_proxy_mounts()` accepts `LLM_SOCKS_PROXY_URL`
  written as `socks5h://` (matching the operator's proxy config and the
  master spec's own convention) and normalizes it to `socks5://` before
  handing it to the transport, rather than silently failing with an
  "invalid scheme" error.
- **Startup self-test.** `IntelligenceConfig.ready()` runs
  `startup_proxy_self_test()` for real server processes (gunicorn /
  `runserver`, not one-shot management commands), which attempts a real
  request through the configured proxy and logs loudly — `logger.error`,
  not a silent pass — if it's unreachable, since this is a local
  operator-run proxy that can be down without the rest of the stack
  noticing otherwise.
- **Token/cost discipline.** Pipeline/rule authoring calls get schema +
  a handful of sample rows, never a full file (`services/schema.py:
  extract_schema` explicitly caps at `sample_rows`). The decision node gets
  one customer's computed scores, never the organization's full dataset.
  The dashboard-analysis endpoint sends structured aggregate query results
  (category counts, customer counts), never a screenshot or raw table dump.
  Every call — success or failure — logs to `LLMCallLog` with provider,
  model, prompt/completion/total tokens, an estimated USD cost (approximate
  public list pricing, see `_PRICING_PER_1M`), and latency, scoped to the
  calling organization.

## Known limitations and v2

- **Cost estimates are approximate list pricing**, not reconciled against
  actual provider invoices — fine for the demo's "here's roughly what this
  costs per customer" narrative, not a billing-grade figure.
- **No per-organization budget cap or alerting** on LLM spend yet — `LLMCallLog`
  has everything needed to build one (it's queryable per org/purpose/day),
  just not wired to an enforcement mechanism.
- **The Anthropic wrapper is unused in normal operation** — it exists for
  completeness and for a future "re-run the reference authoring live"
  workflow, but the actual reference pipeline/rule set in this repo was not
  produced by capturing a live Claude API response.
