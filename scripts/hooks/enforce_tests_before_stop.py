#!/usr/bin/env python3
"""
Stop Hook: enforce_tests_before_stop.py
Enforces that tests have passed since the last code modification before the agent stops.
Outputs JSON: {"decision": "continue" | "stop", "reason": "..."}
"""
import sys
import json
import os
from pathlib import Path

CODE_EXTENSIONS = {".py", ".sql", ".json", ".yaml", ".yml", ".md"}
IGNORE_DIRS = {".git", ".pytest_cache", "__pycache__", "artifacts", ".venv", "venv", ".idea", ".vscode"}


def get_latest_code_mtime(root_dir: Path) -> float:
    """Find the latest modification time among relevant source files."""
    latest_mtime = 0.0
    for root, dirs, files in os.walk(root_dir):
        # Skip ignored directories
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith(".agents")]
        for file in files:
            p = Path(root) / file
            if p.suffix in CODE_EXTENSIONS and p.name not in {".pytest_last_passed"}:
                try:
                    mtime = p.stat().st_mtime
                    if mtime > latest_mtime:
                        latest_mtime = mtime
                except OSError:
                    continue
    return latest_mtime


def evaluate_stop_condition(input_data: dict) -> dict:
    root_dir = Path.cwd()
    marker_file = root_dir / ".pytest_last_passed"

    if not marker_file.exists():
        return {
            "decision": "continue",
            "reason": "Run pytest before finishing."
        }

    try:
        marker_mtime = marker_file.stat().st_mtime
        latest_code_mtime = get_latest_code_mtime(root_dir)

        if latest_code_mtime > marker_mtime:
            return {
                "decision": "continue",
                "reason": "Run pytest before finishing."
            }

        return {
            "decision": "stop",
            "reason": "All unit tests have passed since the last code edit."
        }
    except Exception as exc:
        return {
            "decision": "continue",
            "reason": f"Run pytest before finishing. (Error checking test status: {str(exc)})"
        }


def main():
    try:
        raw_in = sys.stdin.read()
        if not raw_in.strip():
            data = {}
        else:
            data = json.loads(raw_in)
        result = evaluate_stop_condition(data)
    except Exception as exc:
        result = {
            "decision": "continue",
            "reason": f"Run pytest before finishing. ({str(exc)})"
        }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
