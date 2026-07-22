<#
.SYNOPSIS
    Builds (via Cloud Build) and deploys both Cloud Run services.
    Repeatable - safe to re-run after any code change to roll out a new revision.

.EXAMPLE
    ./infra/deploy.ps1 -ProjectId "identifi-demo-abc123" -Region "us-central1"
#>

param(
    [Parameter(Mandatory = $true)][string]$ProjectId,
    [string]$Region = "us-central1",
    [string]$RepoName = "identifi-demo-repo",
    [string]$ServiceAccountName = "identifi-demo-runtime",
    [string]$SecretName = "openai-api-key",
    [string]$JwtSecretName = "jwt-secret",
    [string]$ModelName = "gpt-4o-mini",
    [double]$SpendCapUsdPerDay = 3.0
)

# Deliberately NOT using $ErrorActionPreference = "Stop": gcloud routinely
# writes progress/status lines to stderr even on success (this is actually
# useful output for `builds submit`/`run deploy` specifically - real-time
# build logs), and PowerShell treats any stderr line from a native command as
# a terminating error when ErrorActionPreference is "Stop". Each command that
# must succeed is checked explicitly via $LASTEXITCODE instead.

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

function Assert-Success($msg) {
    if ($LASTEXITCODE -ne 0) {
        throw "$msg (exit code $LASTEXITCODE) - see output above for details."
    }
}

$repo = "$Region-docker.pkg.dev/$ProjectId/$RepoName"
$saEmail = "$ServiceAccountName@$ProjectId.iam.gserviceaccount.com"

# --- Backend ---------------------------------------------------------------

Step "Building backend image"
gcloud builds submit backend --tag "$repo/backend" --project $ProjectId
Assert-Success "Backend image build failed"

Step "Deploying backend to Cloud Run"
# --no-cpu-throttling is required, not optional: POST /api/demo/prepare
# returns immediately and the actual LangGraph run continues in a
# fire-and-forget asyncio.Task afterward (see app/api/demo.py). Cloud Run's
# default behavior only guarantees CPU during active request handling and
# throttles it once the response is sent - that starves the background
# task right when it needs to make the OpenAI call, surfacing as a generic
# "Connection error." with no server-side traceback (the except block in
# _run_graph only emits to the SSE event bus, it doesn't log). Confirmed
# directly: first prod deploy without this flag failed exactly this way.
gcloud run deploy identifi-demo-backend `
    --image "$repo/backend" `
    --region $Region `
    --project $ProjectId `
    --allow-unauthenticated `
    --service-account $saEmail `
    --set-secrets="OPENAI_API_KEY=${SecretName}:latest,JWT_SECRET=${JwtSecretName}:latest" `
    --set-env-vars="MODEL_NAME=$ModelName,SPEND_CAP_USD_PER_DAY=$SpendCapUsdPerDay" `
    --max-instances=2 `
    --min-instances=0 `
    --memory=512Mi `
    --concurrency=10 `
    --no-cpu-throttling
Assert-Success "Backend Cloud Run deploy failed"

$backendUrl = gcloud run services describe identifi-demo-backend --region $Region --project $ProjectId --format "value(status.url)" 2>$null
Write-Host "Backend deployed: $backendUrl"

# --- Frontend ----------------------------------------------------------------
# NEXT_PUBLIC_API_BASE_URL is compile-time (inlined into the client bundle by
# Next.js), so it must be passed as a Cloud Build substitution / Docker build
# arg, not a Cloud Run runtime env var.

Step "Building frontend image (baking in NEXT_PUBLIC_API_BASE_URL=$backendUrl)"
$cloudbuildYaml = @"
steps:
  - name: gcr.io/cloud-builders/docker
    args:
      - build
      - --build-arg
      - NEXT_PUBLIC_API_BASE_URL=$backendUrl
      - -t
      - $repo/frontend
      - .
images:
  - $repo/frontend
"@
$cloudbuildPath = Join-Path $env:TEMP "identifi-demo-frontend-cloudbuild.yaml"
Set-Content -Path $cloudbuildPath -Value $cloudbuildYaml -Encoding utf8
gcloud builds submit frontend --config $cloudbuildPath --project $ProjectId
Assert-Success "Frontend image build failed"
Remove-Item $cloudbuildPath -Force

Step "Deploying frontend to Cloud Run"
gcloud run deploy identifi-demo-frontend `
    --image "$repo/frontend" `
    --region $Region `
    --project $ProjectId `
    --allow-unauthenticated `
    --max-instances=2 `
    --min-instances=0 `
    --memory=256Mi
Assert-Success "Frontend Cloud Run deploy failed"

$frontendUrl = gcloud run services describe identifi-demo-frontend --region $Region --project $ProjectId --format "value(status.url)" 2>$null

Write-Host "`nDeploy complete." -ForegroundColor Green
Write-Host "Backend:  $backendUrl"
Write-Host "Frontend: $frontendUrl"
Write-Host "`nVerify: curl $backendUrl/api/health"
