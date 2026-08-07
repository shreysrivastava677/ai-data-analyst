$ErrorActionPreference = "Stop"

$PROJECT_ID = gcloud config get-value project
if (-not $PROJECT_ID) {
    Write-Host 'Error: No active gcloud project found.' -ForegroundColor Red
    exit 1
}

$RANDOM_SUFFIX = Get-Random -Maximum 99999
$BUCKET_NAME = "ai-data-analyst-datasets-$RANDOM_SUFFIX"
$SA_NAME = "ai-data-analyst-sa"
$SA_EMAIL = "$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"
$REGION = "us-central1"

gcloud storage buckets create gs://$BUCKET_NAME --location=$REGION --uniform-bucket-level-access
gcloud iam service-accounts create $SA_NAME --display-name="AI Data Analyst Service Account"
gcloud storage buckets add-iam-policy-binding gs://$BUCKET_NAME --member="serviceAccount:$SA_EMAIL" --role="roles/storage.objectAdmin"
gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA_EMAIL" --role="roles/secretmanager.secretAccessor"

$SECRETS = @("DATABASE_URL", "GEMINI_API_KEY", "APP_API_KEY")
foreach ($SECRET in $SECRETS) {
    $exists = gcloud secrets describe $SECRET --project=$PROJECT_ID 2>&1 | Out-Null
    if (-not $exists) {
        gcloud secrets create $SECRET --replication-policy="automatic"
    }
}

Write-Host 'Setup Complete! Proceed to Step 2.' -ForegroundColor Green
