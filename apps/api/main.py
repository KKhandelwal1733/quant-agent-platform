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


@APP.get("/api/portfolio/status")
async def portfolio_status():
    """Returns onboarding status and high-level portfolio counts."""
    try:
        from ledger_db.engine import get_session
        from ledger_db import repositories as repo
        async with get_session() as session:
            return await repo.get_portfolio_onboarding_status(session)
    except Exception:
        baseline = ROOT / "artifacts" / "onboarding" / "baseline.json"
        if baseline.exists():
            try:
                data = json.loads(baseline.read_text(encoding="utf-8"))
                holdings = data.get("holdings", [])
                cash = data.get("cash", {})
                is_comp = len(holdings) > 0 or float(cash.get("liquid_cash", 0.0)) > 0
                return {
                    "onboarding_complete": is_comp,
                    "status": "INITIALIZED" if is_comp else "ONBOARDING_REQUIRED",
                    "holdings_count": len(holdings),
                    "liquid_cash": float(cash.get("liquid_cash", 0.0)),
                    "paper_cash": float(data.get("paper_cash", {}).get("available_cash", 100000.0)),
                }
            except Exception:
                pass
        return {
            "onboarding_complete": False,
            "status": "ONBOARDING_REQUIRED",
            "holdings_count": 0,
            "liquid_cash": 0.0,
            "paper_cash": 0.0,
        }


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
    cash = imported.get("cash", {"liquid_cash": 0.0, "stcg_tax_reserve": 0.0})
    gtts = imported.get("gtts", [])
    tax = imported.get("tax", {"stcg_tax_reserve": 0.0, "stcl_pool": 0.0, "net_realized_gain": 0.0})
    paper_cash = imported.get("paper_cash", {"available_cash": float(imported.get("starting_paper_capital", 100000.0))})
    watchlist = imported.get("watchlist", [])
    strategy_rules = imported.get("strategy_rules", imported.get("rules", []))
    accrued_dividends = imported.get("accrued_dividends", {})

    imported.update({
        "holdings": holdings,
        "cash": cash,
        "gtts": gtts,
        "tax": tax,
        "paper_cash": paper_cash,
        "watchlist": watchlist,
        "strategy_rules": strategy_rules,
        "accrued_dividends": accrued_dividends,
    })

    # Atomic DB persistence if available
    db_result = {}
    try:
        from ledger_db.engine import get_session
        from ledger_db import repositories as repo
        async with get_session() as session:
            db_result = await repo.atomic_import_onboarding(session, imported)
    except Exception as exc:
        db_result = {"db_status": "SKIPPED_OR_OFFLINE", "error": str(exc)}

    out = ROOT / "artifacts" / "onboarding"
    out.mkdir(parents=True, exist_ok=True)
    (out / "baseline.json").write_text(json.dumps(imported, indent=2), encoding="utf-8")

    return {
        "status": "IMPORTED",
        "onboarding_complete": True,
        "holdings_count": len(holdings),
        "gtt_count": len(gtts),
        "tax": tax,
        "db": db_result,
    }


@APP.get("/api/runs/latest")
async def latest_run():
    # Verify onboarding status
    status = await portfolio_status()
    if not status.get("onboarding_complete"):
        return {
            "onboarding_complete": False,
            "status": "ONBOARDING_REQUIRED",
            "run_id": None,
            "scorecard": {},
            "risk_matrix": {},
            "correlation_matrix": {},
            "promoter_pledge_snapshot": [],
            "markdown_report": "# Onboarding Required\n\nNo portfolio runs available. Please complete Day-0 onboarding via `/api/onboarding/import`.",
        }

    runs_dir = ROOT / "artifacts" / "runs"
    candidates = sorted(runs_dir.glob("*/executive_report.md"), key=lambda p: p.stat().st_mtime, reverse=True) if runs_dir.exists() else []
    report = candidates[0].read_text(encoding="utf-8") if candidates else ""
    return {
        "onboarding_complete": True,
        "status": "INITIALIZED",
        "run_id": "LATEST-DISK-RUN",
        "scorecard": {},
        "risk_matrix": {},
        "correlation_matrix": {},
        "promoter_pledge_snapshot": [],
        "markdown_report": report,
    }


@APP.get("/api/calendar/holidays")
async def get_calendar_holidays(exchange: str = "NSE", year: int | None = None):
    try:
        from ledger_db.engine import get_session
        from ledger_db import repositories as repo
        async with get_session() as session:
            holidays = await repo.list_exchange_holidays(session, exchange=exchange, year=year)
            return [
                {
                    "exchange": h.exchange,
                    "holiday_date": h.holiday_date.isoformat(),
                    "session_type": h.session_type.value if hasattr(h.session_type, "value") else str(h.session_type),
                    "description": h.description,
                    "source_url": h.source_url,
                    "content_sha256": h.content_sha256,
                    "is_user_override": h.is_user_override,
                    "updated_at": h.updated_at.isoformat() if h.updated_at else None,
                }
                for h in holidays
            ]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Database error: {exc}")


@APP.post("/api/calendar/holidays")
async def create_calendar_holiday(payload: Dict[str, Any]):
    holiday_date_str = payload.get("holiday_date")
    if not holiday_date_str:
        raise HTTPException(status_code=400, detail="holiday_date is required (YYYY-MM-DD)")
    try:
        h_date = datetime.strptime(holiday_date_str, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="holiday_date must be in YYYY-MM-DD format")

    rec = {
        "exchange": str(payload.get("exchange", "NSE")).upper(),
        "holiday_date": h_date,
        "session_type": str(payload.get("session_type", "FULL_CLOSURE")).upper(),
        "description": str(payload.get("description", "Manual User Override")),
        "source_url": payload.get("source_url"),
        "content_sha256": payload.get("content_sha256"),
        "is_user_override": True,
    }

    try:
        from ledger_db.engine import get_session
        from ledger_db import repositories as repo
        async with get_session() as session:
            count = await repo.upsert_exchange_holidays(session, [rec])
        return {"status": "SUCCESS", "upserted": count, "holiday": {**rec, "holiday_date": h_date.isoformat()}}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@APP.post("/api/calendar/holidays/sync")
async def sync_calendar_holidays_endpoint(exchange: str = "NSE", year: int | None = None):
    try:
        from mcp_servers.market_data_mcp.server import sync_exchange_holidays
        from ledger_db.engine import get_session
        from ledger_db import repositories as repo

        result = await sync_exchange_holidays(exchange=exchange, year=year)
        if not result.get("success"):
            raise HTTPException(status_code=502, detail=result.get("error", "Failed to sync holidays from official exchange"))

        records = []
        for h in result.get("holidays", []):
            records.append({
                "exchange": h["exchange"],
                "holiday_date": datetime.strptime(h["holiday_date"], "%Y-%m-%d").date(),
                "session_type": h["session_type"],
                "description": h["description"],
                "source_url": h.get("source_url"),
                "content_sha256": h.get("content_sha256"),
                "is_user_override": False,
            })

        async with get_session() as session:
            upserted = await repo.upsert_exchange_holidays(session, records)

        return {
            "status": "SYNCED",
            "exchange": exchange,
            "year": year,
            "count": len(records),
            "upserted": upserted,
            "source_url": result.get("source_url"),
            "content_sha256": result.get("content_sha256"),
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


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
