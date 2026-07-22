# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A live demo of a multi-agent loan-origination workflow, combining LangGraph (top-level state
machine), CrewAI (role-based agent crews inside individual workflow steps), a real MCP server
(mocked banking tools), and an A2A-shaped messaging layer. FastAPI + SSE backend, Next.js
frontend. A loan application (preset or free-text) flows through extraction → routing →
compliance → core-banking update → status tracking, with every step streamed live to the browser.

## Commands

### Backend (`backend/`, Python 3.13, venv at `backend/.venv`)

```bash
cd backend
.venv\Scripts\activate                       # Windows
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload                # dev server on :8000

pytest                                        # unit + graph-shape tests (no API key needed)
pytest -m slow                                # + e2e scenario tests (real OpenAI calls, costs money)
pytest tests/test_graph_shape.py -k test_name # single test

python -m scripts.run_pipeline_cli --scenario clean_approval  # run one scenario, no web layer
python -m scripts.run_pipeline_cli --all                      # run all 5 presets, print PASS/FAIL

ruff check .                                  # lint (line-length 100, py313 target)
```

Requires `backend/.env` (copy from `.env.example`) with `OPENAI_API_KEY` set. Uses SQLite by
default (`backend/mock_bank.db`), seeded automatically on FastAPI startup and before every
`run_pipeline_cli` invocation. Tests point at an isolated temp-dir SQLite file (`tests/conftest.py`
sets `DATABASE_URL` before any `app.*` module is imported — order matters since
`app/db/session.py` builds its engine at import time).

### Frontend (`frontend/`, Next.js 15 / React 19 / TypeScript)

```bash
cd frontend
npm install
npm run dev      # :3000, expects backend at NEXT_PUBLIC_API_BASE_URL (frontend/.env.local)
npm run build
npm run lint
```

`NEXT_PUBLIC_API_BASE_URL` is compile-time (Next.js inlines `NEXT_PUBLIC_*` at build), not
runtime — relevant when changing the deploy target.

### Deploying

See `infra/README.md`. Two Cloud Run services built via `infra/deploy.ps1` / `deploy.sh`, backend
deployed first so its URL can be baked into the frontend build.

## Architecture

### Request flow

`POST /api/demo/prepare` (in `app/api/demo.py`) kicks off `graph.ainvoke(...)` as a **fire-and-forget
asyncio task** and immediately returns a `run_id`. The graph run doesn't wait for anyone to be
listening — `EventBus` (`app/agents/events.py`) buffers every event per `run_id` in an
`asyncio.Queue`, so `GET /api/demo/run/{run_id}/stream` (SSE) can connect a few hundred ms late and
still replay from the start. Stream ends on a `done` or `error` sentinel event.

### The LangGraph pipeline (`app/agents/graph.py`)

One `StateGraph` over `LoanWorkflowState` (`app/agents/state.py`), a single Pydantic model that
accumulates through the whole run. Node topology (also asserted by `tests/test_graph_shape.py`,
which checks graph shape with zero LLM calls):

```
intake → extract_data ─┬─(low confidence)─→ missing_documents ─┐
                        └─(ok)─→ route_application → compliance_check ─┬─(fail)──────────→ reject ──────────────┐
                                                                        ├─(manual_review)─→ manual_review_queue ─┤
                                                                        └─(pass)──────────→ update_core_banking ─┤
                                                                                                                  ▼
                                                                                                          track_status → finalize
```

Every branch converges on `track_status` → `finalize` → `END`. `extract_data` is the only node
that calls an LLM directly (`ChatOpenAI` with structured output into `ExtractedLoanData`); every
other LLM-driven step delegates to a CrewAI crew. `route_after_extraction`'s confidence threshold
(0.65) and the routing/compliance decision rules are spelled out as prompt text inside
`graph.py`/`app/agents/crews/*.py`, not enforced in code — if you change the branching logic,
check both the graph's Python conditionals *and* the crew task prompts stay consistent.

### CrewAI crews (`app/agents/crews/`)

Each crew is built fresh per call (not cached) via `get_llm()` (`app/agents/llm.py`), a factory
around one `MODEL_NAME` config constant — this is the one place to change to swap model tiers.
- `routing_crew.py` — 1 agent, no tools, pure classification into one of 4 routing decisions.
- `compliance_crew.py` — 3 agents (KYC, income, compliance lead) in sequence, each with one MCP
  tool bound; the lead agent's task takes the other two tasks as `context`.
- `core_banking_crew.py` — 2 separate crews (`run_core_banking_crew`, `run_status_tracking_crew`),
  each a single agent writing through one MCP tool.

