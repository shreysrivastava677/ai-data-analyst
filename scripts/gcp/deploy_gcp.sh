#!/bin/bash
set -e

PROJECT_ID=$(gcloud config get-value project)
if [ -z "$PROJECT_ID" ]; then
    echo -e "\033[31mError: No active gcloud project found.\033[0m"
    exit 1
fi

REGION="us-central1"
SA_NAME="ai-data-analyst-sa"
SA_EMAIL="$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"

echo -e "\033[36m🚀 Starting Cloud Run Deployment for AI Data Analyst in project: $PROJECT_ID\033[0m"

echo "🔧 Enabling required APIs..."
gcloud services enable cloudbuild.googleapis.com run.googleapis.com artifactregistry.googleapis.com

# Find bucket
BUCKET_NAME=$(gcloud storage ls --project=$PROJECT_ID | grep "ai-data-analyst-datasets" | head -n 1 | sed 's/gs:\/\///g' | sed 's/\///g')
if [ -z "$BUCKET_NAME" ]; then
    echo -e "\033[31mError: Could not find the dataset bucket. Did you run setup_gcp.sh?\033[0m"
    exit 1
fi
echo "Using DATASET_BUCKET: $BUCKET_NAME"

echo "📦 Building and Deploying Backend to Cloud Run..."
BACKEND_IMAGE="gcr.io/$PROJECT_ID/ai-data-analyst-backend"
gcloud builds submit ./backend --tag $BACKEND_IMAGE

gcloud run deploy ai-data-analyst-backend \
    --image $BACKEND_IMAGE \
    --region $REGION \
    --platform managed \
    --allow-unauthenticated \
    --service-account $SA_EMAIL \
    --set-env-vars="DATASET_BUCKET=$BUCKET_NAME" \
    --set-secrets="DATABASE_URL=DATABASE_URL:latest,GEMINI_API_KEY=GEMINI_API_KEY:latest,APP_API_KEY=APP_API_KEY:latest"

BACKEND_URL=$(gcloud run services describe ai-data-analyst-backend --platform managed --region $REGION --format="value(status.url)")
echo -e "\033[32m✅ Backend deployed successfully at: $BACKEND_URL\033[0m"

echo "📦 Building and Deploying Frontend to Cloud Run..."
FRONTEND_IMAGE="gcr.io/$PROJECT_ID/ai-data-analyst-frontend"
gcloud builds submit ./frontend --tag $FRONTEND_IMAGE

gcloud run deploy ai-data-analyst-frontend \
    --image $FRONTEND_IMAGE \
    --region $REGION \
    --platform managed \
    --allow-unauthenticated \
    --service-account $SA_EMAIL \
    --set-env-vars="BACKEND_URL=$BACKEND_URL" \
    --set-secrets="APP_API_KEY=APP_API_KEY:latest"

FRONTEND_URL=$(gcloud run services describe ai-data-analyst-frontend --platform managed --region $REGION --format="value(status.url)")
echo -e "\033[32m✅ Frontend deployed successfully at: $FRONTEND_URL\033[0m"
