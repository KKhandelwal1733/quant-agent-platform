import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import pytest

from scripts.hooks.verify_hitl_token import verify_hitl_token, generate_valid_token, canonical_batch_repr
from scripts.hooks.check_risk_bounds import evaluate_risk_bounds
from scripts.hooks.append_audit_trace import append_audit_trace
from scripts.hooks.enforce_tests_before_stop import evaluate_stop_condition

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]


# --- 1. HITL Gate Hook Tests (PreToolUse) ---

def test_synthetic_pretooluse_commit_execution_batch_without_token_returns_deny():
    """
    CRITICAL SUCCESS CRITERIA:
    A synthetic PreToolUse test calling commit_execution_batch without a valid HMAC token returns 'deny'.
    """
    payload = {
        "toolCall": {
            "id": "tool_call_001",
            "name": "commit_execution_batch",
            "args": {
                "batch": {
                    "batch_id": "batch-101",
                    "actions": [
                        {"action": "BUY", "symbol": "RELIANCE", "quantity": 50, "price": 2800.0}
                    ]
                }
                # No hitlToken provided!
            }
        },
        "stepIdx": 10
    }

    result = verify_hitl_token(payload)
    assert result["decision"] == "deny"
    assert "Missing HITL verification token" in result["reason"]


def test_synthetic_pretooluse_commit_execution_batch_with_invalid_token_returns_deny():
    payload = {
        "toolCall": {
            "id": "tool_call_002",
            "name": "commit_execution_batch",
            "args": {
                "batch": {
                    "batch_id": "batch-102",
                    "actions": [{"action": "SELL", "symbol": "INFY", "quantity": 100}]
                },
                "hitlToken": "invalid_fake_token_1234567890abcdef"
            }
        },
        "stepIdx": 11
    }

    result = verify_hitl_token(payload)
    assert result["decision"] == "deny"
    assert "Invalid or tampered HITL verification token" in result["reason"]


def test_synthetic_pretooluse_commit_execution_batch_with_valid_token_returns_allow():
    batch = {
        "batch_id": "batch-valid-200",
        "actions": [
            {"action": "BUY", "symbol": "TCS", "quantity": 25, "price": 3800.0}
        ]
    }
    valid_token = generate_valid_token(canonical_batch_repr(batch))

    payload = {
        "toolCall": {
            "id": "tool_call_003",
            "name": "commit_execution_batch",
            "args": {
                "batch": batch,
                "hitlToken": valid_token
            }
        },
        "stepIdx": 12
    }

    result = verify_hitl_token(payload)
    assert result["decision"] == "allow"
    assert "Valid HITL token provided" in result["reason"]


def test_verify_hitl_token_script_via_cli_subprocess():
    """Verify verify_hitl_token.py execution via stdin/stdout subprocess."""
    script_path = WORKSPACE_ROOT / "scripts" / "hooks" / "verify_hitl_token.py"
    payload = {
        "toolCall": {
            "name": "commit_execution_batch",
            "args": {
                "batch": {"batch_id": "batch-sub-1"}
                # Missing token
            }
        }
    }

    proc = subprocess.run(
        [sys.executable, str(script_path)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True
    )

    out = json.loads(proc.stdout)
    assert out.get("decision") == "deny"


# --- 2. Paper Risk Bounds Hook Tests (PreToolUse) ---

def test_paper_risk_bounds_trade_risk_exceeds_1_pct_returns_deny():
    """Trade risk = (price - stop_loss) * qty = (1000 - 900) * 150 = 15,000 on 1,000,000 equity (1.5% > 1.0%)."""
    payload = {
        "toolCall": {
            "name": "execute_paper_order",
            "args": {
                "order": {
                    "symbol": "HDFCBANK",
                    "side": "BUY",
                    "quantity": 150,
                    "price": 1000.0,
                    "stopLoss": 900.0,
                    "paperEquity": 1000000.0,
                    "currentPositionValue": 0.0
                }
            }
        }
    }

    result = evaluate_risk_bounds(payload)
    assert result["decision"] == "deny"
    assert "exceeds maximum allowable 1.0%" in result["reason"]


def test_paper_risk_bounds_single_stock_weight_exceeds_25_pct_returns_deny():
    """Order value = 300 * 1000 = 300,000 on 1,000,000 equity (30.0% > 25.0%)."""
    payload = {
        "toolCall": {
            "name": "execute_paper_order",
            "args": {
                "order": {
                    "symbol": "ICICIBANK",
                    "side": "BUY",
                    "quantity": 300,
                    "price": 1000.0,
                    "stopLoss": 990.0,  # risk is only (10) * 300 = 3000 (0.3% <= 1.0%)
                    "paperEquity": 1000000.0,
                    "currentPositionValue": 0.0
                }
            }
        }
    }

    result = evaluate_risk_bounds(payload)
    assert result["decision"] == "deny"
    assert "exceeds maximum allowable 25.0%" in result["reason"]


def test_paper_risk_bounds_compliant_order_returns_allow():
    """Risk = (1000 - 980) * 40 = 800 (0.08% <= 1.0%). Position = 40 * 1000 = 40,000 (4.0% <= 25.0%)."""
    payload = {
        "toolCall": {
            "name": "execute_paper_order",
            "args": {
                "order": {
                    "symbol": "SBIN",
                    "side": "BUY",
                    "quantity": 40,
                    "price": 1000.0,
                    "stopLoss": 980.0,
                    "paperEquity": 1000000.0,
                    "currentPositionValue": 0.0
                }
            }
        }
    }

    result = evaluate_risk_bounds(payload)
    assert result["decision"] == "allow"
    assert "passed risk gates" in result["reason"]


# --- 3. Audit Trace Hook Tests (PostToolUse) ---

def test_append_audit_trace_writes_jsonl():
    payload = {
        "toolCall": {
            "id": "call_trace_01",
            "name": "query_holdings",
            "args": {"portfolio_id": "default"}
        },
        "stepIdx": 4
    }

    result = append_audit_trace(payload)
    assert result == {}, "PostToolUse hook must output empty dict"

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_file = WORKSPACE_ROOT / "artifacts" / "audit_logs" / f"run_{now_str}.jsonl"
    assert log_file.exists()

    with open(log_file, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]

    assert len(lines) >= 1
    last_entry = json.loads(lines[-1])
    assert "timestamp" in last_entry
    assert last_entry["toolName"] == "query_holdings"
    assert "toolArgs" in last_entry
    assert len(last_entry["resultSha256"]) == 64


# --- 4. Stop Verification Enforcer Tests (Stop) ---

def test_enforce_tests_before_stop_missing_marker_returns_continue():
    marker = WORKSPACE_ROOT / ".pytest_last_passed"
    if marker.exists():
        marker.unlink()

    payload = {
        "executionNum": 1,
        "terminationReason": "NO_TOOL_CALL"
    }

    result = evaluate_stop_condition(payload)
    assert result["decision"] == "continue"
    assert "Run pytest before finishing." in result["reason"]


def test_enforce_tests_before_stop_fresh_marker_returns_stop():
    marker = WORKSPACE_ROOT / ".pytest_last_passed"
    # Ensure marker has current/future timestamp
    time.sleep(0.05)
    marker.write_text("TESTS_PASSED", encoding="utf-8")

    payload = {
        "executionNum": 1,
        "terminationReason": "NO_TOOL_CALL"
    }

    result = evaluate_stop_condition(payload)
    assert result["decision"] == "stop"
    assert "passed" in result["reason"]
