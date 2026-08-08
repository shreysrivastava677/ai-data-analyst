#!/bin/bash
set -e

PROJECT_ID=$(gcloud config get-value project)
if [ -z "$PROJECT_ID" ]; then
    echo -e "\033[31mError: No active gcloud project found. Please run 'gcloud config set project YOUR_PROJECT_ID'.\033[0m"
    exit 1
fi

RANDOM_SUFFIX=$RANDOM
BUCKET_NAME="ai-data-analyst-datasets-$RANDOM_SUFFIX"
SA_NAME="ai-data-analyst-sa"
SA_EMAIL="$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"
REGION="us-central1"

echo -e "\033[36m🚀 Starting Google Cloud Setup for AI Data Analyst in project: $PROJECT_ID\033[0m"

echo "📦 Creating Cloud Storage Bucket: $BUCKET_NAME"
gcloud storage buckets create gs://$BUCKET_NAME --location=$REGION --uniform-bucket-level-access

echo "👤 Creating Service Account: $SA_NAME"
gcloud iam service-accounts create $SA_NAME --display-name="AI Data Analyst Service Account" || true

echo "🔐 Granting permissions to Service Account"
gcloud storage buckets add-iam-policy-binding gs://$BUCKET_NAME --member="serviceAccount:$SA_EMAIL" --role="roles/storage.objectAdmin"
gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA_EMAIL" --role="roles/secretmanager.secretAccessor"

echo "🔑 Creating Secrets in Secret Manager"
SECRETS=("DATABASE_URL" "GEMINI_API_KEY" "APP_API_KEY")
for SECRET in "${SECRETS[@]}"; do
    if ! gcloud secrets describe $SECRET --project=$PROJECT_ID &>/dev/null; then
        gcloud secrets create $SECRET --replication-policy="automatic"
    fi
done

echo -e "\033[32mSetup Complete! Proceed to Step 2.\033[0m"
