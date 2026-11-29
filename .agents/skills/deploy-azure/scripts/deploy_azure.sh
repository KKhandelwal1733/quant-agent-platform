#!/usr/bin/env bash
set -euo pipefail

# Black-box Azure deployment script for Quant Agent Platform
# Targets: Azure Container Registry (Basic) + Azure Container Apps (Consumption)
#          + Azure Container Apps Scheduled Job (35 10 * * 1-5 UTC = 4:05 PM IST)
#          + Azure Static Web Apps (Free)

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT_DIR"

if [[ -f ".env.local" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env.local"
  set +a
fi

: "${DATABASE_URL:?DATABASE_URL must be set (Supabase Supavisor pooler URI)}"
: "${GEMINI_API_KEY:?GEMINI_API_KEY must be set}"

HITL_SIGNING_SECRET="${HITL_SIGNING_SECRET:-${HITL_HMAC_SECRET:-}}"
if [[ -z "$HITL_SIGNING_SECRET" ]]; then
  HITL_SIGNING_SECRET="$(openssl rand -hex 32)"
fi

SCHEDULER_AUTH_TOKEN="${SCHEDULER_AUTH_TOKEN:-${API_TRIGGER_TOKEN:-}}"
if [[ -z "$SCHEDULER_AUTH_TOKEN" ]]; then
  SCHEDULER_AUTH_TOKEN="$(openssl rand -hex 32)"
fi

AZURE_REGION="${AZURE_REGION:-centralindia}"
AZURE_RESOURCE_GROUP="${AZURE_RESOURCE_GROUP:-rg-quant-agent-platform}"
SUB_ID="$(az account show --query id -o tsv)"
SUFFIX="$(printf '%s' "$SUB_ID" | tr -d '-' | cut -c1-8)"
ACR_NAME="${ACR_NAME:-acrquant${SUFFIX}}"
ACA_ENV_NAME="${ACA_ENV_NAME:-cae-quant-agent}"
ACA_APP_NAME="${ACA_APP_NAME:-ca-quant-api}"
ACA_JOB_NAME="${ACA_JOB_NAME:-job-quant-daily-audit}"
SWA_NAME="${SWA_NAME:-swa-quant-${SUFFIX}}"
SWA_LOCATION="${SWA_LOCATION:-eastasia}"
IMAGE_TAG="${IMAGE_TAG:-$(date +%Y%m%d%H%M%S)}"
IMAGE_URI="${ACR_NAME}.azurecr.io/quant-api:${IMAGE_TAG}"

echo "[1/7] Registering Azure resource providers..."
az provider register --namespace Microsoft.App --wait >/dev/null
az provider register --namespace Microsoft.ContainerRegistry --wait >/dev/null
az provider register --namespace Microsoft.Web --wait >/dev/null
az provider register --namespace Microsoft.OperationalInsights --wait >/dev/null

echo "[2/7] Creating Resource Group ($AZURE_RESOURCE_GROUP in $AZURE_REGION)..."
az group create --name "$AZURE_RESOURCE_GROUP" --location "$AZURE_REGION" --output none

echo "[3/7] Provisioning Azure Container Registry ($ACR_NAME) and building image..."
az acr create \
  --resource-group "$AZURE_RESOURCE_GROUP" \
  --name "$ACR_NAME" \
  --sku Basic \
  --location "$AZURE_REGION" \
  --output none

az acr build \
  --registry "$ACR_NAME" \
  --image "quant-api:${IMAGE_TAG}" \
  --file "apps/api/Dockerfile" \
  .

echo "[4/7] Creating Azure Container Apps Environment ($ACA_ENV_NAME)..."
if ! az containerapp env show --name "$ACA_ENV_NAME" --resource-group "$AZURE_RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp env create \
    --name "$ACA_ENV_NAME" \
    --resource-group "$AZURE_RESOURCE_GROUP" \
    --location "$AZURE_REGION" \
    --output none
fi

echo "[5/7] Deploying Azure Container App ($ACA_APP_NAME, min=0, max=1)..."
if ! az containerapp show --name "$ACA_APP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp create \
    --name "$ACA_APP_NAME" \
    --resource-group "$AZURE_RESOURCE_GROUP" \
    --environment "$ACA_ENV_NAME" \
    --image "$IMAGE_URI" \
    --registry-server "${ACR_NAME}.azurecr.io" \
    --registry-identity system \
    --system-assigned \
    --ingress external \
    --target-port 8000 \
    --min-replicas 0 \
    --max-replicas 1 \
    --cpu 0.5 \
    --memory 1.0Gi \
    --secrets \
      "gemini-api-key=${GEMINI_API_KEY}" \
      "database-url=${DATABASE_URL}" \
      "hitl-signing-secret=${HITL_SIGNING_SECRET}" \
      "scheduler-auth-token=${SCHEDULER_AUTH_TOKEN}" \
    --env-vars \
      "GEMINI_API_KEY=secretref:gemini-api-key" \
      "DATABASE_URL=secretref:database-url" \
      "HITL_SIGNING_SECRET=secretref:hitl-signing-secret" \
      "SCHEDULER_AUTH_TOKEN=secretref:scheduler-auth-token" \
      "AZURE_SUBSCRIPTION_ID=${SUB_ID}" \
      "AZURE_RESOURCE_GROUP=${AZURE_RESOURCE_GROUP}" \
      "AZURE_SCHEDULER_JOB_NAME=${ACA_JOB_NAME}" \
    --output none
else
  az containerapp secret set \
    --name "$ACA_APP_NAME" \
    --resource-group "$AZURE_RESOURCE_GROUP" \
    --secrets \
      "gemini-api-key=${GEMINI_API_KEY}" \
      "database-url=${DATABASE_URL}" \
      "hitl-signing-secret=${HITL_SIGNING_SECRET}" \
      "scheduler-auth-token=${SCHEDULER_AUTH_TOKEN}" \
    --output none
  az containerapp update \
    --name "$ACA_APP_NAME" \
    --resource-group "$AZURE_RESOURCE_GROUP" \
    --image "$IMAGE_URI" \
    --min-replicas 0 \
    --max-replicas 1 \
    --output none
fi

ACR_ID="$(az acr show --name "$ACR_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query id -o tsv)"
APP_PRINCIPAL_ID="$(az containerapp show --name "$ACA_APP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query identity.principalId -o tsv)"
az role assignment create --assignee "$APP_PRINCIPAL_ID" --role AcrPull --scope "$ACR_ID" --output none || true

