$ErrorActionPreference = "Stop"

# Configuration
$PROJECT_ID = gcloud config get-value project
if (-not $PROJECT_ID) {
    Write-Host "Error: No active gcloud project found. Please run 'gcloud init' or 'gcloud config set project YOUR_PROJECT_ID'." -ForegroundColor Red
    exit 1
}

$REGION = "us-central1"
$SA_NAME = "ai-data-analyst-sa"
$SA_EMAIL = "$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"

Write-Host "🚀 Starting Cloud Run Deployment for AI Data Analyst in project: $PROJECT_ID" -ForegroundColor Cyan

# 1. Enable Required APIs
Write-Host "`n🔧 Enabling required APIs (Cloud Build, Cloud Run, Artifact Registry)"
gcloud services enable cloudbuild.googleapis.com run.googleapis.com artifactregistry.googleapis.com

# 2. Get DATASET_BUCKET from setup (Finding the bucket starting with ai-data-analyst-datasets)
$BUCKET_NAME = gcloud storage ls --project=$PROJECT_ID | Select-String "ai-data-analyst-datasets" | Select-Object -First 1
if (-not $BUCKET_NAME) {
    Write-Host "Error: Could not find the dataset bucket. Did you run setup_gcp.ps1?" -ForegroundColor Red
    exit 1
}
$BUCKET_NAME = $BUCKET_NAME.ToString().Trim("gs://").Trim("/")
Write-Host "Using DATASET_BUCKET: $BUCKET_NAME"

# 3. Build and Deploy Backend
Write-Host "`n📦 Building and Deploying Backend to Cloud Run"
$BACKEND_IMAGE = "gcr.io/$PROJECT_ID/ai-data-analyst-backend"
gcloud builds submit ./backend --tag $BACKEND_IMAGE

gcloud run deploy ai-data-analyst-backend `
    --image $BACKEND_IMAGE `
    --region $REGION `
    --platform managed `
    --allow-unauthenticated `
    --service-account $SA_EMAIL `
    --set-env-vars="DATASET_BUCKET=$BUCKET_NAME" `
    --set-secrets="DATABASE_URL=DATABASE_URL:latest,GEMINI_API_KEY=GEMINI_API_KEY:latest,APP_API_KEY=APP_API_KEY:latest"

# Get Backend URL
$BACKEND_URL = gcloud run services describe ai-data-analyst-backend --platform managed --region $REGION --format="value(status.url)"
Write-Host "✅ Backend deployed successfully at: $BACKEND_URL" -ForegroundColor Green

# 4. Build and Deploy Frontend
Write-Host "`n📦 Building and Deploying Frontend to Cloud Run"
$FRONTEND_IMAGE = "gcr.io/$PROJECT_ID/ai-data-analyst-frontend"
gcloud builds submit ./frontend --tag $FRONTEND_IMAGE

gcloud run deploy ai-data-analyst-frontend `
    --image $FRONTEND_IMAGE `
    --region $REGION `
    --platform managed `
    --allow-unauthenticated `
    --service-account $SA_EMAIL `
    --set-env-vars="BACKEND_URL=$BACKEND_URL" `
    --set-secrets="APP_API_KEY=APP_API_KEY:latest"

# Get Frontend URL
$FRONTEND_URL = gcloud run services describe ai-data-analyst-frontend --platform managed --region $REGION --format="value(status.url)"
Write-Host "✅ Frontend deployed successfully at: $FRONTEND_URL" -ForegroundColor Green

Write-Host "`n🎉 Deployment Complete!" -ForegroundColor Green
Write-Host "You can access your AI Data Analyst here: $FRONTEND_URL"
