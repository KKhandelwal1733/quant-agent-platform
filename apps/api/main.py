"""FastAPI backend for the quantitative agent platform."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from langgraph.types import Command

from agents.daily_audit_graph import compile_daily_audit_graph
from agents.ledger_intake_graph import invoke_ledger_intake
from mcp_servers.ledger_mcp.server import commit_execution_batch
from apps.api.security import mint_hitl_token, verify_hitl_token


ROOT = Path(__file__).resolve().parents[2]
APP = FastAPI(title="Quant Agent Platform", version="1.0.0")
APP.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

EXCEL_TABS = [
    "Current_Holdings",
    "Active_GTT_&_Cash",
    "Real_Trade_Log_&_Monthly_PnL",
    "Paper_Holdings",
    "Paper_Order_Journal",
    "Monthly_Performance_&_Benchmark",
    "Daily_Strategy_Feedback",
    "Trade_Quality_Audit",
    "Missed_Opportunity_Register",
    "Strategy_Learning_&_Rules",
    "60_Day_Model_Performance",
]


def require_trigger_auth(authorization: str = Header(default="")) -> None:
    expected = os.environ.get("API_TRIGGER_TOKEN")
    if expected:
        if not authorization.startswith("Bearer ") or not hmac.compare_digest(authorization[7:], expected):
            raise HTTPException(status_code=401, detail="Unauthorized")


@APP.post("/api/onboarding/import")
async def onboarding_import(file: UploadFile | None = None, payload: Dict[str, Any] | None = None):
    imported: Dict[str, Any] = {}
    if file is not None:
        content = (await file.read()).decode("utf-8")
        if file.filename and file.filename.lower().endswith(".csv"):
            imported = {"holdings": list(csv.DictReader(io.StringIO(content)))}
        else:
            imported = json.loads(content)
    elif payload is not None:
        imported = payload
    else:
        raise HTTPException(status_code=400, detail="Provide JSON or CSV upload")

    holdings = imported.get("holdings", [])
    cash = imported.get("cash", {"liquid_cash": 2603.0})
    gtts = imported.get("gtts", [])
    tax = imported.get("tax", {"stcg_tax_reserve": 0.0, "stcl_pool": 0.0, "net_realized_gain": 608.44})
    imported.update({"holdings": holdings, "cash": cash, "gtts": gtts, "tax": tax})
    out = ROOT / "artifacts" / "onboarding"
    out.mkdir(parents=True, exist_ok=True)
    (out / "baseline.json").write_text(json.dumps(imported, indent=2), encoding="utf-8")
    return {"status": "IMPORTED", "holdings_count": len(holdings), "gtt_count": len(gtts), "tax": tax}


@APP.get("/api/runs/latest")
async def latest_run():
    runs_dir = ROOT / "artifacts" / "runs"
    candidates = sorted(runs_dir.glob("*/executive_report.md"), key=lambda p: p.stat().st_mtime, reverse=True) if runs_dir.exists() else []
    report = candidates[0].read_text(encoding="utf-8") if candidates else ""
    return {
        "run_id": "LATEST-DISK-RUN",
        "scorecard": {},
        "risk_matrix": {},
        "correlation_matrix": {},
        "promoter_pledge_snapshot": [],
        "markdown_report": report,
    }


@APP.get("/api/audit/{run_id}")
async def audit_run(run_id: str):
    audit_dir = ROOT / "artifacts" / "audit_logs"
    matches = list(audit_dir.glob("*.jsonl")) if audit_dir.exists() else []
    sha = hashlib.sha256()
    found = []
    for path in matches:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line:
                sha.update((line + "\n").encode())
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if record.get("run_id") == run_id:
                    found.append(record)
    return {"run_id": run_id, "sha256": sha.hexdigest(), "records": found}


@APP.get("/api/export/excel")
async def export_excel():
    wb = Workbook()
    wb.remove(wb.active)
    headers = {
        "Current_Holdings": ["Symbol", "Sector", "Quantity", "Average Price", "Current Price", "Hard Stop", "Target"],
        "Active_GTT_&_Cash": ["Order ID", "Symbol", "Trigger", "Limit", "Quantity", "Side", "Status", "Cash"],
        "Real_Trade_Log_&_Monthly_PnL": ["Trade ID", "Symbol", "Side", "Quantity", "Execution Price", "Net Amount", "Month P&L"],
        "Paper_Holdings": ["Symbol", "Quantity", "Average Price", "Current Price", "Hard Stop", "Sector"],
        "Paper_Order_Journal": ["Paper Order ID", "Symbol", "Side", "Quantity", "Price", "Timing Status"],
        "Monthly_Performance_&_Benchmark": ["Year", "Month", "Starting Equity", "Ending Equity", "Net P&L", "Benchmark"],
        "Daily_Strategy_Feedback": ["Date", "Regime", "Feedback", "Strengths", "Weaknesses", "Adjustments"],
        "Trade_Quality_Audit": ["Setup ID", "Symbol", "Outcome", "Trend", "Volume", "R:R", "Catalyst", "Total"],
        "Missed_Opportunity_Register": ["Symbol", "Signal Date", "Trigger Price", "Potential Gain", "Rejection Filter"],
        "Strategy_Learning_&_Rules": ["Rule Code", "Version", "Name", "Description", "Active"],
        "60_Day_Model_Performance": ["As Of Date", "Win Rate", "Profit Factor", "Max Drawdown", "Sharpe", "Trades"],
    }
    for tab in EXCEL_TABS:
        ws = wb.create_sheet(tab)
        ws.append(headers[tab])

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    return StreamingResponse(
        bio,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=quant_platform_export.xlsx"},
    )


@APP.post("/api/runs/trigger")
async def trigger_run(payload: Dict[str, Any] | None = None, _: None = Depends(require_trigger_auth)):
    state = payload or {}
    app = compile_daily_audit_graph()
    thread_id = state.get("thread_id") or f"api-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    result = await app.ainvoke(state, config={"configurable": {"thread_id": thread_id}})
    return {"thread_id": thread_id, "status": "TRIGGERED", "result": result}


@APP.post("/api/intake/chat")
async def intake_chat(payload: Dict[str, Any]):
    message = str(payload.get("message", "")).strip()
    if not message:
        raise HTTPException(status_code=400, detail="message is required")
    result = await invoke_ledger_intake(message, payload.get("holding_quantity_map"))
    return result


@APP.post("/api/intake/commit")
async def intake_commit(payload: Dict[str, Any]):
    batch_id = str(payload.get("batch_id", "")).strip()
    token = str(payload.get("hitl_token", "")).strip()
    if not batch_id:
        raise HTTPException(status_code=400, detail="batch_id is required")
    if not verify_hitl_token(batch_id, token):
        raise HTTPException(status_code=401, detail="Invalid or expired HMAC HITL token")
    try:
        result = await commit_execution_batch(batch_id=batch_id, hitl_token=token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    daily_app = compile_daily_audit_graph()
    resumed = await daily_app.ainvoke(
        Command(resume={"approved": True, "token": token}),
        config={"configurable": {"thread_id": str(payload.get("thread_id", "api-daily-audit"))}},
    )
    return {"commit": result, "daily_audit_resume": resumed}


app = APP
