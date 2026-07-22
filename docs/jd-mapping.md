# JD -> feature -> file mapping

This demo was built to demonstrate a specific set of skills called out in a
banking-sector agentic-AI job description: multi-agent orchestration
(LangChain/LangGraph), role-based agent crews (CrewAI), tool access via the
Model Context Protocol (MCP), agent-to-agent communication (A2A), and applying
all of that to a real banking workflow (loan origination) with the
guardrails a production financial system needs (rate limiting, spend caps,
auditable traces). This table is the source of truth for the landing page's
stack-mapping copy (`frontend/app/page.tsx`) — update both together.

| JD bullet | What this demo does | Where |
|---|---|---|
| **Design and orchestrate multi-step agentic workflows** | A 10-node LangGraph `StateGraph` drives the entire loan-application lifecycle: intake -> extraction -> routing -> compliance -> core-banking update, with 3 conditional terminal branches (missing docs, rejected, manual review) that all converge on status tracking and finalization. | `backend/app/agents/graph.py`, `backend/app/agents/state.py` |
| **Build and coordinate role-based agent teams (CrewAI)** | Three CrewAI crews run inside individual graph nodes: a 1-agent Routing crew, a 3-agent Compliance crew (KYC/AML analyst, income-verification analyst, compliance lead who synthesizes both into one verdict), and a Core-Banking/Status-Tracking crew. Each agent has its own role, goal, and scoped toolset rather than one agent doing everything. | `backend/app/agents/crews/routing_crew.py`, `compliance_crew.py`, `core_banking_crew.py` |
| **Give agents real tool access via MCP** | A real MCP server (official Python SDK, `FastMCP`) exposes 7 banking tools over stdio: customer lookup, KYC/AML verification, income-consistency checks, fraud scoring, core-banking writes, and document-status tracking. Agents consume it as LangChain tools via `langchain-mcp-adapters`, then a thin delegate adapts those into CrewAI `BaseTool`s — not a bare Python function call dressed up as "tool use." | `backend/app/mcp_server/server.py`, `tools.py`, `client_wiring.py` |
| **Implement agent-to-agent (A2A) communication** | Every hand-off between the orchestrator and a specialist crew is logged as a structured message envelope (sender, receiver, task_id, message_type, payload, timestamp) and streamed live to the browser as an explicit "Agent A -> Agent B" trace. Implemented as the plan's documented fallback (protocol-shaped in-process calls, not a live `a2a-sdk` JSON-RPC transport) after the installed `a2a-sdk` 1.1.1 turned out to be protobuf/gRPC-first with no Pydantic/Starlette convenience layer — see the callout in the module itself. | `backend/app/agents/a2a/message_envelope.py`, called from `graph.py`'s `route_application`/`compliance_check`/`update_core_banking`/`track_status` nodes |
| **Apply agentic AI to a real banking workflow (loan origination / KYC / fraud)** | The 5 preset scenarios are derived from a real, published dataset (Analytics Vidhya/Kaggle "Loan Prediction Problem Dataset") and cover the outcomes a bank's intake desk actually sees: clean approval, incomplete application, income/payroll mismatch (fraud), poor-credit high-risk review, and identity/KYC mismatch. | `backend/app/scenarios/presets.py` |
| **Extract structured data from unstructured input with an LLM** | The `extract_data` node runs a single structured-output call (Claude, `with_structured_output`) against free-form applicant text (preset or user-uploaded), producing a typed `ExtractedLoanData` model and a computed extraction-confidence score that gates the missing-documents branch. | `backend/app/agents/graph.py::extract_data` |
| **Production-minded guardrails for a public-facing/regulated system** | Per-IP rate limiting (`slowapi`), a hard in-process daily spend cap checked before any LLM call runs, upload size caps, and a GCP billing budget alert as an independent backstop — because a banking-adjacent public demo hitting a paid LLM API needs real cost/abuse controls, not just a happy path. | `backend/app/security/rate_limit.py`, `spend_guard.py`, `backend/app/api/demo.py` |
| **Give stakeholders visibility into what the agents are doing (explainability/audit trail)** | Every node transition, MCP tool call (with args + result), and A2A message is streamed live over SSE and rendered as both a live-highlighted workflow graph and a full timestamped event log — the same trace a compliance reviewer would want to see after the fact. | `backend/app/agents/events.py`, `backend/app/api/demo.py`, `frontend/components/AgentFlowGraph.tsx`, `frontend/components/EventLogPanel.tsx` |
| **Ship it — deployable, not just a local script** | Two containerized services (FastAPI backend, Next.js frontend) deployed to Cloud Run via Cloud Build, with secrets in Secret Manager and scale-to-zero cost control. | `backend/Dockerfile`, `frontend/Dockerfile`, `infra/` |

See `docs/architecture.md` for the system diagram and `docs/PLAN.md` for the
full build plan, including every deliberate trade-off (SSE vs WebSocket,
SQLite vs a managed DB, the A2A fallback, etc.) and why each was made.
