# Google Cloud deployment helpers

Run these scripts from the repository root.

## Prerequisites

- Google Cloud CLI (`gcloud`) installed and authenticated
- An active Google Cloud project
- Billing enabled for the project
- Permission to manage Cloud Run, Cloud Build, IAM, Storage, and Secret Manager

## 1. Provision supporting resources

Bash:

```bash
bash scripts/gcp/setup_gcp.sh
```

PowerShell:

```powershell
./scripts/gcp/setup_gcp.ps1
```

The setup creates the service account, dataset bucket, and Secret Manager
entries. Add values for `DATABASE_URL`, `GEMINI_API_KEY`, and `APP_API_KEY`
before deployment.

## 2. Deploy both services

Bash:

```bash
bash scripts/gcp/deploy_gcp.sh
```

PowerShell:

```powershell
./scripts/gcp/deploy_gcp.ps1
```

The deploy script builds the backend and frontend images, deploys both Cloud Run
services, and injects the configured secrets. Review the selected project and
region before running either script.
