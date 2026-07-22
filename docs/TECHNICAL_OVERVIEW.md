# Technical Overview — Identifi Document Agent Demo

A working reference for everything actually built in this repo, as of the current state of the
code (not the original plan — see `PLAN.md` for the design rationale behind decisions, this
document describes what exists today). Written for someone who needs to understand or extend the
system without re-reading every file.

---

## 1. What this project is

A live, browser-streamed demo of a multi-agent **loan-origination workflow**. A loan application
(either a canned preset or free-typed text) flows through extraction → routing → compliance →
core-banking write → status tracking, with every step, every tool call, and every inter-agent
message streamed to the frontend in real time over Server-Sent Events (SSE).

It exists to demonstrate four things working together in one real system, not as separate
tech-demo snippets:

1. **LangGraph** — the top-level orchestration state machine.
2. **CrewAI** — role-based agent crews that do the actual reasoning inside individual LangGraph
   nodes.
3. **MCP (Model Context Protocol)** — a real tool server the agents call, not mocked-out function
   calls dressed up as tools.
4. **A2A-shaped messaging** — structured inter-agent message envelopes, logged and shown in the
   trace UI (see §8 for the important caveat on this one).

Plus, layered on top later: a real JWT/bcrypt login system gating the whole app, and a full visual
redesign of the frontend.

---

## 2. Technology stack

### Backend — `backend/`, Python 3.13

| Concern | Library | Notes |
|---|---|---|
| Web framework | FastAPI + Uvicorn | ASGI, async throughout |
| Orchestration | LangGraph | `StateGraph` over a single Pydantic state model |
| Agent crews | CrewAI (`crewai`, `crewai[tools]`) | Role/goal/backstory agents, sequential processes |
| LLM calls | `langchain-openai` (direct) + CrewAI's own `LLM` wrapper (LiteLLM under the hood) | Two different call paths — see §4 |
| Tool protocol | `mcp` (official Python SDK, `FastMCP`) + `langchain-mcp-adapters` | Real MCP server, real stdio transport |
| A2A shape | Hand-rolled envelope (`app/agents/a2a/message_envelope.py`) | Not the real `a2a-sdk` — see §8 |
| Database | SQLAlchemy (async) + `aiosqlite` | SQLite file, `backend/mock_bank.db` |
| Auth | `PyJWT` + `bcrypt` | Bearer-token sessions, see §9 |
| Rate limiting | `slowapi` | Per-IP, per-route decorators |
| Streaming | `sse-starlette` (+ hand-rolled `EventSourceResponse` generator) | |
| Config | `pydantic-settings` | Reads `backend/.env` |
| Dataset tooling | `pandas`, `kagglehub`, `Faker` | One-time scripts + bulk seed generation, not runtime deps of the request path |

### Frontend — `frontend/`, Next.js 15 / React 19 / TypeScript

| Concern | Library | Notes |
|---|---|---|
| Framework | Next.js 15.1 (App Router) | Server + client components mixed |
| UI runtime | React 19 | |
| Styling | Tailwind CSS 3.4 | Custom CSS variables for the design system (`styles/globals.css`) |
| Graph visualization | `@xyflow/react` 12.3 | Renders the live LangGraph node graph |
| Validation | `zod` | |
| Everything else | Hand-rolled | No state-management library, no animation library — plain CSS keyframes/transitions, `useState`/`useMemo` for state |

No ORM/data-fetching library on the frontend (no React Query, SWR, etc.) — all networking is
direct `fetch`/`EventSource` calls in `lib/api.ts`.

---

## 3. System architecture

```
Browser (Next.js, :3000)
   │
   │  fetch (Authorization: Bearer <jwt>)          EventSource (?token=<jwt>)
   ▼
FastAPI backend (:8000)
   │
   ├─ app/api/auth.py      → signup / login / me
   ├─ app/api/demo.py      → prepare / stream / scenarios / approve   (all gated by auth)
   ├─ app/security/        → auth.py (JWT), rate_limit.py, spend_guard.py
   ├─ app/agents/graph.py  → LangGraph StateGraph (the actual workflow)
   │     │
   │     ├─ extract_data node → langchain_openai.ChatOpenAI (structured output)
   │     └─ every other LLM step → CrewAI crews (app/agents/crews/*.py)
   │                                   │
   │                                   ▼
   │                          app/mcp_server/client_wiring.py
   │                                   │  stdio subprocess
   │                                   ▼
   │                          app/mcp_server/server.py  (FastMCP, 7 tools)
   │                                   │
   │                                   ▼
   └─ app/db/  (SQLAlchemy async) → mock_bank.db (SQLite)
```

