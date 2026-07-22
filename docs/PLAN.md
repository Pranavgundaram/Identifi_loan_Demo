# Portfolio Project Plan: AI Loan-Origination Multi-Agent Demo

**Working name:** `identifi-document-agent-demo` (used throughout as the repo/service name)
**Location:** `C:\Users\WelCome\Desktop\identifi-document-agent-demo` (per your instruction — new folder directly on the Desktop)

This plan is written to be directly buildable. It assumes the 8 confirmed decisions in your prompt as fixed constraints and resolves every open design question below with a concrete, opinionated default. Where I made a judgment call that materially affects cost, timeline, or architecture, it's flagged **[DECISION]** so you can override before implementation starts.

---

## 0. Key decisions made in this plan (please confirm/override)

| # | Topic | Decision | Why |
|---|---|---|---|
| 1 | **Model** | Default to **`claude-sonnet-5`** for all agent LLM calls, with **`claude-haiku-4-5`** as an option for the cheap/mechanical Intake node if you want extra cost savings. NOT `claude-opus-4-8`. | This is a public, unauthenticated demo hitting a real paid API with a hard spend cap (your decision #3). Opus-tier is several times the cost of Sonnet for a task (structured extraction, classification, short compliance reasoning) that doesn't need frontier reasoning depth. You can flip a single config constant to Opus later if you want to show it off in the demo UI as a "quality" toggle — I'll wire the model name as one config value, not hardcoded per-call. |
| 2 | **A2A implementation** | Use the **real, official `a2a-sdk`** (Google's Agent2Agent protocol Python SDK, PyPI `a2a-sdk`, current v1.1.1) to run two of the CrewAI crews as actual separate A2A server processes that the LangGraph orchestrator talks to as an A2A **client** over JSON-RPC/HTTP — not just in-process function calls dressed up as "A2A". See Section B. This is more work than skipping it, but it's the only way this genuinely demonstrates the JD's A2A bullet instead of just being "LangGraph + CrewAI in one process." A lighter fallback (custom structured message envelopes, no real protocol) is documented as a fallback if the real A2A integration proves too time-consuming — see Section B's "fallback" callout. |
| 3 | **MCP implementation** | Use the **official MCP Python SDK** (`pip install mcp`, `mcp.server.fastmcp.FastMCP`) to build a real MCP server (`mock_banking_mcp_server`) with real MCP tools, run as a **subprocess over stdio** from the backend process (not a 3rd Cloud Run service, to keep your 2-container deployment target). Agents consume it via `langchain-mcp-adapters` (`MultiServerMCPClient` + `load_mcp_tools()`). This is a real MCP server wrapping mock data — architecturally legitimate, not skipped. |
| 4 | **Mock "banking" persistence** | SQLite file (`mock_bank.db`), re-seeded idempotently on every backend process start. Simple, real I/O you can literally show in a screenshot, zero extra GCP infra/cost. Documented limitation: state resets on cold start / redeploy, and is per-instance if Cloud Run scales beyond 1 instance — acceptable and explicitly called out on the landing page as "ephemeral demo data," and mitigated by capping `max-instances` low anyway (cost control, decision #3). |
| 5 | **Streaming transport** | **SSE**, not WebSocket. Justified in Section D — unidirectional flow, simpler on Cloud Run, no WS-upgrade proxy concerns, native `EventSource` on the client. |
| 6 | **Cloud Run confirmed** vs GKE/App Engine | Confirmed. Two stateless containers, scale-to-zero, per-request billing, native Secret Manager + Artifact Registry integration — GKE is cluster-management overkill for a 2-service portfolio demo; App Engine is viable but Cloud Run is the more modern default and gives cleaner secret/revision/traffic-split ergonomics. |
| 7 | **Local package managers** | Backend: `pip` + `venv` (stdlib, zero extra install) with a pinned `requirements.txt`. Frontend: `npm` (already installed, v10.9.3). No `poetry`/`pnpm` — keeps setup friction low on a fresh Windows machine. |
| 8 | **Python version** | Pin to **Python 3.13** via the `py -3.13` launcher (already installed on this machine) for the backend venv — **not** the system default Python 3.14, which is too new and risks pip install failures for `crewai`/`langgraph`/`a2a-sdk`'s transitive dependency chain (numpy, pydantic-core wheels, etc. often lag behind the newest CPython by several months). |
| 9 | **Docker Desktop** | **Not required.** Docker isn't installed on this machine, and Docker Desktop on Windows needs WSL2 — a nontrivial extra setup step. Instead, use `gcloud builds submit` (Cloud Build) to build container images entirely in GCP from source, with no local Docker daemon needed at all. Local dev/testing runs the apps directly (`uvicorn`, `npm run dev`), not in containers. Docker Desktop install is offered as an *optional* stretch step only if you want to test the exact container image locally before deploying. |
| 10 | **GCP project id / billing account / domain** | Not yet chosen — these need you interactively (gcloud auth login is a browser flow; billing account linkage requires your GCP account). Section F gives exact commands with placeholders; you'll supply the project id, billing account id, and region when we execute. |
| 11 | **Scenario data source** | Real public dataset: the Kaggle/Analytics Vidhya **"Loan Prediction Problem Dataset"** (614 rows), fetched once via `kagglehub`, transformed locally into 5 natural-language scenario blobs (real structured values + Faker-synthesized names, since the dataset has no PII). Raw CSV is gitignored (not redistributed); only the derived scenario text is committed. See Section B for full detail and why this dataset was picked over alternatives. |

If any of #1-#10 should be different, tell me before implementation starts — everything below is built around these choices.

---

## A. Repo / folder structure

```
identifi-document-agent-demo/
├── README.md                          # what this is, live demo link, screenshots, JD-mapping summary
├── .gitignore                         # includes backend/app/data/loan_prediction_raw.csv (raw Kaggle dataset, not redistributed)
├── docs/
│   ├── architecture.md                # architecture diagram (mermaid) + prose, mirrors landing page content
│   ├── jd-mapping.md                  # JD bullet -> feature -> file path, source for landing page copy
│   └── screenshots/
├── backend/
│   ├── requirements.txt
│   ├── requirements-dev.txt           # pytest, httpx, ruff
│   ├── Dockerfile
│   ├── .env.example                   # ANTHROPIC_API_KEY=, RATE_LIMIT_*, SPEND_CAP_USD_PER_DAY=, MODEL_NAME=
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                    # FastAPI app; startup hook seeds DB + spawns MCP subprocess
│   │   ├── config.py                  # pydantic-settings Settings object
│   │   ├── api/
│   │   │   ├── demo.py                # POST /api/demo/prepare, GET /api/demo/run/{run_id}/stream, GET /api/demo/scenarios
│   │   │   └── health.py              # GET /healthz
│   │   ├── agents/
│   │   │   ├── state.py               # LoanWorkflowState (pydantic model) - the shared state schema
│   │   │   ├── graph.py               # LangGraph StateGraph: nodes, edges, conditional routing
│   │   │   ├── events.py              # EventBus: asyncio.Queue-based emit/drain used to feed SSE
│   │   │   ├── crews/
│   │   │   │   ├── extraction_crew.py     # CrewAI: Extraction Agent (+ optional Doc-Quality sub-agent)
│   │   │   │   ├── compliance_crew.py     # CrewAI: KYC/AML Agent + Income-Verification Agent + Compliance-Lead Agent
│   │   │   │   ├── routing_crew.py        # CrewAI: Routing Agent
│   │   │   │   └── core_banking_crew.py   # CrewAI: Core-Banking-Update Agent + Status-Tracking Agent
│   │   │   └── a2a/
│   │   │       ├── extraction_service.py  # A2A server: wraps extraction_crew + compliance_crew (a2a-sdk)
│   │   │       ├── banking_ops_service.py # A2A server: wraps routing_crew + core_banking_crew (a2a-sdk)
│   │   │       ├── agent_cards.py         # Agent Card definitions for both services
│   │   │       └── client.py              # A2A client helper used by the LangGraph orchestrator node functions
│   │   ├── mcp_server/
│   │   │   ├── server.py              # FastMCP server: tool registrations
│   │   │   ├── tools.py               # tool implementations (see Section C)
│   │   │   └── client_wiring.py       # MultiServerMCPClient setup -> LangChain tools -> CrewAI tool adapters
│   │   ├── db/
│   │   │   ├── models.py              # SQLAlchemy models: Customer, Account, LoanApplication, DocumentStatusEvent
│   │   │   ├── seed.py                # idempotent seed: fake customers/accounts + preset scenario fixtures
│   │   │   └── session.py             # engine/session factory (aiosqlite)
│   │   ├── scenarios/
│   │   │   └── presets.py             # 5 canned scenarios derived from the Kaggle loan-prediction dataset (see Section B)
│   │   └── security/
│   │       ├── rate_limit.py          # slowapi Limiter config (per-IP)
│   │       └── spend_guard.py         # rolling daily token-spend cap tracker
│   ├── scripts/
│   │   ├── fetch_dataset.py           # one-time: kagglehub download -> backend/app/data/loan_prediction_raw.csv (gitignored)
│   │   ├── build_scenarios_from_dataset.py  # one-time: sample rows -> Faker names -> render prose -> write presets.py + seed fixtures
│   │   └── run_pipeline_cli.py        # CLI: run one scenario through the graph, print each transition (Milestone 1 tool)
│   └── tests/
│       ├── test_mcp_tools.py          # unit tests against the mock DB, no LLM calls
│       ├── test_graph_shape.py        # asserts graph nodes/edges match the design, no LLM calls
│       └── test_scenarios_e2e.py      # real Anthropic API calls, marked @pytest.mark.slow, skipped by default in CI-less local runs
├── frontend/
│   ├── package.json
│   ├── next.config.js
│   ├── tsconfig.json
│   ├── Dockerfile
│   ├── .env.example                   # NEXT_PUBLIC_API_BASE_URL=
│   ├── app/
│   │   ├── layout.tsx
│   │   ├── page.tsx                   # landing/overview: architecture diagram, stack explanation, JD-mapping
│   │   ├── demo/
│   │   │   ├── page.tsx               # scenario picker + free-form upload/paste form
│   │   │   └── [runId]/page.tsx       # live trace view: React Flow graph + event log panel
│   ├── components/
│   │   ├── ArchitectureDiagram.tsx
│   │   ├── ScenarioPicker.tsx
│   │   ├── UploadForm.tsx
│   │   ├── AgentFlowGraph.tsx         # @xyflow/react wrapper, node status highlighting
│   │   ├── EventLogPanel.tsx          # scrolling structured log of every SSE event
│   │   └── JDMappingSection.tsx
│   ├── lib/
│   │   ├── api.ts                     # fetch + EventSource helpers
│   │   └── types.ts                   # TS types mirroring backend event/state schema
│   └── styles/
│       └── globals.css                # Tailwind entry
├── infra/
│   ├── deploy.ps1                     # PowerShell: gcloud builds submit + gcloud run deploy, both services
│   ├── deploy.sh                      # bash/git-bash equivalent
│   ├── setup_gcp.ps1                  # one-time: enable APIs, create AR repo, create secret, set budget (documents manual steps too)
│   └── README.md                      # exact ordered gcloud commands, since first run needs interactive auth
```

Note: Dockerfiles live inside `backend/` and `frontend/` (co-located with the app they build — standard practice), while `infra/` holds only deploy orchestration scripts and GCP setup docs, per your ask for "infra/ for Dockerfiles + GCP deploy scripts." Flagging this as a minor interpretation choice.

---

## B. Agent workflow graph — the concrete design

### Why both LangGraph *and* CrewAI (not just one)

LangGraph is the **top-level state machine** — it owns the overall loan-application workflow: what step comes next, what state is threaded through, and the conditional branching (missing docs / fraud flag / manual review / approved). CrewAI is used **inside specific LangGraph nodes** to run small teams of role-based agents that genuinely collaborate on a sub-task (e.g., the compliance node is itself a 3-agent CrewAI crew: a KYC/AML agent, an income-verification agent, and a compliance-lead agent who synthesizes their findings into a single verdict). This mirrors how a real bank's system would be built (a state-machine backbone with pluggable specialist teams) and lets the demo legitimately show off both frameworks rather than picking one and namedropping the other.

### State schema (`backend/app/agents/state.py`)

```python
class LoanWorkflowState(BaseModel):
    application_id: str
    source: Literal["preset", "upload"]
    raw_input_text: str
    scenario_id: str | None = None          # set when source == "preset"

    extracted_data: dict | None = None       # applicant name, DOB, SSN-last4, income, employer,
                                              # loan_type, loan_amount, requested_term, property_address
    extraction_confidence: float | None = None

    routing_decision: str | None = None      # "consumer_lending" | "mortgage_underwriting" |
                                              # "fraud_review" | "high_risk_review"
    customer_profile: dict | None = None     # from MCP lookup_customer_profile

    compliance_flags: list[dict] = []
    compliance_status: Literal["pass", "fail", "manual_review"] | None = None

    core_banking_result: dict | None = None  # account_id, reference_number, status
    document_status_history: list[dict] = [] # [{status, note, ts}]

    a2a_messages: list[dict] = []            # trace of every A2A envelope sent/received
    mcp_tool_calls: list[dict] = []          # trace of every MCP tool call+result

    errors: list[str] = []
    final_status: Literal[
        "approved", "rejected", "pending_manual_review", "missing_documents"
    ] | None = None
```

### LangGraph nodes and edges

```
intake
  -> extract_data
       -> [conditional: extraction_confidence < 0.6 or required fields missing]
            -> missing_documents  (terminal branch)
            -> route_application
                 -> compliance_check
                      -> [conditional: compliance_status]
                           "fail"          -> reject             (terminal branch)
                           "manual_review" -> manual_review_queue (terminal branch)
                           "pass"          -> update_core_banking
                                                -> track_status
                                                     -> finalize
missing_documents -> track_status -> finalize
reject            -> track_status -> finalize
manual_review_queue -> track_status -> finalize
```

9 distinct nodes, 3 conditional branch points, 4 converging terminal paths — enough for a real, non-trivial React Flow diagram (Section D) that isn't just a straight line.

**Node -> implementation mapping:**

| Node | What it does | Framework used | MCP tools called |
|---|---|---|---|
| `intake` | Normalize raw input (preset scenario text or uploaded doc/text), write first `document_status_history` entry | plain Python | `update_document_status` |
| `extract_data` | LLM structured extraction (`output_config.format` json_schema, model = Sonnet 5) of applicant/loan fields from raw text | Single `langchain-anthropic` call — deliberately **not** CrewAI here; extraction is a single well-defined task, don't reach for multi-agent machinery where a single structured call suffices | none |
| `route_application` | CrewAI **Routing Agent** decides target team based on loan type/size/keywords + existing-customer lookup | CrewAI (1-agent crew, `routing_crew.py`) | `lookup_customer_profile` |
| `compliance_check` | 3-agent CrewAI crew: KYC/AML Agent (`verify_identity`), Income-Verification Agent (`check_income_consistency`), Compliance-Lead Agent (synthesizes + `fraud_score`) | CrewAI (`compliance_crew.py`), invoked via **A2A** call to the Extraction/Compliance A2A service (see below) | `verify_identity`, `check_income_consistency`, `fraud_score` |
| `update_core_banking` | CrewAI **Core-Banking-Update Agent** writes the loan account record | CrewAI (`core_banking_crew.py`), invoked via **A2A** call to the Banking-Ops A2A service | `core_banking_create_or_update_loan_account` |
| `track_status` | CrewAI **Status-Tracking Agent** finalizes status history entries; also the node other node types funnel into | CrewAI (1-agent, part of `core_banking_crew.py`) | `update_document_status`, `get_document_status` |
| `missing_documents` / `reject` / `manual_review_queue` | Terminal branches — set `final_status`, add a status history entry | plain Python | `update_document_status` |
| `finalize` | Assemble the final summary payload streamed to the frontend | plain Python | none |

### What "A2A communication" concretely is in this build

Two separate long-lived processes, each an actual **A2A server** (using `a2a-sdk`, with an Agent Card at its well-known endpoint):

1. **`extraction_service`** — hosts the Extraction step's LLM call plus the 3-agent Compliance CrewAI crew. Advertises skills: `extract_loan_application_data`, `run_compliance_check`.
2. **`banking_ops_service`** — hosts the Routing crew and the Core-Banking-Update + Status-Tracking crew. Advertises skills: `route_application`, `update_core_banking_record`, `track_document_status`.

The **LangGraph orchestrator** (running in the main FastAPI process) is an **A2A client**: for the `compliance_check` node, it sends an A2A task (`message/send` or `tasks/send` depending on SDK version at implementation time — verify against installed `a2a-sdk` 1.x API surface) to `extraction_service` with the extracted application data, polls/streams the task until completion, and receives back the compliance verdict as a structured A2A message. Same pattern for `update_core_banking` -> `banking_ops_service`. Every request and response is appended to `state.a2a_messages` (sender, receiver, task_id, message_type, payload, timestamp) and emitted live to the SSE event bus, so the trace UI can show literal "Agent A -> Agent B: {...}" hops — this is what makes the demo genuinely different from "it's just LangGraph."

For a first local run, both A2A services can run as separate asyncio tasks / separate local ports (e.g. `localhost:8100`, `localhost:8101`) started by the same backend process at startup — no separate containers needed for the demo's 2-container deployment constraint. If `a2a-sdk`'s current API surface (it's a young, fast-moving library — v1.1.1 as of writing) turns out to be too unstable/complex to wire up within the time budget, **documented fallback**: replace the A2A server/client hop with a plain internal async function call that still constructs and logs an identical-looking structured message envelope (same fields: sender, receiver, task_id, payload) so the trace UI and landing-page story are unaffected — only the transport underneath changes from "real A2A protocol over HTTP" to "in-process, protocol-shaped." This fallback decision point is called out again in Milestone 2 below so it doesn't silently slip.

### 5 preset scenarios (`backend/app/scenarios/presets.py`) — grounded in a real public dataset

**Dataset source [DECISION #11]:** the classic **"Loan Prediction Problem Dataset"** (Analytics Vidhya / Kaggle, `altruistdelhite04/loan-prediction-problem-dataset`, also mirrored as `ninzaami/loan-predication` and on HuggingFace) — 614 rows, 13 columns: `Loan_ID, Gender, Married, Dependents, Education, Self_Employed, ApplicantIncome, CoapplicantIncome, LoanAmount, Loan_Amount_Term, Credit_History, Property_Area, Loan_Status`. Chosen over the alternative I also checked (`AnguloM/loan_data` on HuggingFace, a LendingClub-style 9,578-row credit-risk dataset) because it has applicant-shaped fields (education, dependents, employment, property area) that map directly onto a "loan application" narrative, **and** it has naturally-occurring missing values in exactly the columns you'd expect a real intake form to sometimes miss (`Gender`, `Married`, `Dependents`, `Self_Employed`, `LoanAmount`, `Loan_Amount_Term`, `Credit_History`) plus a real `Loan_Status` (Y/N) label — both are used directly to pick which real rows become which scenario, instead of me inventing the numbers.

**Important architectural note:** this dataset is *structured/tabular*, not documents — but the whole point of the demo is "extract key data using LLMs" from unstructured text. So the pipeline is:
1. **One-time offline step** (`backend/scripts/fetch_dataset.py`): download the raw CSV via `kagglehub` (needs a free Kaggle account + API token — a one-time setup step, documented in Milestone 1) into `backend/app/data/loan_prediction_raw.csv`. This raw file is **gitignored, not committed** — Kaggle dataset licensing is ambiguous for redistribution in a public GitHub portfolio repo, so we don't redistribute it, only derive from it locally.
2. **One-time offline step** (`backend/scripts/build_scenarios_from_dataset.py`): using `pandas`, pick one representative real row per scenario archetype below, synthesize a plausible name/DOB/employer with `Faker` (the dataset has no PII at all — `Loan_ID` is a synthetic code), and render the row into a natural-language application blob via a text template (e.g. *"Hi, I'm applying for a home loan. I'm married with 2 dependents, I'm self-employed, my monthly income is $X and my co-applicant's is $Y..."*). The **output** of this script — the 5 rendered text blobs + their structured ground-truth values — **is committed** to `backend/app/scenarios/presets.py` (it's a derived/transformed artifact, not a raw redistribution of the dataset).
3. The LLM extraction node still has to parse the rendered prose back into structured fields at runtime — the "LLM extraction" demo value is fully preserved; only the underlying numbers are now sourced from a real published dataset instead of hand-invented.

**The 5 scenarios, mapped to real rows from the dataset:**

1. **`clean_approval`** — a row with `Loan_Status=Y`, `Credit_History=1`, no missing fields, moderate income -> approved.
2. **`missing_docs`** — a row with real `NaN`s in `LoanAmount`/`Self_Employed` (these occur naturally in the dataset) rendered as an application that simply omits those fields -> extraction confidence low -> `missing_documents` branch.
3. **`fraud_income_mismatch`** — a row's `ApplicantIncome` is used for the applicant's *stated* income, then the seeded mock payroll record is deliberately set lower -> compliance fail -> `reject`. (The mismatch itself is injected by us, since the dataset has no ground truth for fraud — the income figure is real, the "lie" is a mock-tool seed choice.)
4. **`high_risk_review`** — a row with `Loan_Status=N`, `Credit_History=0`, large `LoanAmount`, `Property_Area=Urban` -> manual review.
5. **`identity_mismatch`** — any clean-ish row, with the mock KYC seed deliberately set to a non-matching DOB -> compliance fail -> `reject` (distinct failure mode from #3).

Each preset is the rendered plain-text blob (as if pasted from an intake form/email) plus a seeded customer record in `mock_bank.db` so the MCP tool lookups return deterministic, scenario-appropriate results. The broader mock customer/payroll table (`backend/app/db/seed.py`) is also populated from ~20-30 additional sampled rows (same Faker-name treatment) rather than fully hand-invented, so "existing customer" lookups have some realistic variety too.

---

## C. Mock banking backend (the "MCP-style tool interface")

**Approach:** a real MCP server (official `mcp` Python SDK, `FastMCP`), not a bare set of Python functions — this is the "actually implementing an MCP server, even if it wraps mock data" path you asked for, and it's barely more code than skipping MCP.

`backend/app/mcp_server/server.py` — `FastMCP("mock-banking")` instance registering these tools (`backend/app/mcp_server/tools.py`):

| Tool | Signature | Backing store |
|---|---|---|
| `lookup_customer_profile(name_or_id: str)` | returns existing customer + account summary, or `{"found": false}` | `customers`, `accounts` tables |
| `verify_identity(name, dob, id_last4)` | mock external KYC/AML API — returns `{match, confidence, source: "MockKYCProvider"}`, deterministic per scenario | seeded lookup table keyed by scenario |
| `check_income_consistency(stated_income, employer, applicant_key)` | mock payroll/bureau check — returns `{consistent, payroll_reported_income, delta_pct}` | seeded lookup table |
| `fraud_score(application_payload: dict)` | mock heuristic score + flags | pure function over payload + seeded scenario knobs |
| `core_banking_create_or_update_loan_account(customer_id, loan_details)` | **writes** a row to `loan_accounts`, returns `{account_id, reference_number, status}` | `loan_accounts` table (real write) |
| `update_document_status(application_id, status, note)` | **writes** a row to `document_status_events` | `document_status_events` table (real write) |
| `get_document_status(application_id)` | reads status history | `document_status_events` table |

**Data store:** SQLite (`mock_bank.db`), via SQLAlchemy + `aiosqlite`. `backend/app/db/seed.py` runs at FastAPI startup, idempotently (drop-and-recreate or `INSERT OR IGNORE`) seeding ~8 fake customers/accounts and the 5 scenario fixture rows. This is simplest-while-still-legitimate: real persisted rows, no external DB service, no extra GCP cost, and you can open the `.db` file with any SQLite viewer for a screenshot proving it's not just stubbed returns.

**Wiring agents to the MCP server:** `backend/app/mcp_server/client_wiring.py` spins up the MCP server as a **stdio subprocess** at backend startup and uses `langchain-mcp-adapters`' `MultiServerMCPClient` + `load_mcp_tools()` to convert the MCP tools into LangChain `Tool` objects. Those LangChain tools are then wrapped for CrewAI agents (CrewAI's own `crewai-tools` package may ship an `MCPServerAdapter` — verify its exact current API against the installed version at implementation time; if not usable as-is, write a ~15-line adapter class implementing CrewAI's `BaseTool` interface that delegates `_run()` to the already-loaded LangChain tool's `.invoke()`). Every tool call (name, args, result, latency) is appended to `state.mcp_tool_calls` and emitted to the SSE bus for the trace UI.

**Stretch goal (not in the base milestones):** move the MCP server to its own Cloud Run service using the streamable-HTTP MCP transport instead of a stdio subprocess, so the architecture diagram can show a literal separate "Core Banking / MCP Server" box. Documented as optional Milestone 9 add-on, not required for the base 2-container deployment target.

---

## D. Real-time streaming design

### Transport: SSE, not WebSocket — justification

- Data flow is one-directional for this demo: server -> client progress events. The client never needs to send anything mid-run (no interrupt/steer UI in scope).
- Cloud Run supports long-lived streaming HTTP responses cleanly; SSE rides on plain HTTP/1.1 without a WebSocket upgrade, which is one less thing to get wrong behind Cloud Run's front-end proxy.
- The browser's native `EventSource` handles reconnection/parsing for free — no client-side WS library needed.
- A demo run finishes in well under a minute; Cloud Run's default request timeout (configurable up to 60 min) is not a constraint either way.

### Endpoint design

1. `POST /api/demo/prepare` — body: `{scenario_id}` **or** `{uploaded_text}`. Validates size (Section E), creates a `run_id`, stores the initial state, returns `{run_id}`. Kicks off the LangGraph run as a background `asyncio.Task` immediately (don't wait for the SSE connection to start it — see race note below).
2. `GET /api/demo/run/{run_id}/stream` — SSE endpoint (`sse-starlette.EventSourceResponse` or a hand-rolled `StreamingResponse` with `media_type="text/event-stream"`). Consumes the run's `EventBus` (an `asyncio.Queue` keyed by `run_id`) and yields `data: {json}\n\n` until a `done`/`error` sentinel event, then closes.

Using a GET for the stream (with `run_id` as a path param, no body) means the frontend can use a plain `new EventSource(url)` — no need for a POST-capable SSE client. Splitting `prepare` (POST) from `stream` (GET) is exactly why this two-step shape is used instead of a single streaming POST.

**Race note:** since `prepare` starts the graph immediately (not waiting for the stream to connect), early events could be emitted before the frontend opens the `EventSource`. Mitigate by buffering all events for a run in the queue (they're cheap, small JSON blobs) rather than dropping unread events, so a stream that connects a few hundred ms late still sees `run_started` and everything after it in order.

**Event schema** (`{type, run_id, node, timestamp, payload}`), `type` one of: `run_started`, `node_start`, `node_end`, `mcp_tool_call`, `mcp_tool_result`, `a2a_message_sent`, `a2a_message_received`, `status_update`, `error`, `done`. LangGraph's own `astream()`/`astream_events()` gives node-boundary events for free; the MCP/A2A events are emitted manually from inside node functions via `await event_bus.emit(...)` since they happen inside a node's body, not at LangGraph's own graph-transition boundaries. Both streams interleave into the same per-run `asyncio.Queue`, and the SSE generator just drains that queue in arrival order.

### Frontend visualization

- `AgentFlowGraph.tsx` — `@xyflow/react` (the current package name; the old `reactflow` package name is deprecated/aliased — verify current version at implementation time) rendering the 9 LangGraph nodes + edges laid out top-to-bottom, including the 3 terminal branches. Each node's fill/border state (`pending` -> `active` -> `done`/`error`) updates as `node_start`/`node_end` SSE events arrive.
- `EventLogPanel.tsx` — a scrolling, timestamped log rendering every SSE event verbatim (tool call args/results truncated to a readable length, A2A envelopes shown as "Extraction Service -> Banking Ops Service: {...}"), so a visitor can see the LangGraph state, the MCP tool calls, and the A2A messages all in one place, satisfying the JD's "workflow trace" ask directly.
- State management: React state / `useReducer` in the `[runId]/page.tsx` client component fed by a `useEffect` that opens the `EventSource` and dispatches each parsed event; no need for Redux/Zustand at this scale.

---

## E. Cost / abuse control for the public demo

- **Per-IP rate limiting:** `slowapi` (FastAPI-native wrapper over the `limits` library) with **in-memory storage**, e.g. 5 runs/hour and 20/day per IP on `POST /api/demo/prepare`. In-memory (not Redis) is a deliberate simplification, made consistent by capping Cloud Run `--max-instances` low (see below) so there's realistically only 1-2 backend instances splitting traffic — call this tradeoff out explicitly rather than paying for Memorystore/Redis on a portfolio demo.
- **Upload size/content caps:** reject free-form uploads over ~20,000 characters (or ~200 KB for file uploads) with a 413, enforced before any LLM call.
- **Hard spend cap (defense in depth beyond GCP's billing alert, which is notify-only):** `backend/app/security/spend_guard.py` maintains a rolling daily counter (in-memory, reset at UTC midnight; persisted to a tiny JSON file so a redeploy doesn't reset it mid-day if that matters to you) computed from each response's `usage.input_tokens`/`usage.output_tokens` times the model's per-token price. If the running daily total exceeds a configured `SPEND_CAP_USD_PER_DAY` (e.g. `$3`), `POST /api/demo/prepare` returns 429 ("Demo temporarily unavailable — daily budget reached, resets at UTC midnight") **before** calling any LLM.
- **Anthropic-console-side cap too:** set a workspace/API-key spend limit directly in the Anthropic Console (platform.claude.com -> Settings -> billing limits) as a second independent backstop that doesn't depend on your own code being bug-free.
- **GCP budget alert:** `gcloud billing budgets create` (or Console) with 50/90/100% threshold email notifications on the project. This is **notification-only** — it does not stop spend by itself. Do **not** wire it to auto-disable billing (that kills the entire GCP project, including anything else in it); rely on the two application-level caps above for actual enforcement.
- **Cloud Run scaling caps:** `--max-instances=2` or `3`, `--min-instances=0` (accept cold starts on a portfolio demo — free when idle), reasonable `--concurrency` (e.g. 10, since each request holds an SSE connection open for the run's duration, not truly concurrent CPU-heavy work).

---

## F. GCP deployment

**Confirmed: Cloud Run** — two services (`identifi-demo-backend`, `identifi-demo-frontend`), Artifact Registry for images, Cloud Build for image builds (no local Docker needed — see decision #9), Secret Manager for the Anthropic key, a billing budget alert. This is the right shape for a low-traffic, two-small-container portfolio demo; GKE's cluster overhead and App Engine's more opinionated runtime model both add complexity this project doesn't need.

### One-time project setup (run interactively when we execute — needs your GCP login/billing account)

```powershell
# Install gcloud CLI (Windows): download & run the installer from
# https://cloud.google.com/sdk/docs/install , or:
(New-Object Net.WebClient).DownloadFile("https://dl.google.com/dl/cloudsdk/channels/rapid/GoogleCloudSDKInstaller.exe", "$env:TEMP\GoogleCloudSDKInstaller.exe")
& "$env:TEMP\GoogleCloudSDKInstaller.exe"

gcloud init                                   # interactive login + default project/region picker
gcloud projects create identifi-document-agent-demo-<uid>  # unique project id - you'll pick this
gcloud config set project identifi-document-agent-demo-<uid>
gcloud billing projects link identifi-document-agent-demo-<uid> --billing-account=<YOUR_BILLING_ACCOUNT_ID>

gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com secretmanager.googleapis.com billingbudgets.googleapis.com

gcloud artifacts repositories create identifi-demo-repo --repository-format=docker --location=us-central1

# Anthropic key: get one at platform.claude.com -> Settings -> API Keys (you don't have one yet -
# this is the point where you create it). Also set a workspace spend limit there (Section E).
gcloud secrets create anthropic-api-key --data-file=-
# (paste the key, then Ctrl-Z / Enter on Windows PowerShell to end stdin)

gcloud iam service-accounts create identifi-demo-runtime
gcloud secrets add-iam-policy-binding anthropic-api-key --member="serviceAccount:identifi-demo-runtime@identifi-document-agent-demo-<uid>.iam.gserviceaccount.com" --role="roles/secretmanager.secretAccessor"
```

### Build & deploy (repeatable — `infra/deploy.ps1` wraps these)

```powershell
$REGION = "us-central1"
$PROJECT = "identifi-document-agent-demo-<uid>"
$REPO = "$REGION-docker.pkg.dev/$PROJECT/identifi-demo-repo"

gcloud builds submit backend  --tag "$REPO/backend"
gcloud builds submit frontend --tag "$REPO/frontend"

gcloud run deploy identifi-demo-backend --image "$REPO/backend" --region $REGION --allow-unauthenticated --service-account "identifi-demo-runtime@$PROJECT.iam.gserviceaccount.com" --set-secrets=ANTHROPIC_API_KEY=anthropic-api-key:latest --set-env-vars="MODEL_NAME=claude-sonnet-5,SPEND_CAP_USD_PER_DAY=3" --max-instances=2 --min-instances=0 --memory=512Mi

$BACKEND_URL = gcloud run services describe identifi-demo-backend --region $REGION --format "value(status.url)"

gcloud run deploy identifi-demo-frontend --image "$REPO/frontend" --region $REGION --allow-unauthenticated --set-env-vars="NEXT_PUBLIC_API_BASE_URL=$BACKEND_URL" --max-instances=2 --min-instances=0 --memory=256Mi
```

- HTTPS is automatic/default on Cloud Run — nothing to configure.
- Custom domain (optional, only if you want a vanity URL instead of `*.run.app`): `gcloud run domain-mappings create --service=identifi-demo-frontend --domain=<yourdomain>` after verifying domain ownership in Search Console. Treated as an optional stretch step, not required.
- Budget alert: `gcloud billing budgets create --billing-account=<id> --display-name="identifi-demo-budget" --budget-amount=10USD` with threshold rules, or set up via Console (simpler UI for the 50/90/100% notification rules).

---

## G. Build order / milestones

1. **Dataset + local agent pipeline, no web layer.** First: create a free Kaggle account/API token if needed, run `scripts/fetch_dataset.py` (kagglehub download) then `scripts/build_scenarios_from_dataset.py` (pandas + Faker -> renders `presets.py` and extra seed fixtures). Then build `backend/app/agents/state.py`, `graph.py`, the MCP server + tools + SQLite seed, and the CrewAI crews - call them directly via `scripts/run_pipeline_cli.py --scenario clean_approval`, printing each state transition to the console. Get all 5 presets running end-to-end with real Anthropic API calls before writing any FastAPI/A2A/frontend code. **The LangGraph + CrewAI + MCP tool-calling wiring is the highest-risk part of the whole project - de-risk it first, alone; the dataset step is low-risk but must come first since presets.py depends on it.**
2. **A2A layer.** Stand up `extraction_service` and `banking_ops_service` as real `a2a-sdk` servers, wire the orchestrator as an A2A client for the `compliance_check` and `update_core_banking` node bodies. **Decision point:** if `a2a-sdk`'s current API is too unstable to finish this in reasonable time, fall back to the protocol-shaped-but-in-process approach documented in Section B and move on - don't let this block the rest of the project.
3. **FastAPI + SSE.** `POST /api/demo/prepare`, `GET /api/demo/run/{id}/stream`, the `EventBus`, rate limiting (`slowapi`) and the spend guard. Smoke-test with `curl`/httpx against the local backend only (no frontend yet).
4. **Next.js frontend against local backend.** Landing page, `/demo` scenario picker + upload form, `[runId]` trace page with `@xyflow/react` graph + event log panel, all pointed at `localhost:8000`.
5. **Containerize.** Write `backend/Dockerfile` and `frontend/Dockerfile`. Optionally install Docker Desktop + WSL2 if you want to `docker build`/`docker run` locally first; otherwise skip straight to Cloud Build in the next step.
6. **GCP setup.** Everything in Section F's one-time setup block - gcloud install, project creation, billing link, APIs, Artifact Registry, Secret Manager, IAM.
7. **Deploy.** `gcloud builds submit` + `gcloud run deploy` for both services; verify the public URL end-to-end.
8. **Rate limiting / budget caps in production.** Confirm `slowapi` limits and the spend guard are active against the deployed backend (not just local), set up the GCP budget alert, set the Anthropic Console spend limit.
9. **Polish.** Landing page content mapping every implemented feature to a specific JD bullet (`docs/jd-mapping.md` feeds this directly), architecture diagram, README, screenshots. Optional stretch: split the MCP server into its own Cloud Run service (streamable HTTP transport) for a 3-service architecture diagram.

---

## H. Verification / testing approach

**Local, before any deployment:**
- `pytest backend/tests/test_mcp_tools.py` — unit tests against the seeded SQLite DB (customer lookup, income-consistency logic, core-banking write), no LLM calls, fast and free to run repeatedly.
- `pytest backend/tests/test_graph_shape.py` — asserts the LangGraph graph's node/edge structure matches Section B's design (catches accidental topology drift), no LLM calls. Also use `graph.get_graph().draw_mermaid()` to visually diff against the intended design.
- `python scripts/run_pipeline_cli.py --scenario <each of the 5 presets>` — real Anthropic API calls, run manually once per preset, inspect the printed final state and `final_status` against the expected outcome table in Section B. This is the actual "does the agent pipeline work" gate before building anything else on top.
- `pytest backend/tests/test_scenarios_e2e.py -m slow` — the same 5 scenarios as an automated (optional, real-API-cost) regression test once the CLI proves them out manually.
- FastAPI layer: `httpx` against `localhost:8000` — POST `/api/demo/prepare`, then GET the SSE stream and assert events arrive in the expected order (`run_started` -> ... -> `done`).
- Rate limiting: hit `/api/demo/prepare` more than the configured limit in a tight loop, confirm a 429 with the expected retry message.
- Frontend: `npm run dev` against the local backend, manually run all 5 presets + one free-form upload in the browser, confirm the React Flow graph highlights nodes in the correct order and the event log panel renders every event type without console errors.

**After deployment:**
- `curl https://<backend-url>/healthz` — basic liveness check.
- Run one full demo through the **public frontend URL**, watching Cloud Run logs live (`gcloud run services logs tail identifi-demo-backend`) to confirm no errors and that the Anthropic key is being read from Secret Manager (never appears in plaintext logs).
- Confirm the SQLite seed re-runs cleanly on a fresh Cloud Run cold start (kill and let it spin up again, or force a new revision).
- Confirm the rate limiter and spend guard are active against the deployed instance, not just localhost (repeat the rapid-request test against the public URL).
- Verify the GCP budget alert email arrives at the 50% threshold (can be tested by lowering the budget amount temporarily, or just trust the config and revert after one real day of traffic).

---

## Open items to confirm before implementation begins

1. Confirm or override decisions #1-#11 in Section 0.
2. GCP project id, billing account id, and target region (default assumed: `us-central1`) - needed for Section F.
3. Whether you want the optional stretch items (custom domain, MCP-as-separate-service, Docker Desktop local testing) in scope now or deferred indefinitely.
4. Confirm you're OK creating a free Kaggle account (for `kagglehub` API token) if you don't already have one — needed only for the one-time local dataset fetch in Milestone 1, not for deployment.

---

## Concrete package/library list (backend)

`fastapi`, `uvicorn[standard]`, `langgraph`, `langchain-anthropic`, `langchain-core`, `crewai`, `crewai[tools]`, `mcp` (official MCP SDK, `FastMCP`), `langchain-mcp-adapters`, `a2a-sdk`, `sqlalchemy`, `aiosqlite`, `pydantic`, `pydantic-settings`, `slowapi`, `sse-starlette`, `httpx`, `python-multipart` (file upload), `python-dotenv`, `pandas` + `kagglehub` (dataset fetch/build scripts only, not a runtime dependency of the deployed service), `Faker` (synthesize applicant names/DOB on top of real dataset rows).

## Concrete package/library list (frontend)

`next`, `react`, `react-dom`, `@xyflow/react` (React Flow, current package name), `tailwindcss`, `typescript`, `zod` (client-side SSE payload validation), `clsx`.
