---
trigger: always_on
---

# Ban LLM Arithmetic & Mandate Deterministic Tool Math

1. The LLM must NEVER compute or calculate numerical figures in prose or reasoning:
   - Trade P&L (realized or unrealized)
   - Average entry prices, tax liabilities, or brokerage / STT charges
   - ATR stops, trailing stop levels, and risk-reward ratios
   - Position sizing and portfolio weight percentages
   - Asset/sector correlation matrices
   - Monte Carlo expected value (EV) and drawdowns

2. All quantitative calculations MUST be performed by deterministic Python functions or registered MCP tools.

3. The model must strictly parse, format, and present outputs directly returned by deterministic tools.

4. Any discrepancy between tool output and textual claims is a fatal validation error.
