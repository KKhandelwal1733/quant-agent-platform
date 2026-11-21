---
trigger: glob
globs: "packages/ledger_db/**, mcp_servers/ledger_mcp/**, packages/contracts/**, agents/**"
---

# Append-Only Ledger Immutability Rule

1. Strict Immutability of Historical Trade Records:
   - Historical trade records in `real_trade_log` and `paper_order_journal` are immutable once written.
   - SQL `UPDATE` and `DELETE` statements on historical execution logs, closed trades, or transaction audits are strictly forbidden.
   - Any database migration, ORM query, or data manipulation script attempting mutation of closed records must fail immediately.

2. Corrections via Compensating Entries:
   - Erroneous entries or adjustments must be resolved exclusively via new compensating, append-only journal entries.
   - Reversal transactions must reference the unique identifier of the target trade with a clear audit reason.

3. Enforced Audit Trails:
   - All rows must maintain immutable timestamps and sequential primary key or transaction UUID identifiers.
