---
name: eval-and-verify
description: Comprehensive evaluation and verification runbook for quantitative contracts, risk limits, database schemas, and unit test suites.
---

# Evaluation and Verification Runbook

Use this skill to rigorously verify contract schemas, risk limits, hook triggers, and database migrations before declaring any task or phase complete.

## Verification Checklist

1. **Unit Test Verification (`pytest`)**:
   - Run full test coverage across `packages/contracts/` and `scripts/hooks/`.
   - Ensure 100% test pass rate with zero failures or deprecation warnings.
   - Update `.pytest_last_passed` upon green test runs.

2. **Hook Lifecycle Verification**:
   - Validate named hook groups in `.agents/hooks.json`.
   - Run negative test cases for `PreToolUse` (ensure missing HITL token yields `"deny"`, risk limit breach yields `"deny"`).
   - Verify `PostToolUse` audit trail generation with SHA-256 digests.
   - Verify `Stop` hook returns `{"decision": "continue", "reason": "Run pytest before finishing."}` when unverified edits exist.

3. **Pydantic v2 Contract Schema Validation**:
   - Validate strict field serialization, decimal precision, and enum constraints.
   - Ensure all models export clean JSON schemas without errors.

4. **PostgreSQL / SQLAlchemy 2.0 Schema Consistency**:
   - Check Alembic revision status and table definitions.
   - Confirm append-only constraints on `real_trade_log` and `paper_order_journal`.