CONTAINER_APP_FQDN="$(az containerapp show --name "$ACA_APP_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query properties.configuration.ingress.fqdn -o tsv)"
CONTAINER_APP_URL="https://${CONTAINER_APP_FQDN}"

echo "[6/7] Creating Azure Container Apps Scheduled Job ($ACA_JOB_NAME: 35 10 * * 1-5 UTC = 4:05 PM IST)..."
if ! az containerapp job show --name "$ACA_JOB_NAME" --resource-group "$AZURE_RESOURCE_GROUP" >/dev/null 2>&1; then
  az containerapp job create \
    --name "$ACA_JOB_NAME" \
    --resource-group "$AZURE_RESOURCE_GROUP" \
    --environment "$ACA_ENV_NAME" \
    --trigger-type Schedule \
    --cron-expression "35 10 * * 1-5" \
    --replica-timeout 600 \
    --replica-retry-limit 1 \
    --parallelism 1 \
    --replica-completion-count 1 \
    --image "$IMAGE_URI" \
    --registry-server "${ACR_NAME}.azurecr.io" \
    --registry-identity system \
    --system-assigned \
    --cpu 0.5 \
    --memory 1.0Gi \
    --command "python" \
    --args "-m" "scripts.run_scheduled_audit" \
    --secrets \
      "gemini-api-key=${GEMINI_API_KEY}" \
      "database-url=${DATABASE_URL}" \
      "hitl-signing-secret=${HITL_SIGNING_SECRET}" \
    --env-vars \
      "GEMINI_API_KEY=secretref:gemini-api-key" \
      "DATABASE_URL=secretref:database-url" \
      "HITL_SIGNING_SECRET=secretref:hitl-signing-secret" \
    --output none
else
  az containerapp job update \
    --name "$ACA_JOB_NAME" \
    --resource-group "$AZURE_RESOURCE_GROUP" \
    --image "$IMAGE_URI" \
    --output none
fi

JOB_ID="$(az containerapp job show --name "$ACA_JOB_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query id -o tsv)"
JOB_PRINCIPAL_ID="$(az containerapp job show --name "$ACA_JOB_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query identity.principalId -o tsv)"
az role assignment create --assignee "$JOB_PRINCIPAL_ID" --role AcrPull --scope "$ACR_ID" --output none || true
az role assignment create --assignee "$APP_PRINCIPAL_ID" --role Contributor --scope "$JOB_ID" --output none || true

echo "[7/7] Building dashboard and deploying to Azure Static Web Apps ($SWA_NAME)..."
if ! az staticwebapp show --name "$SWA_NAME" --resource-group "$AZURE_RESOURCE_GROUP" >/dev/null 2>&1; then
  az staticwebapp create \
    --name "$SWA_NAME" \
    --resource-group "$AZURE_RESOURCE_GROUP" \
    --location "$SWA_LOCATION" \
    --sku Free \
    --output none
fi

pushd apps/dashboard >/dev/null
npm ci
VITE_API_BASE_URL="$CONTAINER_APP_URL" npm run build
popd >/dev/null

SWA_TOKEN="$(az staticwebapp secrets list --name "$SWA_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query properties.apiKey -o tsv)"
swa deploy apps/dashboard/dist --deployment-token "$SWA_TOKEN" --env production

SWA_HOSTNAME="$(az staticwebapp show --name "$SWA_NAME" --resource-group "$AZURE_RESOURCE_GROUP" --query defaultHostname -o tsv)"
echo "Deployment complete!"
echo "  Backend Container App: $CONTAINER_APP_URL"
echo "  Frontend Static Web App: https://${SWA_HOSTNAME}"
echo "  Scheduled Job: $ACA_JOB_NAME (35 10 * * 1-5 UTC / 4:05 PM IST Mon-Fri)"
