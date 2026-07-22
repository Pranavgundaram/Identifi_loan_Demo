#!/usr/bin/env bash
# Builds (via Cloud Build) and deploys both Cloud Run services.
# Repeatable — safe to re-run after any code change to roll out a new revision.
#
# Usage: ./infra/deploy.sh <project-id> [region]

set -euo pipefail

PROJECT_ID="${1:?Usage: deploy.sh <project-id> [region]}"
REGION="${2:-us-central1}"
REPO_NAME="${REPO_NAME:-identifi-demo-repo}"
SERVICE_ACCOUNT_NAME="${SERVICE_ACCOUNT_NAME:-identifi-demo-runtime}"
SECRET_NAME="${SECRET_NAME:-openai-api-key}"
JWT_SECRET_NAME="${JWT_SECRET_NAME:-jwt-secret}"
MODEL_NAME="${MODEL_NAME:-gpt-4o-mini}"
SPEND_CAP_USD_PER_DAY="${SPEND_CAP_USD_PER_DAY:-3.0}"

REPO="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}"
SA_EMAIL="${SERVICE_ACCOUNT_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

step() { printf '\n==> %s\n' "$1"; }

# --- Backend -----------------------------------------------------------------

step "Building backend image"
gcloud builds submit backend --tag "${REPO}/backend" --project "$PROJECT_ID"

step "Deploying backend to Cloud Run"
# --no-cpu-throttling is required, not optional: POST /api/demo/prepare
# returns immediately and the actual LangGraph run continues in a
# fire-and-forget asyncio.Task afterward (see app/api/demo.py). Cloud Run's
# default behavior only guarantees CPU during active request handling and
# throttles it once the response is sent - that starves the background
# task right when it needs to make the OpenAI call, surfacing as a generic
# "Connection error." with no server-side traceback (the except block in
# _run_graph only emits to the SSE event bus, it doesn't log). Confirmed
# directly: first prod deploy without this flag failed exactly this way.
gcloud run deploy identifi-demo-backend \
    --image "${REPO}/backend" \
    --region "$REGION" \
    --project "$PROJECT_ID" \
    --allow-unauthenticated \
    --service-account "$SA_EMAIL" \
    --set-secrets="OPENAI_API_KEY=${SECRET_NAME}:latest,JWT_SECRET=${JWT_SECRET_NAME}:latest" \
    --set-env-vars="MODEL_NAME=${MODEL_NAME},SPEND_CAP_USD_PER_DAY=${SPEND_CAP_USD_PER_DAY}" \
    --max-instances=2 \
    --min-instances=0 \
    --memory=512Mi \
    --concurrency=10 \
    --no-cpu-throttling

BACKEND_URL=$(gcloud run services describe identifi-demo-backend --region "$REGION" --project "$PROJECT_ID" --format "value(status.url)")
echo "Backend deployed: ${BACKEND_URL}"

# --- Frontend ------------------------------------------------------------------
# NEXT_PUBLIC_API_BASE_URL is compile-time (inlined into the client bundle by
# Next.js), so it must be passed as a Cloud Build/Docker build arg, not a
# Cloud Run runtime env var.

step "Building frontend image (baking in NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL})"
CLOUDBUILD_YAML=$(mktemp)
trap 'rm -f "$CLOUDBUILD_YAML"' EXIT
cat > "$CLOUDBUILD_YAML" <<YAML
steps:
  - name: gcr.io/cloud-builders/docker
    args:
      - build
      - --build-arg
      - NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL}
      - -t
      - ${REPO}/frontend
      - .
images:
  - ${REPO}/frontend
YAML
gcloud builds submit frontend --config "$CLOUDBUILD_YAML" --project "$PROJECT_ID"

step "Deploying frontend to Cloud Run"
gcloud run deploy identifi-demo-frontend \
    --image "${REPO}/frontend" \
    --region "$REGION" \
    --project "$PROJECT_ID" \
    --allow-unauthenticated \
    --max-instances=2 \
    --min-instances=0 \
    --memory=256Mi

FRONTEND_URL=$(gcloud run services describe identifi-demo-frontend --region "$REGION" --project "$PROJECT_ID" --format "value(status.url)")

echo
echo "Deploy complete."
echo "Backend:  ${BACKEND_URL}"
echo "Frontend: ${FRONTEND_URL}"
echo
echo "Verify: curl ${BACKEND_URL}/api/health"
