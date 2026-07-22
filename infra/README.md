# GCP deployment

Two stateless Cloud Run services (`identifi-demo-backend`, `identifi-demo-frontend`),
built via Cloud Build (no local Docker required), images in Artifact Registry,
the OpenAI API key and JWT signing secret both in Secret Manager. See
`docs/PLAN.md` Section F for the general rationale (written during an earlier
Anthropic-based plan — the project since switched to OpenAI; this file
reflects what's actually deployed).

## 0. Prerequisites

- A Google Cloud account with billing enabled.
- The `gcloud` CLI installed and authenticated (`gcloud init`).
- An OpenAI API key (platform.openai.com -> API Keys), with a project/org
  spend limit set there too — a second, independent cap beyond this
  project's own `SPEND_CAP_USD_PER_DAY`.

## 1. One-time project setup

Run interactively — needs your GCP login and billing account id:

```powershell
./infra/setup_gcp.ps1 -ProjectId "identifi-document-agent-demo-<uid>" `
    -BillingAccountId "<YOUR_BILLING_ACCOUNT_ID>" `
    -Region "us-central1"
```

This is the PowerShell equivalent of the ordered `gcloud` commands in
`docs/PLAN.md` Section F:

1. Create the project, link billing.
2. Enable required APIs (Cloud Run, Artifact Registry, Cloud Build, Secret
   Manager, Billing Budgets).
3. Create the Artifact Registry Docker repo.
4. Prompt you to paste the OpenAI API key and store it in Secret Manager
   (never written to disk or shell history).
5. Generate a random JWT signing secret (`backend/app/security/auth.py`) and
   store it in Secret Manager too — this one isn't prompted for, since it's
   not a credential you already have, just a long random value. It has to be
   set explicitly rather than left to the app's built-in fallback, because
   Cloud Run's `--min-instances=0` means every scale-to-zero cold start would
   otherwise mint a fresh random secret and silently log every logged-in user
   out.
6. Create the `identifi-demo-runtime` service account and grant it
   `secretmanager.secretAccessor` on both secrets.
7. Create a billing budget alert (50/90/100% email notifications —
   notification-only, does **not** cap spend by itself).

It is idempotent — safe to re-run if a step fails partway through.

## 2. Build and deploy

```powershell
./infra/deploy.ps1 -ProjectId "identifi-document-agent-demo-<uid>" -Region "us-central1"
```

or from Git Bash / WSL:

```bash
./infra/deploy.sh identifi-document-agent-demo-<uid> us-central1
```

Both scripts:

1. `gcloud builds submit backend  --tag <repo>/backend`
2. `gcloud builds submit frontend --tag <repo>/frontend --substitutions=_NEXT_PUBLIC_API_BASE_URL=<backend-url>`
   (backend is deployed first so its URL can be baked into the frontend's
   Next.js build — `NEXT_PUBLIC_*` vars are compile-time, not runtime).
3. `gcloud run deploy` for both services, with `--max-instances=2 --min-instances=0`
   (see `docs/PLAN.md` Section E for why these caps matter for a public demo).
4. Print both service URLs.

## 3. Verify

```bash
curl https://<backend-url>/api/health
```

Note: don't use `/healthz` — Cloud Run's Google Front End treats that exact
path as reserved/special and returns its own 404 before the request ever
reaches the container, regardless of what your app defines. Confirmed
directly: `/`, `/foo`, and every other undefined path correctly return this
app's own FastAPI 404 response, but `/healthz` specifically returns Google's
generic HTML error page instead.

Open the frontend URL, run one preset scenario end-to-end, and confirm no
errors while tailing backend logs:

```bash
gcloud run services logs tail identifi-demo-backend --region us-central1
```

## 4. Cost controls already wired in

- Cloud Run `--max-instances=2 --min-instances=0` on both services.
- Per-IP rate limiting (`slowapi`, `backend/app/security/rate_limit.py`) on
  `/api/demo/prepare` — `RATE_LIMIT_PER_HOUR`/`RATE_LIMIT_PER_DAY` env vars,
  default 30/hour, 100/day (tighten these before a public deploy).
- Separate, tighter per-IP rate limit on `/api/auth/login` and
  `/api/auth/signup` (`AUTH_RATE_LIMIT_PER_MINUTE`, default 10/minute) —
  these are the credential-guessing surface, not cost-relevant but still a
  brute-force guard.
- In-process daily spend cap (`backend/app/security/spend_guard.py`),
  `SPEND_CAP_USD_PER_DAY` env var, default `$3`. **Known gap in the Cloud Run
  context specifically**: the counter is persisted to a JSON file on the
  container's local disk, which is per-instance and ephemeral — with
  `--max-instances=2`, two concurrent instances each track spend
  independently rather than sharing one cap, and any scale-to-zero-then-up
  cycle (`--min-instances=0`) resets that instance's counter to zero. This
  cap works as designed for a single long-lived local process; in Cloud Run
  it's a soft, best-effort layer, not a hard global ceiling — the GCP billing
  budget alert and OpenAI's own spend limit below are the layers that
  actually hold regardless of instance count.
- GCP billing budget alert (notification-only — see step 1.7 above).
- OpenAI platform spend limit (set manually, see Prerequisites).

None of these replace the others — they're independent, defense-in-depth
layers, since any single one being misconfigured or buggy shouldn't be the
only thing standing between this public demo and an unbounded bill.

## 5. Redeploying after code changes

Just re-run `infra/deploy.ps1` / `deploy.sh` — Cloud Build re-builds the
image, `gcloud run deploy` rolls out a new revision with zero downtime
(previous revision keeps serving until the new one is healthy).

## 6. Optional stretch items (not required for the base 2-service deploy)

- Custom domain: `gcloud run domain-mappings create --service=identifi-demo-frontend --domain=<yourdomain>`
  after verifying ownership in Search Console.
- Docker Desktop + WSL2, to `docker build`/`docker run` both images locally
  before pushing — not required since Cloud Build builds from source with no
  local daemon.
- Splitting the MCP server into its own Cloud Run service (streamable-HTTP
  transport instead of the current stdio subprocess) for a 3-service
  architecture diagram.
