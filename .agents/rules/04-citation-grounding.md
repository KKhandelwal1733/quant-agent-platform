---
trigger: model_decision
description: Applies whenever the agent cites market data, stock quotes, regulatory filings, FII/DII institutional flows, or promoter shareholding/pledge metrics.
---

# Citation Grounding and Auditability Rule

1. Mandatory Dual Grounding:
   - Every factual assertion regarding closing prices, high/low levels, corporate filings, FII/DII institutional net flows, and promoter pledge percentages MUST include:
     1. `source_url`: A valid, reachable URL or recognized exchange endpoint where the datum was retrieved.
     2. `content_sha256`: A 64-character hexadecimal SHA-256 hash of the exact raw response body retrieved during the current execution run.

2. Prohibition of Hallucinated or Stale Metrics:
   - Never quote metrics from memory, parametric knowledge, or outdated runs.
   - If raw content cannot be retrieved or hashed, the metric must be flagged as `UNVERIFIED` and excluded from strategy calculations.

3. Reproducible Audit Trail:
   - Every citation hash must match an entry recorded in the run's audit trail (`artifacts/audit_logs/`).
