"""Run-to-completion entrypoint for Azure Container Apps Scheduled Job (4:05 PM IST Mon-Fri)."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_repo_root = Path(__file__).resolve().parents[1]
for p in (
    _repo_root,
    _repo_root / "packages" / "contracts" / "src",
    _repo_root / "packages" / "ledger_db" / "src",
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from agents.daily_audit_graph import compile_daily_audit_graph  # noqa: E402
from ledger_db.engine import load_env_files  # noqa: E402


async def run_once() -> dict:
    load_env_files()
    app = compile_daily_audit_graph()
    thread_id = f"aca-job-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    result = await app.ainvoke({}, config={"configurable": {"thread_id": thread_id}})
    summary = {
        "thread_id": thread_id,
        "run_id": result.get("run_id") if isinstance(result, dict) else None,
        "session_status": result.get("session_status") if isinstance(result, dict) else None,
    }
    print(json.dumps(summary))
    return summary


def main() -> None:
    asyncio.run(run_once())


if __name__ == "__main__":
    main()
