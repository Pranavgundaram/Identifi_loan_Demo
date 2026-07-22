# Architecture

## System components

```mermaid
flowchart LR
    subgraph Browser
        UI["Next.js frontend<br/>ScenarioPicker / UploadForm / AgentFlowGraph / EventLogPanel"]
    end

    subgraph Backend["FastAPI backend (Cloud Run service 1)"]
        API["/api/demo/prepare (POST)<br/>/api/demo/run/{id}/stream (SSE)"]
        Guard["rate_limit.py + spend_guard.py"]
        Bus["EventBus (asyncio.Queue per run_id)"]
        Graph["LangGraph StateGraph<br/>agents/graph.py"]
        Crews["CrewAI crews<br/>routing / compliance / core-banking"]
        MCPClient["MCP client wiring<br/>langchain-mcp-adapters"]
    end

    subgraph MCP["MCP server (stdio subprocess)"]
        Tools["FastMCP tools:<br/>lookup_customer_profile, verify_identity,<br/>check_income_consistency, fraud_score,<br/>core_banking_create_or_update_loan_account,<br/>update_document_status, get_document_status"]
    end

    DB[("mock_bank.db (SQLite)<br/>customers, accounts, loan_accounts,<br/>document_status_events, mock KYC/payroll seeds")]

    Anthropic["Anthropic API<br/>claude-sonnet-5"]

    UI -- "POST prepare / EventSource stream" --> API
    API --> Guard
    API --> Bus
    API --> Graph
    Graph --> Crews
    Graph -- "extract_data (structured output)" --> Anthropic
    Crews -- "LLM reasoning per agent" --> Anthropic
    Crews --> MCPClient
    MCPClient <-- "stdio" --> Tools
    Tools --> DB
    Graph -. "node_start/node_end/mcp_tool_call/a2a_message/done events" .-> Bus
    Bus -. "SSE frames" .-> UI
```

Two Cloud Run services in production: the FastAPI backend above, and a
separate static/SSR Next.js frontend service that talks to it over HTTPS
(`NEXT_PUBLIC_API_BASE_URL`). The MCP server runs as a stdio subprocess
inside the backend container — not a third service — per the 2-container
deployment target (see `docs/PLAN.md` decision #3).

## Loan-application workflow (LangGraph)

9 processing nodes + 3 conditional branch points, all converging through
`track_status` -> `finalize`:

```mermaid
flowchart TD
    START((start)) --> intake
    intake --> extract_data
    extract_data -->|confidence >= 0.65| route_application
    extract_data -->|confidence < 0.65| missing_documents
    route_application --> compliance_check
    compliance_check -->|pass| update_core_banking
    compliance_check -->|fail| reject
    compliance_check -->|manual_review| manual_review_queue
    update_core_banking --> track_status
    missing_documents --> track_status
    reject --> track_status
    manual_review_queue --> track_status
    track_status --> finalize
    finalize --> END((end))
```

| Node | Framework | What it does |
|---|---|---|
| `intake` | plain Python + MCP | Normalizes raw input, writes the first status-history event |
| `extract_data` | single LLM call (Claude, structured output) | Extracts applicant/loan fields; computes extraction confidence |
| `route_application` | CrewAI (1 agent) + MCP | Decides target team (consumer lending / mortgage / fraud review / high-risk review); looks up existing-customer profile |
| `compliance_check` | CrewAI (3 agents) + MCP | KYC/AML verification, income consistency, fraud scoring -> single verdict |
| `update_core_banking` | CrewAI (1 agent) + MCP | Writes the approved loan into the mock core-banking system |
| `missing_documents` / `reject` / `manual_review_queue` | plain Python | Terminal branches, set `final_status` |
| `track_status` | CrewAI (1 agent) + MCP | Records the final status-history event (every path funnels through here) |
| `finalize` | plain Python | Emits the `done` SSE event with the run summary |

This topology is enforced by `backend/tests/test_graph_shape.py`, which
fails the build if the graph's actual nodes/edges drift from this diagram.

## Streaming / trace design

`POST /api/demo/prepare` creates a `run_id`, starts the graph as a
background `asyncio.Task` immediately, and returns the `run_id` without
waiting for a client to connect. `GET /api/demo/run/{run_id}/stream` opens
an SSE connection and drains that run's `EventBus` queue in arrival order —
events are buffered, never dropped, so a client connecting a few hundred ms
late still sees `run_started` and everything after it. Every event carries
`{type, run_id, node, timestamp, payload}`; `type` is one of `run_started`,
`node_start`, `node_end`, `done`, `error`. MCP tool calls and A2A message
envelopes are embedded in each node's `node_end` payload rather than emitted
as separate event types, so the trace UI can show a tool call or an agent
hop in the context of the node that produced it.

See `docs/PLAN.md` for the full rationale behind every architectural choice
(SSE vs WebSocket, SQLite vs a managed DB, the A2A fallback, cost controls).
