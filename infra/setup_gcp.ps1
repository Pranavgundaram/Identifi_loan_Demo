<#
.SYNOPSIS
    One-time GCP project setup for the Identifi Document Agent Demo.
    Idempotent - safe to re-run if a step fails partway through.

.DESCRIPTION
    Creates the GCP project (if it doesn't exist), links billing, enables the
    required APIs, creates the Artifact Registry Docker repo, stores the
    OpenAI API key and a JWT signing secret in Secret Manager, creates a
    runtime service account with access to both secrets, and sets up a
    billing budget alert.

    Run this yourself, interactively, from a terminal where you can complete
    the `gcloud auth login` browser flow. See infra/README.md.

.EXAMPLE
    ./infra/setup_gcp.ps1 -ProjectId "identifi-demo-abc123" -BillingAccountId "012345-ABCDEF-678901"
#>

param(
    [Parameter(Mandatory = $true)][string]$ProjectId,
    [Parameter(Mandatory = $true)][string]$BillingAccountId,
    [string]$Region = "us-central1",
    [string]$RepoName = "identifi-demo-repo",
    [string]$ServiceAccountName = "identifi-demo-runtime",
    [string]$SecretName = "openai-api-key",
    [string]$JwtSecretName = "jwt-secret",
    [double]$BudgetAmountUsd = 10.0,
    [string]$OpenAiApiKey = ""
)

# Deliberately NOT using $ErrorActionPreference = "Stop" here: gcloud (a
# Python-backed native command on Windows) routinely writes harmless
# informational/progress lines to stderr even on success, and PowerShell
# treats any stderr line from a native command as a terminating error when
# ErrorActionPreference is "Stop" - that would abort this script on
# perfectly normal output. Instead, each command that must succeed is
# checked explicitly via $LASTEXITCODE below.

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

function Assert-Success($msg) {
    if ($LASTEXITCODE -ne 0) {
        throw "$msg (exit code $LASTEXITCODE) - see output above for details."
    }
}

# Piping a string directly to a native command's stdin (`$value | gcloud
# secrets create ... --data-file=-`) appends a trailing newline in
# PowerShell - that corrupts the secret (e.g. an API key stored as
# "sk-...\r\n" produces an invalid HTTP header value downstream, since a raw
# CR/LF inside a header value is illegal and gets rejected). Writing to a
# temp file with WriteAllText (no implicit newline) and using --data-file=
# with a real path avoids this entirely. Confirmed this bug firsthand: the
# very first deploy failed with `httpcore.LocalProtocolError: Illegal header
# value` traced back to exactly this.
function New-SecretVersionFromString($secretName, $projectId, [string]$value) {
    $trimmed = $value.Trim()
    $tempFile = [System.IO.Path]::GetTempFileName()
    try {
        [System.IO.File]::WriteAllText($tempFile, $trimmed, [System.Text.Encoding]::ASCII)
        gcloud secrets create $secretName --data-file=$tempFile --project $projectId 2>$null
        Assert-Success "Failed to create secret $secretName"
    } finally {
        Remove-Item $tempFile -Force -ErrorAction SilentlyContinue
    }
}

Step "Checking gcloud auth"
$account = (gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>$null)
if (-not $account) {
    Write-Host "No active gcloud auth session - launching browser login..."
    gcloud auth login
    Assert-Success "gcloud auth login failed"
}

Step "Creating project $ProjectId (skips if it already exists)"
$existing = gcloud projects list --filter="projectId=$ProjectId" --format="value(projectId)" 2>$null
if (-not $existing) {
    gcloud projects create $ProjectId
    Assert-Success "Failed to create project $ProjectId"
} else {
    Write-Host "Project already exists, skipping creation."
}
gcloud config set project $ProjectId 2>$null
Assert-Success "Failed to set active project to $ProjectId"

Step "Linking billing account $BillingAccountId"
gcloud billing projects link $ProjectId --billing-account=$BillingAccountId 2>$null
Assert-Success "Failed to link billing account $BillingAccountId to $ProjectId"

Step "Enabling required APIs"
gcloud services enable `
    run.googleapis.com `
    artifactregistry.googleapis.com `
    cloudbuild.googleapis.com `
    secretmanager.googleapis.com `
    billingbudgets.googleapis.com `
    --project $ProjectId 2>$null
Assert-Success "Failed to enable required APIs"

Step "Creating Artifact Registry repo '$RepoName' in $Region (skips if it already exists)"
$repoExists = gcloud artifacts repositories list --location=$Region --filter="name~$RepoName" --format="value(name)" --project $ProjectId 2>$null
if (-not $repoExists) {
    gcloud artifacts repositories create $RepoName --repository-format=docker --location=$Region --project $ProjectId 2>$null
    Assert-Success "Failed to create Artifact Registry repo $RepoName"
} else {
    Write-Host "Artifact Registry repo already exists, skipping creation."
}

Step "Storing the OpenAI API key in Secret Manager"
$secretExists = gcloud secrets list --filter="name~$SecretName" --format="value(name)" --project $ProjectId 2>$null
if ($secretExists) {
    Write-Host "Secret '$SecretName' already exists. Skipping creation."
    Write-Host "To rotate the key: (Set-Content -Path key.txt -Value 'sk-...' -NoNewline);"
    Write-Host "  gcloud secrets versions add $SecretName --data-file=key.txt; Remove-Item key.txt"
    Write-Host "(-NoNewline matters - piping a string straight to --data-file=- appends one,"
    Write-Host "which silently corrupts the key. This bit us on the first real deploy.)"
} else {
    if (-not $OpenAiApiKey) {
        $secureKey = Read-Host -Prompt "Paste your OpenAI API key (input hidden)" -AsSecureString
        $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
        $OpenAiApiKey = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
    if (-not $OpenAiApiKey) {
        throw "No OpenAI API key provided - pass -OpenAiApiKey or paste one at the prompt."
    }
    New-SecretVersionFromString -secretName $SecretName -projectId $ProjectId -value $OpenAiApiKey
    $OpenAiApiKey = $null
}

Step "Storing a generated JWT signing secret in Secret Manager"
# Signs login session tokens (backend/app/security/auth.py). Generated here
# rather than prompted for, since it's not a credential you already have —
# it just needs to be a long random value that stays stable across restarts
# and Cloud Run cold starts (min-instances=0 means every scale-to-zero event
# would otherwise mint a fresh one and log every user out).
$jwtSecretExists = gcloud secrets list --filter="name~$JwtSecretName" --format="value(name)" --project $ProjectId 2>$null
if ($jwtSecretExists) {
    Write-Host "Secret '$JwtSecretName' already exists. Skipping creation."
} else {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $generatedJwtSecret = [Convert]::ToBase64String($bytes)
    New-SecretVersionFromString -secretName $JwtSecretName -projectId $ProjectId -value $generatedJwtSecret
    $generatedJwtSecret = $null
}

Step "Creating runtime service account '$ServiceAccountName' (skips if it already exists)"
$saEmail = "$ServiceAccountName@$ProjectId.iam.gserviceaccount.com"
$saExists = gcloud iam service-accounts list --filter="email=$saEmail" --format="value(email)" --project $ProjectId 2>$null
if (-not $saExists) {
    gcloud iam service-accounts create $ServiceAccountName --project $ProjectId 2>$null
    Assert-Success "Failed to create service account $ServiceAccountName"
} else {
    Write-Host "Service account already exists, skipping creation."
}

Step "Granting secretAccessor on '$SecretName' and '$JwtSecretName' to $saEmail"
gcloud secrets add-iam-policy-binding $SecretName `
    --member="serviceAccount:$saEmail" `
    --role="roles/secretmanager.secretAccessor" `
    --project $ProjectId 2>$null
Assert-Success "Failed to grant secretAccessor on $SecretName"
gcloud secrets add-iam-policy-binding $JwtSecretName `
    --member="serviceAccount:$saEmail" `
    --role="roles/secretmanager.secretAccessor" `
    --project $ProjectId 2>$null
Assert-Success "Failed to grant secretAccessor on $JwtSecretName"

Step "Creating billing budget alert (notification-only - does not cap spend)"
gcloud billing budgets create `
    --billing-account=$BillingAccountId `
    --display-name="identifi-demo-budget" `
    --budget-amount="${BudgetAmountUsd}USD" `
    --threshold-rule=percent=0.5 `
    --threshold-rule=percent=0.9 `
    --threshold-rule=percent=1.0 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Budget creation failed or already exists - set it up manually in the Console if needed: https://console.cloud.google.com/billing/budgets" -ForegroundColor Yellow
}

Write-Host "`nSetup complete." -ForegroundColor Green
Write-Host "Project:            $ProjectId"
Write-Host "Region:             $Region"
Write-Host "Artifact Registry:  $Region-docker.pkg.dev/$ProjectId/$RepoName"
Write-Host "Runtime service acct: $saEmail"
Write-Host "`nNext: ./infra/deploy.ps1 -ProjectId $ProjectId -Region $Region"
