# Daily Post-Close Audit & Strategy Report
**Date:** {{AUDIT_DATE}} | **Run ID:** `{{RUN_ID}}` | **Session Status:** `{{SESSION_STATUS}}`

---

## Section A: Market Overview
- **Market Regime:** {{MARKET_REGIME}} (Nifty 50: {{NIFTY50_LEVEL}} | Nifty Bank: {{NIFTY_BANK_LEVEL}} | India VIX: {{INDIA_VIX}})
- **Benchmark Comparison (Nifty 50):** {{BENCHMARK_RETURN_PCT}}%
- **Institutional Market Context (FII / DII Net Flows):**

| Date | FII Cash Net (₹ Cr) | DII Cash Net (₹ Cr) | Combined Flow (₹ Cr) | Source URL & SHA256 |
|:---|:---|:---|:---|:---|
{{FII_DII_FLOW_ROWS}}

- **Institutional Bias:** {{INSTITUTIONAL_BIAS_SUMMARY}}

---

## Section B: Live vs Paper Scorecard
- **Real Portfolio Value:** ₹{{REAL_PORTFOLIO_VALUE}} (Daily P&L: ₹{{REAL_DAILY_PNL}} / {{REAL_DAILY_PNL_PCT}}%)
- **Paper Portfolio Value:** ₹{{PAPER_PORTFOLIO_VALUE}} (Daily P&L: ₹{{PAPER_DAILY_PNL}} / {{PAPER_DAILY_PNL_PCT}}%)
- **Realized P&L (Today):** ₹{{TODAY_REALIZED_PNL}}
- **Unrealized MTM:** ₹{{TODAY_UNREALIZED_PNL}}
- **Live Cash & Reserves:** Available ₹{{AVAILABLE_CASH}} | Reserved ₹{{RESERVED_CASH}} | STCG Tax Buffer ₹{{TAX_BUFFER_RESERVE}} | Liquidity {{CASH_WEIGHT_PCT}}%
- **Paper Cash & Reserves:** Available ₹{{PAPER_AVAILABLE_CASH}} | Reserved ₹{{PAPER_RESERVED_CASH}}
- **Accrued Dividends:** {{ACCRUED_DIVIDENDS}}

---

## Section C: Dynamic Holdings Audit
| Symbol | Sector | Qty | Avg Price | Current Price | MTM P&L (₹) | Weight (%) | Hard Stop | Status |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|
{{HOLDINGS_TABLE_ROWS}}

- **Sector Concentration:**
{{SECTOR_CONCENTRATION_LIST}}

- **Corporate Action Adjustments & Governance / ASM-GSM Surveillance Flags:**
{{CORPORATE_ACTION_GOVERNANCE_ROWS}}

---

## Section D: GTT & Stop-Loss Audit
| Order ID | Symbol | Trigger Price | Limit Price | Order Type | Status | Expiry / Note |
|:---|:---|:---|:---|:---|:---|:---|
{{GTT_ORDERS_TABLE_ROWS}}

- **Hard Stop Violations / Alerts:** {{HARD_STOP_ALERTS}}

---

## Section E: NSE-Wide Opportunity Radar
- **AMFI Cap Coverage:** Large-Cap ({{LARGE_CAP_COUNT}}/10) | Mid-Cap ({{MID_CAP_COUNT}}/15) | Small-Cap ({{SMALL_CAP_COUNT}}/20) | Sectors Covered: {{SECTOR_COUNT}}
- **Discovery Engines:** Fundamental Growth, Technical Breakouts, Emerging Leaders, Mean Reversion

| Symbol | Cap | Engine | Sector | Fundamental (20) | Earnings (15) | Technical (20) | Rel Strength (15) | Vol/Deliv (10) | Sector Mom (10) | Risk/Liq (10) | Total (100) | Tier |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|
{{OPPORTUNITY_RADAR_ROWS}}

---

## Section F: Live Trade Recommendations
| Symbol | Action | Proposed Qty | Entry Limit | Hard Stop | Target | Risk (₹) | Portfolio Risk (%) | MC Net EV (R) | MAE / MFE (R) | MaxDD (%) |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|
{{RECOMMENDED_ORDERS_ROWS}}

- **Execution Mode:** Awaiting Two-Phase HITL Confirmation

---

## Section G: Paper Execution Report
| Order ID | Symbol | Side | Qty | Price | Slippage (bps / ₹) | Timing Status |
|:---|:---|:---|:---|:---|:---|:---|
{{PAPER_EXECUTION_ROWS}}

- **Queued Orders Settled at Open:** {{QUEUED_SETTLEMENTS_SUMMARY}}

---

## Section H: Daily Agent Self-Audit
### 1. Executed Setups
{{EXECUTED_SETUPS_SCORING}}

### 2. Rejected Setups & Filters
{{REJECTED_SETUPS_SCORING}}

- **Average Trade Quality Score:** {{AVG_QUALITY_SCORE}} / 100

---

## Section I: Data Quality & Verification
- **Skill Execution Status (Explicit Disclosure):**
{{SKILL_EXECUTION_STATUS_ROWS}}

- **Citation & Hash Integrity:** {{DATA_VERIFICATION_SUMMARY}}

---

## Section J: Next-Session Action Plan
{{NEXT_SESSION_ACTION_PLAN}}

---

Did you execute today's recommended trade(s), modify any quantities/prices, or keep all holdings the same? Reply with 'Accepted', 'Kept Same', or your exact trade details so I can sync Live_Portfolio_Master_Tracker on your next run.
