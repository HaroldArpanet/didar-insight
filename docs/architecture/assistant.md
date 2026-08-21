# apps/assistant

## What this module does

A persistent chat panel, available from every page, that a sales manager can
ask real questions of in Persian — "why is this customer in FIX?", "how many
customers are in GROW this month?", "what's the status of the last import?"
— and get an answer grounded in the organization's actual data.

## Why it exists

Explainability isn't just a decision-trace screen; it's also being able to
ask a follow-up question in plain language instead of hunting through pages.
This is the "AI with purpose" pillar applied conversationally rather than
in a fixed report.

## How it works technically

- **Real tool-calling, not prompt-only Q&A.** `apps/assistant/tools.py`
  defines OpenAI-compatible tool schemas (`search_customers`,
  `get_decision_trace`, `get_pipeline_status`, `count_customers_by_category`)
  and `apps/assistant/service.py:run_chat_turn` runs the standard
  tool-calling loop against the runtime LLM client (`apps.intelligence`,
  with `tools=` support added there specifically for this): the model
  decides which tool(s) to call, the backend executes them against real
  Django querysets, results go back to the model as `tool` messages, and the
  loop repeats up to `MAX_TOOL_ITERATIONS` before returning a final reply.
- **Every tool wraps an existing query, never new business logic.**
  `search_customers` queries `apps.datapipeline.Customer`,
  `get_decision_trace` queries `apps.rules_engine.DecisionRecord`,
  `get_pipeline_status` queries `apps.datapipeline.PipelineRun` — the same
  models and the same RLS boundary every other page uses. The assistant
  cannot see or do anything a regular page couldn't already show that user.
- **Read-only by design.** The system prompt states explicitly that the
  assistant explains, searches, and suggests — it cannot modify a pipeline,
  rule, or row of data. Any change a user wants still goes through the
  human-approval flows in `apps.datapipeline` / `apps.rules_engine`; there is
  no "write" tool in `TOOL_IMPLEMENTATIONS` for the model to call even if it
  tried.
- **Session/message history** (`ChatSession`, `ChatMessage`) is stored per
  organization like everything else, RLS-protected, so a conversation can be
  resumed and is itself part of the audit trail of what the assistant was
  asked and told.

## Why this design and not alternatives

- **Tool-calling over retrieval-augmented free text:** a sales manager's
  questions here are structured lookups ("how many," "why," "status of"),
  not open-ended document search — tool calls against real querysets give
  exact, correct answers instead of an LLM summarizing retrieved text that
  might be stale or incomplete.

## Known limitations and v2

- **No streaming** — replies come back as one blocking HTTP call, not
  token-by-token. Fine for the demo, a real product would want streaming
  for perceived latency.
- **`aggregate_decisions`-style questions are limited to the four tools
  defined** — a genuinely open-ended analytical question ("which products
  drive the most complaints") isn't answerable unless a matching tool
  exists. Adding tools is cheap (the pattern is established) but only four
  exist today.
