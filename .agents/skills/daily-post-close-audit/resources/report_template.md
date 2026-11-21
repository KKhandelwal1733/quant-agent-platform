# Daily Post-Close Audit & Strategy Report
**Date:** {{AUDIT_DATE}} | **Run ID:** `{{RUN_ID}}` | **Session Status:** `{{SESSION_STATUS}}`

---

## Section A: Executive Summary & Daily P&L Overview
- **Real Portfolio Value:** ₹{{REAL_PORTFOLIO_VALUE}} (Daily P&L: ₹{{REAL_DAILY_PNL}} / {{REAL_DAILY_PNL_PCT}}%)
- **Paper Portfolio Value:** ₹{{PAPER_PORTFOLIO_VALUE}} (Daily P&L: ₹{{PAPER_DAILY_PNL}} / {{PAPER_DAILY_PNL_PCT}}%)
- **Realized P&L (Today):** ₹{{TODAY_REALIZED_PNL}}
- **Unrealized MTM:** ₹{{TODAY_UNREALIZED_PNL}}
- **Benchmark Comparison (Nifty 50):** {{BENCHMARK_RETURN_PCT}}%

---

## Section B: Current Holdings Breakdown & Sector Exposure
| Symbol | Sector | Qty | Avg Price | Current Price | MTM P&L (₹) | Weight (%) | Hard Stop | Status |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|
{{HOLDINGS_TABLE_ROWS}}

- **Sector Concentration:**
{{SECTOR_CONCENTRATION_LIST}}

---

## Section C: Protective Hard Stops & Active GTT Orders Status
| Order ID | Symbol | Trigger Price | Limit Price | Order Type | Status | Expiry / Note |
|:---|:---|:---|:---|:---|:---|:---|
{{GTT_ORDERS_TABLE_ROWS}}

- **Hard Stop Violations / Alerts:** {{HARD_STOP_ALERTS}}

---

## Section D: Cash Balance, Liquid Reserves & Tax Buffer
- **Available Trading Cash:** ₹{{AVAILABLE_CASH}}
- **Estimated STCG Tax Reserve (20%):** ₹{{TAX_BUFFER_RESERVE}}
- **Total Portfolio Liquidity:** {{CASH_WEIGHT_PCT}}% of equity
- **Margin / Collateral Utilization:** ₹{{MARGIN_UTILIZATION}}

---

## Section E: Institutional Market Context (FII / DII Net Flows)
| Date | FII Cash Net (₹ Cr) | DII Cash Net (₹ Cr) | Combined Flow (₹ Cr) | Source URL & SHA256 |
|:---|:---|:---|:---|:---|
{{FII_DII_FLOW_ROWS}}

- **Institutional Bias:** {{INSTITUTIONAL_BIAS_SUMMARY}}

---

## Section F: Corporate Governance & Promoter Shareholding / Pledge Snapshot
| Symbol | Promoter Holding (%) | Promoter Pledge (%) | Pledge Change (QoQ) | Audit Status |
|:---|:---|:---|:---|:---|
{{PROMOTER_PLEDGE_ROWS}}

- **High Pledge Warning (>15%):** {{PLEDGE_WARNINGS}}

---

## Section G: Signal Replay & Trade Quality Rubric (100-Point Score)
### 1. Executed Setups
{{EXECUTED_SETUPS_SCORING}}

### 2. Rejected Setups & Filters
{{REJECTED_SETUPS_SCORING}}

- **Average Trade Quality Score:** {{AVG_QUALITY_SCORE}} / 100

---

## Section H: Next-Day Trading Plan & Proposed Order Queue
| Symbol | Action | Proposed Qty | Entry Limit | Hard Stop | Target | Risk (₹) | Portfolio Risk (%) |
|:---|:---|:---|:---|:---|:---|:---|:---|
{{RECOMMENDED_ORDERS_ROWS}}

- **Execution Mode:** Paper Queued / Awaiting Live Confirmation

---

Did you execute today's recommended trade(s), modify any quantities/prices, or keep all holdings the same? Reply with 'Accepted', 'Kept Same', or your exact trade details so I can sync Live_Portfolio_Master_Tracker on your next run.