### MCP server (`app/mcp_server/`)

`server.py` is a real `FastMCP` server (stdio transport) exposing 7 mocked banking tools;
`tools.py` holds the actual implementations (SQLAlchemy async queries against the SQLite DB).
`client_wiring.py` spins up that server as a stdio subprocess via `langchain-mcp-adapters`
(`MultiServerMCPClient`, module-level singleton `_client`) and exposes the tools as LangChain
`Tool` objects — then adapts those into CrewAI `BaseTool` via a hand-rolled delegate
(`_LangChainToolDelegate`), because CrewAI's own MCP adapter targets a different session-management
shape. If a new MCP tool is added, it needs registering in both `server.py` (the `mcp.tool(...)`
call) and `tools.py` (the implementation) — the LangChain/CrewAI wiring picks it up automatically
from there.

### A2A messaging (`app/agents/a2a/message_envelope.py`)

**Not real A2A transport.** `build_message()` produces the same envelope shape a real
Agent2Agent JSON-RPC hop would (sender, receiver, task_id, message_type, payload, timestamp), but
sending is just an in-process function call — the installed `a2a-sdk` turned out to be
protobuf/gRPC-first with no easy Starlette/JSON-RPC wrapper, so this is a documented, pre-approved
fallback (see `docs/PLAN.md` Section B). Messages built this way get appended to
`LoanWorkflowState.a2a_messages` and streamed to the frontend as part of the event log — they're
real UI content, just not a real network hop. If wiring up genuine A2A transport later, this file
and its two call sites (`route_application`, `compliance_check` in `graph.py`) are the only places
that change.

### Cost/safety guardrails (`app/security/`)

Layered, independent (see `infra/README.md` Section 4 for the full list — Cloud Run instance caps
and GCP billing alerts live outside this repo):
- `rate_limit.py` — per-IP, `slowapi`, 5 runs/hour / 20/day, enforced on `POST /api/demo/prepare`.
- `spend_guard.py` — in-process daily USD spend cap (`SPEND_CAP_USD_PER_DAY`), tracked via a
  per-model `PRICE_PER_MILLION` table and persisted to `spend_guard_state.json` so a redeploy
  mid-day doesn't reset the counter. `is_over_cap()` is checked before any `/prepare` call starts a
  run; nothing currently calls `record_usage()` automatically from inside the LLM call path — token
  counts must be threaded through manually if that's wired up.

### Scenario presets (`app/scenarios/presets.py`)

5 hand-derived scenarios sourced from the public Kaggle "Loan Prediction Problem Dataset" (no raw
CSV redistributed — see file docstring). Each `ScenarioPreset` bundles the raw applicant text, the
expected extraction/final-status ground truth, *and* the DB seed data (`customer_seed`,
`kyc_seed`, `income_seed`) that `app/db/seed.py` uses to make MCP tool lookups deterministic for
that scenario — the preset text and its seed data must stay in sync (e.g. the SSN-last-4 mentioned
in `raw_input_text` must match `kyc_seed`/`income_seed`'s key) or the compliance step will look up
the wrong mock record.

### Frontend (`frontend/`)

`app/demo/page.tsx` picks a preset or accepts free-text, POSTs to `/api/demo/prepare`, then
navigates to `app/demo/[runId]/page.tsx`, which opens the SSE stream (`lib/api.ts`'s
`streamRun`) and renders `AgentFlowGraph` (live node graph, via `@xyflow/react`) and
`EventLogPanel` (raw MCP/A2A event log) from the same event stream. SSE frames are unnamed —
the event's own `type` field carries the kind (`node_start`, `node_end`, `done`, `error`, ...)
instead of relying on `EventSource`'s named-event `addEventListener` API.

## Key constraints when changing things

- `MODEL_NAME` (backend `.env`) must have a matching entry (or fall through to `DEFAULT_PRICE`) in
  `spend_guard.py`'s `PRICE_PER_MILLION` table, or spend tracking silently uses the wrong price.
- The graph's node/edge shape is pinned by `tests/test_graph_shape.py` — renaming or rewiring a
  node without updating that test will fail CI even though no LLM call is involved.
- CrewAI agents get their tool set from `client_wiring.get_banking_tools_for_crewai()`, which
  spawns/reuses a stdio MCP subprocess — new tests or scripts that exercise crews need the backend
  working directory set correctly (`client_wiring.py` hardcodes `cwd=BACKEND_DIR` for the
  subprocess) since MCP tool calls hit the same SQLite DB via `app/db/session.py`.
