#!/usr/bin/env bash
# One-time Google Cloud setup for data-quality-recon. Run on your Mac after:
#   brew install --cask google-cloud-sdk && gcloud auth login
# Usage: PROJECT_ID=your-project-id bash scripts/setup-gcp.sh
set -euo pipefail

: "${PROJECT_ID:?Set PROJECT_ID first, e.g. PROJECT_ID=dq-recon-123456}"
GH_OWNER="DeCarlostp"
GH_REPO="$GH_OWNER/data-quality-recon"
REGION="australia-southeast1"

gcloud config set project "$PROJECT_ID"
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')

echo "1/5 Enabling APIs"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
  iamcredentials.googleapis.com sts.googleapis.com

echo "2/5 Docker image registry in Sydney"
gcloud artifacts repositories create portfolio --repository-format=docker \
  --location="$REGION" --description="Portfolio app images" || true

echo "3/5 Service accounts (least privilege)"
# The app itself runs as dq-runtime, which has NO roles: it needs no Google APIs.
gcloud iam service-accounts create dq-runtime --display-name="data-quality-recon runtime" || true
# GitHub Actions deploys as github-deployer.
gcloud iam service-accounts create github-deployer --display-name="GitHub Actions deployer" || true
RUNTIME_SA="dq-runtime@$PROJECT_ID.iam.gserviceaccount.com"
DEPLOY_SA="github-deployer@$PROJECT_ID.iam.gserviceaccount.com"

for ROLE in roles/run.admin roles/artifactregistry.writer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:$DEPLOY_SA" --role="$ROLE" --condition=None --quiet >/dev/null
done
# Deployer may only "act as" the runtime account, not any account in the project.
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
  --member="serviceAccount:$DEPLOY_SA" --role=roles/iam.serviceAccountUser --quiet >/dev/null

echo "4/5 Workload Identity Federation (GitHub -> Google, no keys)"
gcloud iam workload-identity-pools create github --location=global \
  --display-name="GitHub Actions" || true
gcloud iam workload-identity-pools providers create-oidc github-oidc \
  --location=global --workload-identity-pool=github \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.repository_owner=assertion.repository_owner" \
  --attribute-condition="assertion.repository_owner=='$GH_OWNER'" || true
# Only THIS repo may use the deployer account.
gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$GH_REPO" \
  --quiet >/dev/null

echo "5/5 Saving settings as GitHub repo variables (not secrets: none of these are sensitive)"
gh variable set GCP_PROJECT_ID --repo "$GH_REPO" --body "$PROJECT_ID"
gh variable set GCP_WIF_PROVIDER --repo "$GH_REPO" \
  --body "projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/providers/github-oidc"
gh variable set GCP_DEPLOY_SA --repo "$GH_REPO" --body "$DEPLOY_SA"
gh variable set GCP_RUNTIME_SA --repo "$GH_REPO" --body "$RUNTIME_SA"

echo "Done. Google Cloud is ready for GitHub Actions to deploy $GH_REPO."
