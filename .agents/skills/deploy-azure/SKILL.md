---
name: deploy-azure
description: Provisions and deploys the Quant Agent Platform backend to Azure Container Apps + ACA Scheduled Jobs (centralindia) and the React + Vite frontend to Azure Static Web Apps (Free plan) using an active Azure for Students subscription.
---

# Deploy to Azure (Container Apps + Static Web Apps)

## Prerequisites
1. Azure CLI (`az`) logged into your **Azure for Students** subscription (`az account show`).
2. `containerapp` Azure CLI extension (`az extension add --name containerapp --upgrade`).
3. Azure Static Web Apps CLI (`npm install -g @azure/static-web-apps-cli`).
4. `.env.local` (or exported env vars) containing `DATABASE_URL` (Supabase Supavisor IPv4 pooler), `GEMINI_API_KEY`, `HITL_SIGNING_SECRET` (or `HITL_HMAC_SECRET`), and `SCHEDULER_AUTH_TOKEN`.

## Execution
Run the black-box deployment script from the repository root:

```bash
bash .agents/skills/deploy-azure/scripts/deploy_azure.sh
```

### Configuration Overrides
- `AZURE_REGION` (default: `centralindia`)
- `AZURE_RESOURCE_GROUP` (default: `rg-quant-agent-platform`)
- `ACR_NAME` (default: `acrquantagent<hash>`)
- `ACA_ENV_NAME` (default: `cae-quant-agent`)
- `ACA_APP_NAME` (default: `ca-quant-api`)
- `ACA_JOB_NAME` (default: `job-quant-daily-audit`)
- `SWA_NAME` (default: `swa-quant-dashboard`)
- `SWA_LOCATION` (default: `eastasia` — Azure Static Web Apps Free tier supported region)

## Post-Deploy
1. Verify `GET https://<CONTAINER_APP_FQDN>/api/portfolio/status` returns `ONBOARDING_REQUIRED` on a fresh database.
2. Open the deployed Azure Static Web Apps URL and complete onboarding via the UI wizard.
3. Configure an **Azure Cost Management** budget alert on your Azure for Students subscription.