### Request flow, end to end

1. Frontend `POST /api/demo/prepare` with `{scenario_id}` or `{uploaded_text}`, and an
   `Authorization: Bearer <jwt>` header.
2. `app/api/demo.py` checks the daily spend cap (`spend_guard.is_over_cap()`), generates a
   `run_id` (`uuid4().hex`), and immediately `asyncio.create_task`s the LangGraph run —
   **it does not wait for anyone to be listening.**
3. The graph runs, and every node emits events (`node_start`, `node_end`, eventually `done`/`error`)
   into `app/agents/events.py`'s `EventBus` — an in-memory `dict[run_id, asyncio.Queue]`.
4. Frontend opens `GET /api/demo/run/{run_id}/stream` (native `EventSource`). The backend drains
   that run's queue and yields SSE frames (`data: {json}\n\n`) in arrival order. Because events are
   buffered in the queue rather than pushed live to a socket, a client connecting a few hundred ms
   late still sees everything from the start.
5. Frontend folds every `node_end`/`done` event's payload into one cumulative `RunState` object via
   `Object.assign` (`lib/runState.ts`) — this is the *entire* client-side state management strategy;
   there is no separate global store.
6. If the run lands on `pending_manual_review`, the frontend can call
   `POST /api/demo/run/{run_id}/approve`, which looks up that run's final state (kept in a small
   in-memory dict, `_completed_states` in `demo.py` — process-local, lost on restart) and manually
   completes the `update_core_banking` step.

### Where state actually lives (and doesn't)

