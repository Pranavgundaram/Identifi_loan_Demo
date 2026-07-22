# Identifi Document Agent Demo

A live, interactive demo of a multi-agent loan-origination workflow — built to demonstrate
**LangGraph + CrewAI + MCP** working together as one real system, not three disconnected
tech-demo snippets. A loan application (a preset sample, or free-form text you write yourself)
flows through extraction → routing → compliance → core-banking update → status tracking, with
every step, every tool call, and every inter-agent message streamed live to the browser.

**🔗 Live demo:** https://identifi-demo-frontend-tondoju53q-uc.a.run.app
*(sign up with any email/password — it's a real, if minimal, login system)*

---

## What's actually in here

- **LangGraph** — the top-level state machine orchestrating the whole workflow (9 nodes, 3
  conditional branch points, all converging through a shared status-tracking step).
- **CrewAI** — 6 role-based agents across 3 crews doing the actual reasoning inside individual
  LangGraph nodes: a routing specialist, a 3-agent compliance crew (KYC analyst, income
  verification analyst, compliance lead), a core-banking-update agent, and a status-tracking
  agent.
- **MCP (Model Context Protocol)** — a real `FastMCP` server exposing 7 mocked banking tools
  over stdio (customer lookup, KYC/AML verification, income consistency checks, fraud scoring,
  core-banking writes, document status tracking) — a genuine process boundary and protocol, not
  mocked-out function calls dressed up as tools.
- **A2A-shaped messaging** — every crew hop is logged as a structured message envelope matching
  the shape a real Agent2Agent JSON-RPC hop would carry (sender, receiver, task_id, payload),
  visible live in the trace UI. **Worth being upfront about:** this is an in-process function
  call producing that same shape, not a real A2A network transport — the installed `a2a-sdk`
  turned out to be protobuf/gRPC-first with no easy fit for this project's shape, so this is a
  documented, deliberate fallback (see `docs/PLAN.md` Section B), not an oversight.
- **Real auth** — JWT + bcrypt login gating the whole app, not just the API.
- **A reviewer-in-the-loop** — applications that land on manual review can be approved directly
  from the UI, which runs the same core-banking write step the automated `pass` path would.

## The scenario

A loan application comes in — pick one of 5 presets (each loaded into an editable box first, so
you see and can change every detail before anything runs) or write your own from scratch:

1. An LLM extracts structured applicant/loan data from the raw text.
2. A routing agent decides the target team (consumer lending, mortgage underwriting, fraud
   review, or high-risk review).
3. A 3-agent compliance crew runs KYC/AML verification, income consistency checks, and fraud
   scoring, synthesized into pass / fail / manual-review — with a plain-English reason shown for
   every outcome, not just a bare status badge.
4. An approved loan gets written into the mock core-banking system.
5. Every step is tracked and streamed live: which node is active, every MCP tool call and
   result, every inter-agent message.

## Status

Fully working end-to-end and **deployed** — two Cloud Run services (backend + frontend), real
signup/login, the full LangGraph + CrewAI + MCP pipeline running against real OpenAI calls in
production. See [`docs/TECHNICAL_OVERVIEW.md`](docs/TECHNICAL_OVERVIEW.md) for a complete
technical write-up (architecture, every agent's role, exactly how MCP tool calling is wired,
what does and doesn't exist), [`docs/PLAN.md`](docs/PLAN.md) for the original design rationale,
and [`docs/jd-mapping.md`](docs/jd-mapping.md) for how each feature maps to the source job
description this was built to demonstrate.

**Known limitations, worth knowing rather than discovering:**
- Compliance verdicts are occasionally non-deterministic on borderline inputs — the decision
  rule lives in prompt text by design, not code, so the same input can very occasionally get a
  different verdict on a rerun.
- Cloud Run containers don't have persistent local disk across deployments — login accounts
  survive a container *restart* but not a full *redeploy* (a new revision is a fresh container).
  Fine for a demo; would need a managed database to persist accounts long-term.

## Repo layout

- `backend/` — FastAPI + LangGraph + CrewAI + MCP server + A2A-shaped messaging (Python 3.13)
- `frontend/` — Next.js 15 / React 19 live demo UI (TypeScript)
- `infra/` — GCP setup + deploy scripts (`setup_gcp.ps1`, `deploy.ps1`/`deploy.sh`)
- `docs/` — technical overview, architecture, build plan, JD-mapping

## Running locally

**Backend:**

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate   # Windows; use .venv/bin/activate on macOS/Linux
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # fill in OPENAI_API_KEY, set a real JWT_SECRET
uvicorn app.main:app --reload
```

Sanity-check the agent pipeline directly (no web layer, real API calls):

```bash
python -m scripts.run_pipeline_cli --all
```

Run the test suite (unit + graph-shape tests need no API key; the e2e scenario tests do and are
skipped without one):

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

See [`infra/README.md`](infra/README.md) for one-time GCP setup and the repeatable build/deploy
scripts — includes a few hard-won gotchas (Cloud Run's reserved `/healthz` path, CPU throttling
on background tasks, and a PowerShell pipe-to-stdin quirk that silently corrupts secrets) worth
reading before your own first deploy.

## Data source

The 5 preset demo scenarios are derived from the public Kaggle "Loan Prediction Problem Dataset"
(real applicant attributes + Faker-synthesized names, since the dataset has no PII). See
`docs/PLAN.md` Section B for details. The raw dataset is not redistributed in this repo.
