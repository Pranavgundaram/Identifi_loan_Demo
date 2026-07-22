# Identifi Document Agent Demo

A live, interactive demo of a multi-agent loan-origination workflow — built to demonstrate the exact stack and use case described in a banking-sector agentic AI job description:

- **LangChain / LangGraph** — the top-level state machine orchestrating a multi-step loan application workflow
- **CrewAI** — role-based agent crews collaborating inside specific workflow steps (extraction, compliance, routing, core-banking updates)
- **MCP (Model Context Protocol)** — a real MCP server exposing mocked banking-system tools (customer lookup, KYC/AML verification, income consistency checks, core banking writes, document status tracking)
- **A2A (Agent-to-Agent) communication** — two independent agent services talking to the orchestrator over the real Agent2Agent protocol

## The scenario

A loan application comes in (as a preset sample or free-form upload). The pipeline:

1. Extracts key applicant/loan data from raw text using an LLM
2. Routes it to the appropriate team (consumer lending, mortgage underwriting, fraud review, high-risk review)
3. Runs a compliance check (KYC/AML, income verification, fraud scoring) via an A2A-connected agent crew
4. Updates a mock core banking system
5. Tracks document status throughout, streamed live to the browser

Visitors watch the whole thing execute in real time: a live graph of which agent/step is active, plus a full event log of every MCP tool call and A2A message exchanged.

## Status

Feature-complete locally: the full LangGraph + CrewAI + MCP pipeline, FastAPI + SSE backend, and Next.js frontend all run end to end. Not yet deployed to GCP. See [`docs/PLAN.md`](docs/PLAN.md) for the full build plan, [`docs/architecture.md`](docs/architecture.md) for the system + workflow diagrams, and [`docs/jd-mapping.md`](docs/jd-mapping.md) for how each feature maps to the source job description.

## Repo layout

- `backend/` — FastAPI + LangGraph + CrewAI + MCP server + A2A-shaped messaging (Python)
- `frontend/` — Next.js live demo UI (TypeScript/React)
- `infra/` — GCP setup + deploy scripts (`setup_gcp.ps1`, `deploy.ps1`/`deploy.sh`)
- `docs/` — architecture, plan, JD-mapping, screenshots

## Running locally

**Backend:**

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate   # Windows; use .venv/bin/activate on macOS/Linux
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # fill in OPENAI_API_KEY
uvicorn app.main:app --reload
```

Sanity-check the agent pipeline directly (no web layer, real API calls):

```bash
python -m scripts.run_pipeline_cli --all
```

Run the test suite (unit + graph-shape tests need no API key; the e2e scenario tests do and are skipped without one):

```bash
pytest
```

**Frontend:**

```bash
cd frontend
npm install
cp .env.example .env.local   # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
npm run dev
```

## Deploying

See [`infra/README.md`](infra/README.md) for one-time GCP setup and the
repeatable build/deploy scripts.

## Data source

The 5 preset demo scenarios are derived from the public Kaggle "Loan Prediction Problem Dataset" (real applicant attributes + Faker-synthesized names, since the dataset has no PII). See `docs/PLAN.md` Section B for details. The raw dataset is not redistributed in this repo.
