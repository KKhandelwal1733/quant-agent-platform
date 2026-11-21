#!/usr/bin/env python3
"""
PostToolUse Hook: append_audit_trace.py
Appends {timestamp, toolName, toolArgs, resultSha256} to artifacts/audit_logs/run_<date>.jsonl.
Outputs empty JSON object `{}` on stdout.
"""
import sys
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path


def append_audit_trace(input_data: dict) -> dict:
    tool_call = input_data.get("toolCall", {})
    tool_name = tool_call.get("name", "unknown_tool")
    tool_args = tool_call.get("args", {})

    # Compute resultSha256 based on result/error/args
    payload_to_hash = json.dumps({
        "toolCall": tool_call,
        "error": input_data.get("error", ""),
        "stepIdx": input_data.get("stepIdx", 0)
    }, sort_keys=True, separators=(',', ':')).encode("utf-8")

    result_sha256 = hashlib.sha256(payload_to_hash).hexdigest()

    now = datetime.now(timezone.utc)
    date_str = now.strftime("%Y-%m-%d")
    timestamp_str = now.isoformat()

    trace_entry = {
        "timestamp": timestamp_str,
        "toolName": tool_name,
        "toolArgs": tool_args,
        "resultSha256": result_sha256
    }

    # Determine audit directory
    workspace_dir = Path.cwd()
    audit_dir = workspace_dir / "artifacts" / "audit_logs"
    audit_dir.mkdir(parents=True, exist_ok=True)

    log_file = audit_dir / f"run_{date_str}.jsonl"
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(trace_entry) + "\n")

    return {}


def main():
    try:
        raw_in = sys.stdin.read()
        if not raw_in.strip():
            data = {}
        else:
            data = json.loads(raw_in)
        result = append_audit_trace(data)
    except Exception:
        result = {}
    print(json.dumps(result))


if __name__ == "__main__":
    main()