| State | Where | Survives restart? |
|---|---|---|
| Mock banking data (customers, accounts, KYC/payroll records) | SQLite `mock_bank.db` | **No** — dropped & recreated every backend startup |
| User login accounts | SQLite `mock_bank.db`, `users` table | **Yes** — explicitly excluded from the reset |
| In-flight/completed run state (for streaming + manual approve) | In-process Python dicts (`EventBus`, `_completed_states`) | **No** — gone on restart, by design (matches the demo's ephemeral nature) |
| Frontend run state | React state, folded from SSE events in the browser tab | **No** — refreshing the page loses the in-progress view (the DB row survives; the live trace doesn't) |
| Auth session | JWT in `localStorage` | **Yes**, until it expires (`JWT_EXPIRE_HOURS`, default 168h/7 days) |

---

## 4. How the API keys actually get used

There are two secrets involved, loaded very differently, and one of them works in a way that
isn't obvious from reading the config file alone.

### `OPENAI_API_KEY`

- Declared in `backend/.env`, read into `app/config.py`'s `Settings.openai_api_key` via
  `pydantic-settings`.
- **Important detail:** `pydantic-settings` reading `.env` does *not* put the value into
  `os.environ` — it only populates the `Settings` object's own attribute. Verified directly: right
  after importing `app.config`, `"OPENAI_API_KEY" in os.environ` is `False`.
- So how do the actual OpenAI calls authenticate? **`crewai`'s own import triggers `load_dotenv()`
  as a side effect.** The moment anything imports `crewai` (which happens indirectly the instant
  `app.agents.graph` is imported, since it imports the crew modules), `python-dotenv` reads
  `backend/.env` again — independently of pydantic-settings — and this time it *does* populate
  `os.environ`. Verified: `"OPENAI_API_KEY" in os.environ` flips from `False` to `True` purely from
  `import crewai`.
- Once it's in `os.environ`, two different call paths pick it up automatically (neither is passed
  an explicit key in code):
  - `langchain_openai.ChatOpenAI(model=settings.model_name)` in `extract_data`
    (`app/agents/graph.py`) — LangChain's OpenAI client reads `OPENAI_API_KEY` from the environment
    by default.
  - CrewAI's own `LLM(model=f"openai/{settings.model_name}")` (`app/agents/llm.py`) — this is a
    LiteLLM-backed wrapper, which also reads `OPENAI_API_KEY` from the environment.
- **Practical implication:** this is an implicit dependency on `crewai`'s import-time behavior, not
  an explicit `load_dotenv()` call anywhere in this codebase's own source. If that behavior ever
  changed upstream, or if `extract_data` somehow ran before any `crewai` import occurred in the
  process, the key would silently not be in the environment and the OpenAI call would fail
  authentication. Worth knowing before touching import order in `app/agents/`.
- `settings.model_name` (default `gpt-4o-mini`) is the single config constant controlling which
  model every LLM call in the system uses — both the direct `extract_data` call and every CrewAI
  agent's `get_llm()`.

### `JWT_SECRET`

- Also in `backend/.env`, read via the same `Settings` object (`app/config.py`).
- Used directly (no environment side-effects involved) by `app/security/auth.py`'s
  `create_access_token`/`get_current_user` to sign and verify login session tokens
  (`jwt.encode`/`jwt.decode`, HS256).
- If unset, `Settings` falls back to `secrets.token_urlsafe(32)` generated fresh **every process
  start** — a deliberate choice so the app never crashes on a missing secret, but it means every
  backend restart invalidates every logged-in session. A `UserWarning` fires at import time when
  this fallback is active. Set a real `JWT_SECRET` in `.env` to avoid it.

### Cost tracking (`app/security/spend_guard.py`)

- A `PRICE_PER_MILLION` table maps `MODEL_NAME` → $/million tokens.
- `is_over_cap()` is checked once per `/api/demo/prepare` call, before the graph even starts, against
  a `SPEND_CAP_USD_PER_DAY` ceiling, persisted to `spend_guard_state.json` so a mid-day redeploy
  doesn't silently reset the counter.
- **Known gap:** nothing currently calls `record_usage()` automatically from inside the actual LLM
  call path — token counts would need to be threaded through manually from each LLM response if
  real per-run cost accounting is wanted. Right now the cap only gates *whether a new run is allowed
  to start*, based on whatever was recorded so far (which, as of today, is nothing being recorded
  automatically).

---

## 5. The LangGraph pipeline

One `StateGraph` (`app/agents/graph.py`) over `LoanWorkflowState` (`app/agents/state.py`), a single
Pydantic model that accumulates through the whole run — every node returns a partial `dict` of
updates, and LangGraph merges those into the running state.

```
intake → extract_data ─┬─(confidence < 0.65)─→ missing_documents ─┐
                        └─(confidence ≥ 0.65)─→ route_application → compliance_check ─┬─(fail)────────→ reject ──────────┐
                                                                                        ├─(manual_review)→ manual_review_queue ┤
                                                                                        └─(pass)─────────→ update_core_banking ┤
                                                                                                                              ▼
                                                                                                                     track_status → finalize → END
```

This exact shape is enforced by `backend/tests/test_graph_shape.py` — it asserts node/edge
structure with zero LLM calls, so accidental topology drift fails CI immediately.

| Node | What runs | Framework |
|---|---|---|
| `intake` | Writes the first document-status-history event | Plain Python + 1 direct MCP call |
| `extract_data` | Pulls 13 structured fields out of raw text; computes extraction confidence (fraction of 5 required fields present) | Direct LLM call, structured output into `ExtractedLoanData` |
| `route_application` | Picks 1 of 4 routing decisions (consumer lending / mortgage underwriting / fraud review / high-risk review); looks up existing-customer profile | CrewAI, 1 agent |
| `compliance_check` | KYC verification, income consistency, fraud scoring, synthesized into pass/fail/manual_review + a plain-English rationale | CrewAI, 3 agents + 2 direct MCP calls |
| `update_core_banking` | Writes the approved loan account | CrewAI, 1 agent |
| `missing_documents` | Sets `final_status`, computes exactly which required fields were missing | Plain Python |
| `reject` / `manual_review_queue` | Sets `final_status` | Plain Python |
| `track_status` | Records the final status-history event; every branch funnels through here | CrewAI, 1 agent |
| `finalize` | Emits the `done` SSE event with the run summary | Plain Python |

**The 0.65 extraction-confidence threshold and the compliance decision rules are the two places
where behavior is enforced by prompt text, not code** — see §6 for exactly how fragile that makes
the compliance step specifically.

---

## 6. The agents (CrewAI)

Six distinct CrewAI agents across three crew modules, plus one non-agent direct LLM call
(`extract_data`, which is *not* a CrewAI agent — it's a raw `ChatOpenAI` structured-output call).
Every agent is built fresh per invocation (not cached/reused) via the shared `get_llm()` factory.

### `routing_crew.py` — 1 agent, no tools

**Loan Routing Specialist.** Pure classification, no MCP tools bound. Given the extracted
application data + an existing-customer lookup result, picks exactly one of:
`consumer_lending` / `mortgage_underwriting` / `fraud_review` / `high_risk_review`, per rules
spelled out in the task prompt (loan size, property involvement, credit signals, dependents).
**This routing decision is informational only** — it labels the loan type for the eventual
core-banking record, but every application goes through the same `compliance_check` regardless of
which team it's routed to.

### `compliance_crew.py` — 3 agents, sequential process

1. **KYC/AML Analyst** — bound to the `verify_identity` tool. Confirms identity match + confidence
   against the mock KYC provider.
2. **Income Verification Analyst** — bound to `check_income_consistency`. Cross-checks stated
   income against a mock payroll record.
3. **Compliance Lead** — bound to `fraud_score`. Synthesizes the other two agents' findings (passed
   in as CrewAI `context`) plus its own fraud-score call into one verdict: `pass` / `fail` /
   `manual_review`, a list of flags, and a rationale string.

The lead agent's decision rule, as written in the prompt (`compliance_crew.py`'s `lead_task`),
evaluated **in this exact order**:

