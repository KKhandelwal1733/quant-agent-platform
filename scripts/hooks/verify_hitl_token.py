#!/usr/bin/env python3
"""
PreToolUse Hook: verify_hitl_token.py
Enforces Human-In-The-Loop (HITL) gate for live execution batch mutations.
Outputs camelCase JSON: {"decision": "allow" | "deny", "reason": "..."}
"""
import sys
import json
import hmac
import hashlib
import os

DEFAULT_SECRET = os.environ.get("HITL_SECRET_KEY", "quant-agent-platform-hitl-default-secret").encode("utf-8")


def generate_valid_token(payload_bytes: bytes, secret: bytes = DEFAULT_SECRET) -> str:
    """Generate expected HMAC-SHA256 hex digest for a given payload."""
    return hmac.new(secret, payload_bytes, hashlib.sha256).hexdigest()


def canonical_batch_repr(batch_data: any) -> bytes:
    """Serialize batch data to deterministic canonical JSON bytes."""
    return json.dumps(batch_data, sort_keys=True, separators=(',', ':')).encode("utf-8")


def verify_hitl_token(input_data: dict) -> dict:
    tool_call = input_data.get("toolCall", {})
    tool_name = tool_call.get("name", "")
    args = tool_call.get("args", {})

    # Check for token in args (support camelCase and snake_case)
    token = args.get("hitlToken") or args.get("hitl_token") or args.get("token")
    if not token or not isinstance(token, str):
        return {
            "decision": "deny",
            "reason": "Missing HITL verification token for live execution batch."
        }

    # Extract batch payload
    batch = args.get("batch") or args.get("parsedExecutionBatch") or args.get("parsed_execution_batch") or args.get("actions")
    if batch is None:
        # Check if args itself has action items or batch id
        batch_id = args.get("batchId") or args.get("batch_id")
        if batch_id:
            batch = {"batch_id": batch_id}
        else:
            return {
                "decision": "deny",
                "reason": "Missing execution batch payload for token verification."
            }

    canonical_bytes = canonical_batch_repr(batch)
    expected_token = generate_valid_token(canonical_bytes)

    if hmac.compare_digest(token.strip().lower(), expected_token.lower()):
        return {
            "decision": "allow",
            "reason": "Valid HITL token provided. Live batch execution authorized."
        }

    # Check if a fixed bypass/mock token was supplied during explicit test environments
    test_secret = os.environ.get("HITL_TEST_SECRET")
    if test_secret and hmac.compare_digest(token.strip().lower(), generate_valid_token(canonical_bytes, test_secret.encode("utf-8")).lower()):
        return {
            "decision": "allow",
            "reason": "Valid test HITL token provided."
        }

    return {
        "decision": "deny",
        "reason": "Invalid or tampered HITL verification token."
    }


def main():
    try:
        raw_in = sys.stdin.read()
        if not raw_in.strip():
            data = {}
        else:
            data = json.loads(raw_in)
        result = verify_hitl_token(data)
    except Exception as exc:
        result = {
            "decision": "deny",
            "reason": f"Error evaluating HITL gate: {str(exc)}"
        }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
