import json
from pathlib import Path
import pytest

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
HOOKS_JSON_PATH = WORKSPACE_ROOT / ".agents" / "hooks.json"


def test_hooks_json_exists_and_parses():
    assert HOOKS_JSON_PATH.exists(), f"hooks.json must exist at {HOOKS_JSON_PATH}"
    with open(HOOKS_JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert isinstance(data, dict), "hooks.json root must be a JSON object"


def test_all_four_named_hook_groups_present():
    with open(HOOKS_JSON_PATH, "r", encoding="utf-8") as f:
        hooks = json.load(f)

    expected_groups = [
        "hitl-live-gate",
        "paper-risk-bounds",
        "sha256-audit-trail",
        "verification-enforcer",
    ]

    for group in expected_groups:
        assert group in hooks, f"Named hook group '{group}' must be defined in hooks.json"


def test_hitl_live_gate_schema():
    with open(HOOKS_JSON_PATH, "r", encoding="utf-8") as f:
        hooks = json.load(f)

    gate = hooks["hitl-live-gate"]
    assert "PreToolUse" in gate, "hitl-live-gate must define PreToolUse event"
    assert isinstance(gate["PreToolUse"], list), "PreToolUse must be a list of matcher groups"
    assert len(gate["PreToolUse"]) >= 1

    matcher_entry = gate["PreToolUse"][0]
    assert "matcher" in matcher_entry, "PreToolUse entry must have a 'matcher'"
    assert matcher_entry["matcher"] == ".*commit_execution_batch.*"
    assert "hooks" in matcher_entry, "PreToolUse matcher entry must wrap handlers in 'hooks'"
    assert isinstance(matcher_entry["hooks"], list)

    handler = matcher_entry["hooks"][0]
    assert handler.get("type") == "command"
    assert "verify_hitl_token.py" in handler.get("command", "")


def test_paper_risk_bounds_schema():
    with open(HOOKS_JSON_PATH, "r", encoding="utf-8") as f:
        hooks = json.load(f)

    risk = hooks["paper-risk-bounds"]
    assert "PreToolUse" in risk, "paper-risk-bounds must define PreToolUse event"
    assert isinstance(risk["PreToolUse"], list)
    assert len(risk["PreToolUse"]) >= 1

    matcher_entry = risk["PreToolUse"][0]
    assert matcher_entry["matcher"] == ".*execute_paper_order.*"
    assert "hooks" in matcher_entry
    handler = matcher_entry["hooks"][0]
    assert handler.get("type") == "command"
    assert "check_risk_bounds.py" in handler.get("command", "")


def test_sha256_audit_trail_schema():
    with open(HOOKS_JSON_PATH, "r", encoding="utf-8") as f:
        hooks = json.load(f)

    audit = hooks["sha256-audit-trail"]
    assert "PostToolUse" in audit, "sha256-audit-trail must define PostToolUse event"
    assert isinstance(audit["PostToolUse"], list)
    assert len(audit["PostToolUse"]) >= 1

    matcher_entry = audit["PostToolUse"][0]
    assert matcher_entry["matcher"] == "*"
    assert "hooks" in matcher_entry
    handler = matcher_entry["hooks"][0]
    assert handler.get("type") == "command"
    assert "append_audit_trace.py" in handler.get("command", "")


def test_verification_enforcer_stop_schema_flat_array():
    with open(HOOKS_JSON_PATH, "r", encoding="utf-8") as f:
        hooks = json.load(f)

    enforcer = hooks["verification-enforcer"]
    assert "Stop" in enforcer, "verification-enforcer must define Stop event"
    # Stop MUST use a flat array of handler objects directly under "Stop"
    assert isinstance(enforcer["Stop"], list), "Stop must be a flat list of handler objects"
    assert len(enforcer["Stop"]) >= 1

    handler = enforcer["Stop"][0]
    # Verify no 'matcher' and no nested 'hooks' wrapper
    assert "matcher" not in handler, "Stop handlers must NOT have 'matcher'"
    assert "hooks" not in handler, "Stop handlers must NOT have nested 'hooks' wrapper"
    assert handler.get("type") == "command"
    assert "enforce_tests_before_stop.py" in handler.get("command", "")
