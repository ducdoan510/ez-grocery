#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${1:-${GCP_PROJECT_ID:-}}"
SERVICE_NAME="${SERVICE_NAME:-ez-grocery}"
# us-central1 is a Tier-1 region covered by Google Cloud Run's Always Free tier
REGION="${REGION:-us-central1}"
ENV_FILE="${ENV_FILE:-deploy/env.cloudrun.yaml}"

if [[ -z "$PROJECT_ID" ]]; then
  echo "Usage: ./deploy/deploy-cloudrun.sh <GCP_PROJECT_ID>"
  echo "Optional env overrides: SERVICE_NAME=ez-grocery REGION=us-central1 ENV_FILE=deploy/env.cloudrun.yaml"
  exit 1
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE."
  echo "Create it first: cp deploy/env.cloudrun.yaml.example $ENV_FILE"
  echo "Then fill in DATABASE_URL, SECRET_KEY, GOOGLE_CLIENT_ID, and GOOGLE_CLIENT_SECRET."
  exit 1
fi

echo "Deploying $SERVICE_NAME to Google Cloud Run (project=$PROJECT_ID, region=$REGION)..."

gcloud run deploy "$SERVICE_NAME" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --source . \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 3 \
  --env-vars-file "$ENV_FILE"

SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" --project "$PROJECT_ID" --region "$REGION" --format 'value(status.url)')"

echo ""
echo "Deployed successfully!"
echo "Service URL: $SERVICE_URL"
echo ""
echo "Next steps (first-time setup):"
echo "  1. In Google Cloud Console -> Google Auth Platform -> Clients -> your Web OAuth Client,"
echo "     add this Authorized redirect URI:"
echo "       ${SERVICE_URL}/api/auth/google/callback"
echo "  2. Make sure PUBLIC_URL in $ENV_FILE is set to:"
echo "       ${SERVICE_URL}"
echo "     and re-run this script if you just updated it."
