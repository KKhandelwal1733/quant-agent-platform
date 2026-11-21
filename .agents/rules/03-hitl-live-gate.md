---
trigger: model_decision
description: Applies whenever the agent parses human instructions, prepares live trading mutations, or generates execution batches for portfolio state changes.
---

# Human-In-The-Loop (HITL) Live Trading Gate

1. Two-Phase Execution Workflow:
   - Phase 1 (Diff & Preview): When natural language trade orders or live mutations are provided, the agent MUST first parse the requests into structured `ParsedExecutionBatch` models and generate a full `LedgerDiffPreview` comparing current state against proposed state.
   - Phase 2 (Authorized Execution): Live database mutations or broker execution tools (`commit_execution_batch`) MUST NEVER execute without an explicit, cryptographically signed HITL verification token.

2. Strict Token Verification:
   - The token must be an HMAC-SHA256 signature calculated over the canonical JSON payload of the batch with an authorized secret key.
   - Any missing, malformed, or unverified HITL token must result in an immediate `deny` decision.

3. Explicit Confirmation:
   - Ambiguous commands ("sell some", "buy around 500") must be rejected back to the user with clarifying questions before diff generation.