1. **`fail`** — only if KYC came back as an *explicit, confirmed* non-match (a record exists and
   doesn't match), or income consistency explicitly failed with a large delta. A KYC result of
   `match: null` (no record on file at all — an unknown applicant) is **not** treated as a
   confirmed mismatch here.
2. **`manual_review`** — fraud score ≥ 0.3, or any flags, or an inconclusive finding (including that
   `match: null` case from #1).
3. **`pass`** — neither of the above.

**This is genuinely non-determinstic in practice** — confirmed by direct testing: running the same
borderline input (a high loan-to-income ratio with otherwise clean KYC/income) 5 times produced
`manual_review` 4 times and an incorrect `fail` once, with the LLM hallucinating a justification
that didn't match what the tools actually returned. This is a known, accepted characteristic of the
system, not a bug someone forgot to fix — the rules live in prompt text specifically so the demo
can show an LLM reasoning through a policy, and that comes with occasional misfires.

### `core_banking_crew.py` — 2 separate crews, 1 agent each

- **Core-Banking-Update Agent** (`run_core_banking_crew`) — bound to
  `core_banking_create_or_update_loan_account`. Writes the loan account row.
- **Status-Tracking Agent** (`run_status_tracking_crew`) — bound to `update_document_status`.
  Records the final status-history entry; this is the one every terminal branch calls via the
  `track_status` node.

---

## 7. MCP tool calling — how it's actually wired

This is a **real MCP server**, not a mocked function-call layer dressed up to look like one.

### The server (`app/mcp_server/server.py`)

Built with the official `mcp` SDK's `FastMCP`. Exposes exactly **7 tools**, each a thin
`mcp.tool(name=..., description=...)` registration wrapping a real async implementation in
`app/mcp_server/tools.py` (genuine SQLAlchemy queries against the SQLite DB — nothing here is
faked at the data layer, only the *data itself* is synthetic/seeded):

| Tool | Purpose |
|---|---|
| `lookup_customer_profile` | Find an existing customer + account summary by name (fuzzy `ilike` match) |
| `verify_identity` | Mock KYC/AML check by SSN-last-4. Returns `match: true/false/null` — `null` means no record on file at all (unverifiable), distinct from a confirmed non-match |
| `check_income_consistency` | Compares a stated income against a seeded payroll record, keyed by SSN-last-4. **Ignores the actual stated-income value passed in** — the consistency verdict is entirely pre-scripted per SSN in the seed data, not computed live |
| `fraud_score` | The one tool that *is* computed live — a heuristic score from identity-match, income-consistency, and the actual loan-amount-to-annual-income ratio (>8x triggers a real-time flag) |
| `core_banking_create_or_update_loan_account` | Writes (creates/updates) a real row in the `loan_accounts` table |
| `update_document_status` | Appends a real row to `document_status_events` |
| `get_document_status` | Reads that history back |

Run standalone: `python -m app.mcp_server.server` (stdio transport).

### The wiring (`app/mcp_server/client_wiring.py`)

This is the fiddly part, because the two consumers (LangChain and CrewAI) want different tool
shapes:

1. `MultiServerMCPClient` (from `langchain-mcp-adapters`) spawns the MCP server as an actual **child
   process** (`sys.executable -m app.mcp_server.server`, `cwd` pinned to the backend directory) and
   talks to it over real stdin/stdout using the MCP protocol. This is a genuine process boundary —
   just a local one, not over a network. `get_banking_tools()` returns these as LangChain `Tool`
   objects, for free, via the adapter library.
2. CrewAI agents need `crewai.tools.BaseTool`, not LangChain tools. CrewAI ships its own MCP
   adapter, but it assumes a different session-management model than `langchain-mcp-adapters`
   uses — rather than reconciling the two, `client_wiring.py` hand-rolls a thin delegate class,
   `_LangChainToolDelegate`, that:
   - Rebuilds a Pydantic `args_schema` from the tool's raw JSON schema
     (`_pydantic_model_from_json_schema`) — specifically handling the
     `anyOf: [{type: X}, {type: null}]` shape `FastMCP` emits for optional/`X | None`-typed
     parameters, because a bare `.get("type")` misses that shape entirely and falls back to a
     schema-less `Any`, which OpenAI's function-calling schema validator rejects outright (every
     property needs a concrete `type`).
   - Proxies `_run`/`_arun` straight through to the original LangChain tool's `.ainvoke()`.
3. `get_banking_tools_for_crewai()` is the actual entry point CrewAI agents use — it calls
   `get_banking_tools()` then wraps each result through the delegate.

### Who calls what

Two tool calls happen as direct Python calls (not LLM-driven): `update_document_status` in
`intake`, and both `verify_identity`/`check_income_consistency` are called directly at the top of
`compliance_check` *in addition to* the KYC/income agents calling the same tools themselves as part
of their own reasoning — meaning those two specific checks genuinely run twice per compliance
check: once for a deterministic log entry, once for the agent's own tool-calling loop.

Every tool invocation (whichever path triggered it) gets logged into `state.mcp_tool_calls` and
streamed to the frontend's `McpToolCallsPanel` as part of each node's `node_end` payload — so
watching a run shows genuine tool calls against the real (seeded) SQLite DB, not a scripted
animation.

---

## 8. A2A-shaped messaging — the one deliberate simplification

`app/agents/a2a/message_envelope.py`'s `build_message()` produces the same envelope shape a real
Agent2Agent JSON-RPC hop would carry: `{sender, receiver, task_id, message_type, payload,
timestamp}`. **Sending is just an in-process function call, not real network transport.** The
installed `a2a-sdk` turned out to be protobuf/gRPC-first with no easy Starlette/JSON-RPC wrapper
for this project's shape, so this is a documented, pre-approved fallback rather than an oversight
(see `docs/PLAN.md` Section B). Messages built this way get appended to
`LoanWorkflowState.a2a_messages` and streamed to the frontend as real UI content in
`A2AMessagesPanel` — they're genuinely displayed and genuinely structured like an A2A hop, just not
a real network call. The two call sites are `route_application` and `compliance_check` in
`graph.py`; if real A2A transport is ever wired in, those two spots (plus this file) are the only
things that change.

---

## 9. Authentication system

Added after the core demo was working, gates the **entire frontend**, not just the API surface.

- **Backend**: `app/db/models.py`'s `User` table (email + bcrypt-hashed password) is the *only*
  table excluded from the drop-and-recreate-on-every-startup cycle in `app/db/seed.py` — every
  other table resets fresh each boot, but login accounts persist across restarts.
  `app/security/auth.py` issues HS256 JWTs (`PyJWT`) via `create_access_token`, verified by the
  `get_current_user` FastAPI dependency applied at the **router level** to the entire
  `/api/demo/*` router (`APIRouter(dependencies=[Depends(get_current_user)])`) — every route in
  that router requires a valid token, not just some.
- **The SSE problem**: native browser `EventSource` cannot set custom headers, so it can't carry
  `Authorization: Bearer <token>`. `get_current_user` accepts the token from *either* the header
  *or* a `?token=` query string, and the stream endpoint specifically is called with the token in
  the URL. Every other endpoint uses the header.
- **Frontend**: the JWT lives in `localStorage` (not a cookie) — a deliberate choice, since the
  frontend and backend are two separately-deployed services on different domains in production
  (`infra/README.md`), where cross-origin cookies would need `SameSite`/domain plumbing for no real
  security benefit on what is, underneath, a demo gate over mock data rather than a system
  protecting real financial records. `components/AuthGuard.tsx` wraps the entire app in
  `app/layout.tsx`, checks for a token on every navigation, verifies it against `GET /api/auth/me`,
  and redirects to `/login` if it's missing or invalid.
- **Rate limiting**: `/api/auth/login` and `/api/auth/signup` are limited to 10 requests/minute per
  IP (`AUTH_RATE_LIMIT_PER_MINUTE`) — tighter and shorter-window than the general demo rate limit,
  since these are the actual credential-guessing surface. Verified directly: 11th rapid attempt in
  a minute returns `429`.
- Password hashing: `bcrypt` directly (no `passlib`), cost factor default (12 rounds).
- Login/signup responses are intentionally the same generic `401` message regardless of whether the
  email doesn't exist or the password is wrong, to avoid the login endpoint being usable to
  enumerate registered emails.

---

## 10. Database

SQLite via SQLAlchemy async + `aiosqlite`, one file (`backend/mock_bank.db` locally; an isolated
temp-dir file for tests, set in `tests/conftest.py` before any `app.*` module is imported since
`app/db/session.py` builds its engine at import time).

### Tables (`app/db/models.py`)

| Table | Purpose | Reset on every startup? |
|---|---|---|
| `users` | Login accounts (email, bcrypt hash) | **No** |
| `customers` | Mock bank customers (name, DOB, SSN-last-4, employer, existing-customer flag) | Yes |
| `accounts` | Checking accounts tied to a customer | Yes |
| `loan_accounts` | Written by `core_banking_create_or_update_loan_account` when a loan is approved | Yes |
| `document_status_events` | Append-only status history per `application_id` | Yes |
| `mock_kyc_records` | Deterministic seed for `verify_identity`, keyed by SSN-last-4 | Yes |
| `mock_payroll_records` | Deterministic seed for `check_income_consistency`, keyed by SSN-last-4 | Yes |

### Seeding strategy (`app/db/seed.py`), every backend startup

1. Drop/recreate every table *except* `users`.
2. Insert the **5 official scenario presets** (`app/scenarios/presets.py`) — each bundles a raw
   applicant narrative, expected extraction output, expected final status, *and* the exact
   `customer_seed`/`kyc_seed`/`income_seed` needed to make that scenario's outcome deterministic.
3. Insert **8 hand-tuned "extra" identities** — each deliberately engineered to exercise a specific
   compliance path (clean approval, KYC mismatch, income inconsistency, low-confidence/inconclusive
   KYC, etc.) for free-text testing beyond the 5 presets.
4. Insert **2,000 Faker-generated bulk customers** for scale/realism — deterministic
   (`Faker.seed(20260721)`, so the same 2,000 people every restart), with a realistic distribution:
   93% clean KYC matches / 7% mismatches, 82% income-consistent / 18% inconsistent, 75% existing
   customers. SSNs are drawn from the unused portion of the 4-digit space so they never collide
   with the presets/extras.

`SEED_BULK_CUSTOMER_COUNT` (default 2000, overridden to `0` in `tests/conftest.py`) controls how
many bulk records get generated — this exists because the test suite's `seeded_db` fixture reseeds
the *entire* DB before every single test, and regenerating 2,000 rows dozens of times per test run
was measured to add over two minutes to what should be a ~7-second suite.

### The real Kaggle dataset

`backend/scripts/fetch_dataset.py` / `build_scenarios_from_dataset.py` can pull the actual
"Loan Prediction Problem Dataset" (Kaggle, `altruistdelhite04/loan-prediction-problem-dataset`,
614 rows) and sample real rows matching each scenario archetype. **This only produces raw material**
— real names/incomes/loan amounts synthesized with Faker identities on top of real dataset rows —
it does **not** produce the `kyc_seed`/`income_seed`/`expected_final_status` fields, since those
are demo-specific mock-provider responses that don't exist in the source dataset at all. The
generator deliberately writes to `presets_generated.py`, never overwriting the hand-tuned
`presets.py` directly.

---

## 11. RAG pipeline / embeddings — **does not exist in this project**

To be direct about this rather than let it stay ambiguous: **there is no retrieval-augmented
generation pipeline, no vector database, and no embedding generation anywhere in this codebase.**
No `chromadb`/`pinecone`/`pgvector`/`faiss`/embeddings API calls appear anywhere in
`requirements.txt` or the source. Every piece of "knowledge" the agents act on is one of:

- The LLM's own training-time knowledge (used for extraction/reasoning/classification).
- Deterministic lookups against the seeded SQLite tables above, via the MCP tools.

If a RAG component is something you actually want added (e.g., retrieving policy documents for the
compliance agent to cite, or semantic search over loan applications), that would be new scope, not
something already built — happy to plan it out if that's the direction you want to go, but wanted
to flag clearly that it isn't part of the current architecture rather than describe something that
isn't there.

---

## 12. Frontend architecture

### Pages (`app/`)

| Route | Purpose |
|---|---|
| `/login` | Single page, toggles between log in / sign up |
| `/` | Landing/explainer page (stack cards, architecture diagram, scenario walkthrough) |
| `/demo` | Scenario picker (5 presets) + free-text upload form |
| `/demo/[runId]` | The live trace page — result hero, agent flow graph, pipeline steps, technical trace |

All gated by `components/AuthGuard.tsx`, wrapped around `{children}` in the root `app/layout.tsx`.

### Key components

- **`ResultHero.tsx`** — the top summary card: applicant info, final-status badge, a status-colored
  left border, and a "Why" callout box explaining the outcome (missing fields for
  `missing_documents`, the compliance rationale for everything else, including `approved`).
- **`AgentFlowGraph.tsx`** — `@xyflow/react` rendering of the 9 LangGraph nodes. Active node pulses,
  edges along the already-completed path turn green, all state transitions are CSS-animated.
- **`DecisionSteps.tsx`** — the plain-English pipeline log, folded from raw SSE events
  (`describeStep()` in `lib/describeStep.ts` turns each node's payload into one sentence). New
  steps fade in; the active step shows a spinning ring.
- **`TechnicalTrace.tsx`** (collapsed by default) — wraps `EventLogPanel`, `McpToolCallsPanel`,
  `A2AMessagesPanel`: the raw event log, every MCP tool call/result, every A2A message envelope.

### State management

There is no client-side state library. `lib/runState.ts`'s `foldRunState()` is the entire strategy:
`Object.assign` every `node_end`/`done` event's payload onto one running object, in arrival order.
Later keys naturally supersede earlier ones because nodes always read prior state and append.

### Design system (`styles/globals.css`)

Dark-theme-only (no light mode), CSS custom properties for color tokens (`--bg`, `--panel`,
`--accent`, status colors), a handful of hand-written `@keyframes` (`fadeInUp`, `softPulse`,
`shimmer`) — no animation library. Status is never color-alone anywhere in the UI — every badge
pairs an icon with a text label.

---

## 13. Security & cost guardrails, all independent of each other

| Guard | File | Scope |
|---|---|---|
| Per-IP demo rate limit | `security/rate_limit.py` | `/api/demo/prepare` — configurable hour/day limits |
| Per-IP auth rate limit | same `limiter`, decorators in `api/auth.py` | `/api/auth/signup`, `/api/auth/login` — 10/minute |
| Daily spend cap | `security/spend_guard.py` | Checked before any `/prepare` call is allowed to start |
| Login gate | `security/auth.py` + `AuthGuard.tsx` | The entire app, frontend and backend API |
| Cloud Run instance caps + GCP billing alerts | Outside this repo | See `infra/README.md` §4 |

---

## 14. Testing

| File | What it covers | Needs an API key? |
|---|---|---|
| `tests/test_graph_shape.py` | LangGraph node/edge topology matches the intended design | No |
| `tests/test_mcp_tools.py` | MCP tool implementations directly against the seeded DB (KYC, income, core-banking write, document status) | No |
| `tests/test_scenarios_e2e.py` (marked `slow`) | All 5 presets run end-to-end through the real graph, real OpenAI calls, asserts `final_status` matches expectation | **Yes, costs money** |

`scripts/run_pipeline_cli.py --scenario <id>` / `--all` runs the pipeline directly without any web
layer — the fastest way to isolate an agent/graph/MCP issue.

---

## 15. Known limitations, worth knowing before extending this

- **Compliance verdicts are occasionally non-deterministic** on borderline inputs — the rule lives
  in prompt text, not code, by design (§6). Don't be surprised if the same input gets a different
  verdict on a rerun.
- **A2A is a structural fallback, not a real network protocol** (§8).
- **`spend_guard`'s cost tracking has a gap** — nothing calls `record_usage()` from inside the
  actual LLM call path yet (§4).
- **Run state is fully in-memory and ephemeral** — a backend restart loses every in-flight/completed
  run's trace (though anything written to the DB, like an actual loan account, persists).
- **No production cross-origin auth story beyond Bearer tokens** — this works cleanly for the
  two-separate-Cloud-Run-services deployment precisely because it avoids cookies, but there is no
  refresh-token rotation, no logout-everywhere, no password reset flow.
- **Login accounts don't survive a redeploy** — see §16 below. This is a real, current limitation
  of the live deployment, not a hypothetical.

---

## 16. Deployment (live)

Deployed to two Cloud Run services in `us-central1`, project `our-keyword-503122-r3`:

- **Frontend**: https://identifi-demo-frontend-tondoju53q-uc.a.run.app
- **Backend**: https://identifi-demo-backend-tondoju53q-uc.a.run.app

Built via `infra/setup_gcp.ps1` (one-time project/secret/IAM setup) then `infra/deploy.ps1`
(Cloud Build → Artifact Registry → `gcloud run deploy`, backend first so its URL can be baked
into the frontend's Next.js build — see `infra/README.md` for the full walkthrough). Both
services run with `--max-instances=2 --min-instances=0`.

### Real bugs hit getting here, and what they actually were

Worth documenting precisely, since none of these were obvious from the code alone — all four
were only found by actually deploying and reading Cloud Run logs, not by inspection:

1. **`.gcloudignore` was missing entirely.** `gcloud builds submit` uploads its source directory
   as a tarball to GCS *before* Docker ever sees it — `.dockerignore` only governs the later
   `docker build` COPY step, not this upload. Without a `.gcloudignore`, the first backend build
   attempted to upload **985 MiB / 35,430 files** — the entire `backend/.venv`. Added
   `.gcloudignore` to both `backend/` and `frontend/` mirroring their `.dockerignore` files;
   the same build dropped to 191.6 KiB / 46 files.
2. **`/healthz` is a path Google's own front-end (GFE) reserves and intercepts** before the
   request ever reaches the Cloud Run container — confirmed directly: `/`, `/foo`, and every
   other undefined path correctly returned this app's own FastAPI 404, but `/healthz`
   specifically returned Google's generic HTML 404 page instead. Renamed the health endpoint to
   `/api/health` (`app/api/health.py`).
3. **Cloud Run throttles CPU outside of active request handling by default.** This app's whole
   design is fire-and-forget: `POST /api/demo/prepare` returns immediately and the actual
   LangGraph run continues in a background `asyncio.Task` (`app/api/demo.py`). Without
   `--no-cpu-throttling` (CPU always allocated), that background work can get starved right when
   it needs to make the OpenAI call. Added to both `deploy.ps1` and `deploy.sh`.
4. **The actual root cause of every "Connection error" on first deploy**: PowerShell's `|` pipe
   operator appends a trailing newline when piping a string into a native command's stdin, so
   `$OpenAiApiKey | gcloud secrets create $SecretName --data-file=-` in the original
   `setup_gcp.ps1` stored the key as `sk-proj-...\r\r\n` instead of the clean value. A literal
   CR/LF *inside* an HTTP header value is illegal, so every OpenAI request failed at the
   transport layer with `httpcore.LocalProtocolError: Illegal header value`, surfaced up the
   stack as a generic `openai.APIConnectionError: Connection error.` — with no server-side
   traceback, because the `except Exception` in `_run_graph` only emitted to the SSE event bus,
   it didn't log (also fixed — see below). Corrected the stored secret directly (fetched via
   `gcloud secrets versions access`, trimmed, rewrote via `gcloud secrets versions add`, never
   printed) and rewrote `setup_gcp.ps1`'s secret-creation path to use
   `[System.IO.File]::WriteAllText` to a temp file instead of a stdin pipe, so this class of bug
   can't recur on future key rotations.

Also fixed as a direct consequence of #4 being hard to diagnose: `_run_graph`'s exception handler
now calls `logging.getLogger(__name__).exception(...)` before emitting to the SSE bus, so a
future run failure has a real traceback in Cloud Run logs instead of only a one-line message
shown to the frontend.

### Verified working end-to-end in production

Signup → login → gated pages load → a full preset scenario run (clean_approval) completes through
every LangGraph node → `approved` with a real core-banking account reference, all against the
live URLs above with real OpenAI calls. Re-verified after each of the four fixes above.

### The one limitation this doesn't solve

Cloud Run containers have no persistent local disk across deployments — a new revision is a
brand-new container. `app/db/seed.py` correctly excludes the `users` table from its own
drop-and-recreate cycle (so accounts survive a container *restart*), but that protection is
meaningless across a *redeploy*, since the whole SQLite file starts fresh on the new container.
Confirmed directly: a test account created before a redeploy could not log in afterward. Fine for
a demo; persisting accounts across real deploys would need a managed database (Cloud SQL, etc.)
instead of local SQLite.
