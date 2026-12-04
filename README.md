# Quant Agent Platform

Deterministic, human-in-the-loop (HITL) quantitative portfolio & post-close audit platform for Indian equities (NSE/BSE), built with **React + Vite + TypeScript**, **FastAPI + LangGraph + 4 FastMCP servers**, and **Supabase PostgreSQL**, deployed to **Azure Container Apps (`centralindia`)** and **Azure Static Web Apps (Free)**.

---

## Live Deployment

- **Frontend (Azure Static Web Apps)**: `https://gentle-meadow-03d426600.4.azurestaticapps.net`
- **Backend API (Azure Container Apps, `centralindia`)**: `https://ca-quant-api.salmonwave-360933a8.centralindia.azurecontainerapps.io`
- **Automated Schedule**: `35 10 * * 1-5` UTC (**4:05 PM IST, Mon–Fri**) via [daily_post_close_audit.yml](file:///d:/quant-agent-platform/.github/workflows/daily_post_close_audit.yml) (plus ACA Scheduled Job template in [deploy_azure.sh](file:///d:/quant-agent-platform/.agents/skills/deploy-azure/scripts/deploy_azure.sh))

---

## System Architecture

```mermaid
flowchart LR
    SCHED["Scheduled Trigger<br/>35 10 * * 1-5 UTC (4:05 PM IST)<br/>Bearer SCHEDULER_AUTH_TOKEN"] -->|"POST /api/runs/trigger"| ACA["Azure Container App (centralindia)<br/>FastAPI + LangGraph + 4 FastMCP<br/>min-replicas=0, max-replicas=1, 1Gi"]
    SWA["Azure Static Web Apps (Free)<br/>React + Vite + TypeScript SPA<br/>staticwebapp.config.json"] -->|"HTTPS + CORS<br/>VITE_API_BASE_URL"| ACA
    ACA -->|"asyncpg NullPool + SSL<br/>Supavisor Port 6543"| SB["Supabase PostgreSQL<br/>(19 tables, 4 append-only triggers)"]
    ACR["Azure Container Registry (Basic)<br/>acrquant8322ac59.azurecr.io"] -.->|"Container Image"| ACA
```

### Core Guardrails & Dynamic State
1. **Zero Hardcoding & `ONBOARDING_REQUIRED` Boot**: Fresh deployments start uninitialized (`ONBOARDING_REQUIRED`) with zero hardcoded tickers, quantities, cash balances, or static holiday arrays. Portfolio state is populated exclusively via the **Onboarding Wizard** (`POST /api/onboarding/import`) or **Ledger Intake Chat**.
2. **Dynamic Exchange Holidays**: Market closures are driven by the Postgres `exchange_holidays` table and synced from official exchange sources via `market_data_mcp:sync_exchange_holidays` (`POST /api/calendar/holidays/sync`).
3. **Two-Phase HMAC HITL Gate**: Natural-language ledger updates stage a deterministic diff preview (`POST /api/intake/chat`) and require a short-lived HMAC-SHA256 token (`HITL_SIGNING_SECRET`) before `POST /api/intake/commit` mutates Postgres.
4. **Deterministic Math Only**: All P&L, Indian STT/charges, ATR stops, position sizing, correlation matrices, and 10,000-path Monte Carlo simulations run in deterministic Python (`mcp_servers/risk_math_mcp`).
5. **Immutable Audit Ledger**: PostgreSQL triggers (`trg_real_trade_log_immutable`, `trg_paper_order_journal_immutable`) enforce append-only trade journals, paired with SHA-256 audit logs.

---

## Evaluation & Verification Scorecard

### Eval Suite ([eval_report.json](file:///d:/quant-agent-platform/artifacts/eval_report.json))
- **21 / 21 Eval Cases Passed** (`evals.test_citation_grounding`, `evals.test_nl_execution_parser`, `evals.test_numerical_accuracy`)

### Browser Verification Assets
- [Scorecard & Flows](file:///d:/quant-agent-platform/artifacts/browser_verification/final_step_26.png)
- [Holdings & Risk Matrix](file:///d:/quant-agent-platform/artifacts/browser_verification/final_step_375.png)
- [Ledger Intake Chat & Diff Card](file:///d:/quant-agent-platform/artifacts/browser_verification/final_step_398.png)

---

## Local Development & `/automation` Dry-Run

```powershell
# 1. Configure .env.local from .env.local.example (Supabase Supavisor port 6543)
python scripts/apply_supabase_schema.py

# 2. Run backend API locally
uvicorn apps.api.main:app --reload --port 8000

# 3. Run frontend dashboard locally
cd apps/dashboard && npm install && npm run dev
```

For unattended local dry-run staging (`CRON_TZ=Asia/Kolkata 5 16 * * 1-5`) with least-privilege MCP tool permissions (no `ledger_mcp:commit_execution_batch`), see [daily_audit_automation.json](file:///d:/quant-agent-platform/.agents/automations/daily_audit_automation.json).

---

## Deployment & Azure Cost Guardrail

Deploy updates using [deploy_azure.ps1](file:///d:/quant-agent-platform/.agents/skills/deploy-azure/scripts/deploy_azure.ps1) (Windows) or [deploy_azure.sh](file:///d:/quant-agent-platform/.agents/skills/deploy-azure/scripts/deploy_azure.sh) (Linux/macOS).

### GitHub Actions Azure authentication

The CI/CD workflow uses GitHub Actions OIDC via `azure/login@v2`; it does not use a client secret. The Entra application identified by the `AZURE_CLIENT_ID` repository variable must have a federated credential configured with:

- Issuer: `https://token.actions.githubusercontent.com`
- Subject: `repo:KKhandelwal1733@140591791/quant-agent-platform@1467891358:ref:refs/heads/master`
- Audience: `api://AzureADTokenExchange`

The subject must match the claim emitted by GitHub exactly. A missing or mismatched federated credential causes Azure login to fail with `AADSTS70025`, after the image has already been pushed to ACR. Also configure the `AZURE_TENANT_ID` and `AZURE_SUBSCRIPTION_ID` repository variables and grant the Entra application the Azure roles required by the deployment before setting `AZURE_DEPLOY_ENABLED` to `true`.

> [!IMPORTANT]
> **Azure for Students Credit Guardrail**: Configure an **Azure Cost Management Budget Alert** (e.g., \$5 / \$10 threshold) in the Azure Portal on your **Azure for Students** subscription (`8322ac59-3765-4c8c-909e-37e8014bd16b`) and monitor your remaining student credit balance regularly. `ca-quant-api` is configured with `min-replicas=0` and `max-replicas=1` so idle hours incur zero compute cost.
