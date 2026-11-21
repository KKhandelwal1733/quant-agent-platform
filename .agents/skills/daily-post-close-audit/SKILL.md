---
name: daily-post-close-audit
description: Executes the daily post-close quantitative audit, portfolio reconciliation, risk rubric scoring, and report generation covering Sections A through H.
---

# Daily Post-Close Audit Skill

This skill automates the end-of-day audit procedure for Indian cash equity swing portfolios. It performs deterministic ledger reconciliation, tracks hard stops and GTT orders, verifies FII/DII institutional flows and promoter pledges, scores candidate setups on a 100-point rubric, and prepares the next-day execution plan.

## Workflow Instructions

1. **Reconcile Portfolio Ledger**:
   - Query PostgreSQL `current_holdings`, `active_gtt_orders`, `cash_and_tax_state`, and `paper_holdings`.
   - Reconcile realized P&L, unrealized mark-to-market (MTM), and cash balances.
   - Forbid manual math; invoke deterministic audit utilities.

2. **Verify Risk Bounds and Corporate Governance**:
   - Confirm all open positions respect trailing ATR and hard stop thresholds.
   - Inspect promoter holding and pledge percentages from latest exchange filings.
   - Compute FII / DII net institutional liquidity flows with verified source URLs and SHA-256 hashes.

3. **Score Trade Quality Rubric (100-Point System)**:
   - Score all executed setups across Trend (25), Volume (25), Risk-Reward (25), and Catalysts (25).
   - Score all rejected candidate setups with failure categorization and missed-opportunity logs.

4. **Execute Black-Box Audit Script**:
   - Run `python .agents/skills/daily-post-close-audit/scripts/run_audit.py` with aggregated session metrics.
   - Verify all Sections A through H are populated accurately.

5. **Mandatory Human-in-the-Loop Synchronization**:
   - Present the rendered report to the user.
   - Ensure the report concludes with the mandatory footer prompt:
     > "Did you execute today's recommended trade(s), modify any quantities/prices, or keep all holdings the same? Reply with 'Accepted', 'Kept Same', or your exact trade details so I can sync Live_Portfolio_Master_Tracker on your next run."
