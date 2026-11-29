"""FastAPI backend for the quantitative agent platform."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from fastapi import Depends, FastAPI, Header, HTTPException, Request, UploadFile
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

_cors_origins = [
    o.strip()
    for o in os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if o.strip() and o.strip() != "*"
]
_cors_origin_regex = os.environ.get(
    "CORS_ORIGIN_REGEX",
    r"^https://([a-zA-Z0-9.-]+\.)?(azurestaticapps\.net|web\.app|firebaseapp\.com)$",
)

APP.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_cors_origin_regex,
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


def _get_trigger_token() -> str | None:
    return os.environ.get("SCHEDULER_AUTH_TOKEN") or os.environ.get("API_TRIGGER_TOKEN")


def require_trigger_auth(authorization: str = Header(default="")) -> None:
    expected = _get_trigger_token()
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


def _parse_natural_language_onboarding(text: str) -> Dict[str, Any]:
    """Deterministically parse Day-0 holdings and liquid cash from natural language."""
    holdings: list[dict[str, Any]] = []
    # Match patterns like: "10 INFY at 1500 with 1450 stop", "20 TCS @ 3700 SL 3550", "bought 15 SBIN at 800"
    pattern = re.compile(
        r"(?:bought|hold|holding|own)?\s*([0-9]+)\s+([A-Za-z][A-Za-z0-9.-]{1,19})\s*(?:@|at)\s*([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)"
        r"(?:\s*(?:,|and)?\s*(?:with\s+)?(?:stop(?:\s*loss)?\s*(?:at)?|sl)?\s*([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)\s*(?:stop(?:\s*loss)?|sl)?)?",
        re.IGNORECASE,
    )
    reserved_words = {"CASH", "RS", "INR", "AT", "WITH", "AND", "HOLD", "BOUGHT", "HAVE", "STOP", "SL"}
    for match in pattern.finditer(text):
        qty_raw, sym_raw, price_raw, stop_raw = match.groups()
        sym = sym_raw.upper()
        if sym in reserved_words:
            continue
        avg_price = float(price_raw.replace(",", ""))
        hard_stop = float(stop_raw.replace(",", "")) if stop_raw else round(avg_price * 0.95, 2)
        holdings.append({
            "symbol": sym,
            "quantity": int(qty_raw),
            "average_price": avg_price,
            "current_price": avg_price,
            "hard_stop_price": hard_stop,
            "sector": "GENERAL",
        })

    liquid_cash = 0.0
    cash_match = re.search(
        r"(?:₹|rs\.?|inr)?\s*([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)\s*(?:liquid\s+)?cash|"
        r"(?:liquid\s+)?cash\s*(?:of|:|=)?\s*(?:₹|rs\.?|inr)?\s*([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)",
        text,
        re.IGNORECASE,
    )
    if cash_match:
        cash_val = cash_match.group(1) or cash_match.group(2)
        if cash_val:
            liquid_cash = float(cash_val.replace(",", ""))

    return {
        "holdings": holdings,
        "cash": {"liquid_cash": liquid_cash, "stcg_tax_reserve": 0.0},
    }


async def _parse_natural_language_onboarding_llm(text: str) -> Dict[str, Any]:
    """Use Gemini (gemini-2.5-flash) to extract structured Day-0 holdings/cash from arbitrary natural language,
    with deterministic regex fallback if GEMINI_API_KEY is unset or unavailable.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        import httpx

        prompt = (
            "Extract the user's Day-0 Indian equity portfolio from the text below into strict JSON.\n"
            "Rules:\n"
            "- Do NOT perform arithmetic or invent numbers not stated by the user.\n"
            "- Return an object with keys: holdings (list of {symbol, quantity, average_price, hard_stop_price, sector}), "
            "liquid_cash (number), watchlist (list of ticker strings).\n"
            "- Use uppercase NSE ticker symbols (e.g., INFY, TCS, HDFCBANK). Default sector to 'GENERAL' and hard_stop_price to 0 if not stated.\n\n"
            f"User text:\n{text}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, json=body)
                resp.raise_for_status()
                raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw_text)
                holdings: list[dict[str, Any]] = []
                for item in parsed.get("holdings", []) or []:
                    sym = str(item.get("symbol", "")).strip().upper()
                    qty = int(item.get("quantity", 0) or 0)
                    avg_p = float(item.get("average_price", 0.0) or 0.0)
                    stop_p = float(item.get("hard_stop_price", 0.0) or 0.0)
                    if sym and qty > 0:
                        holdings.append({
                            "symbol": sym,
                            "quantity": qty,
                            "average_price": avg_p,
                            "current_price": float(item.get("current_price", avg_p) or avg_p),
                            "hard_stop_price": stop_p if stop_p > 0 else round(avg_p * 0.95, 2),
                            "sector": str(item.get("sector", "GENERAL") or "GENERAL"),
                        })
                liquid_cash = float(parsed.get("liquid_cash", 0.0) or 0.0)
                watchlist = [str(s).strip().upper() for s in (parsed.get("watchlist", []) or []) if str(s).strip()]
                if holdings or liquid_cash > 0 or watchlist:
                    return {
                        "holdings": holdings,
                        "cash": {"liquid_cash": liquid_cash, "stcg_tax_reserve": 0.0},
                        "watchlist": watchlist,
                        "parser": "gemini-2.5-flash",
                    }
        except Exception:
            pass

    fallback = _parse_natural_language_onboarding(text)
    fallback["parser"] = "regex-fallback"
    return fallback


@APP.post("/api/onboarding/import")
async def onboarding_import(request: Request):
    imported: Dict[str, Any] = {}
    content_type = request.headers.get("content-type", "").lower()

    if "multipart/form-data" in content_type:
        form = await request.form()
        file = form.get("file")
        if file is not None and hasattr(file, "read"):
            content = (await file.read()).decode("utf-8")
            filename = getattr(file, "filename", "") or ""
            if filename.lower().endswith(".csv"):
                imported = {"holdings": list(csv.DictReader(io.StringIO(content)))}
            else:
                imported = json.loads(content)
        else:
            raise HTTPException(status_code=400, detail="Provide JSON or CSV upload")
    elif "application/json" in content_type or not content_type:
        try:
            body = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="JSON payload must be an object")
        imported = body
    else:
        raise HTTPException(status_code=400, detail="Unsupported Content-Type; send JSON or multipart CSV")

    nl_text = str(imported.get("natural_language", "") or "").strip()
    if nl_text and not imported.get("holdings"):
        parsed_nl = await _parse_natural_language_onboarding_llm(nl_text)
        if not parsed_nl["holdings"] and float(parsed_nl["cash"]["liquid_cash"]) <= 0:
            raise HTTPException(
                status_code=400,
                detail="Could not parse holdings or cash. Example: 'I hold 10 INFY at 1500 with 1450 stop and ₹25,000 cash.'",
            )
        imported["holdings"] = parsed_nl["holdings"]
        if not imported.get("cash"):
            imported["cash"] = parsed_nl["cash"]
        if not imported.get("watchlist") and parsed_nl.get("watchlist"):
            imported["watchlist"] = parsed_nl["watchlist"]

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
    status = await portfolio_status()
    is_onboarded = bool(status.get("onboarding_complete", False))

    runs_dir = ROOT / "artifacts" / "runs"
    candidates = (
        sorted(runs_dir.glob("*/executive_report.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        if runs_dir.exists()
        else []
    )
    report = candidates[0].read_text(encoding="utf-8") if candidates else ""

    holdings_data: list[dict[str, Any]] = []
    paper_holdings_data: list[dict[str, Any]] = []
    paper_orders_data: list[dict[str, Any]] = []
    sector_weights: dict[str, float] = {}
    breaches_detected = 0
    liquid_cash = float(status.get("liquid_cash", 0.0) or 0.0)
    paper_cash = float(status.get("paper_cash", 0.0) or 0.0)
    stcg_tax_reserve = 0.0
    accrued_dividends = 0.0
    live_equity = liquid_cash
    paper_equity = paper_cash
    run_id = "UNINITIALIZED"

    if is_onboarded:
        run_id = candidates[0].parent.name if candidates else f"RUN-{datetime.now(timezone.utc).strftime('%Y%m%d')}"
        try:
            from ledger_db.engine import get_session
            from ledger_db import repositories as repo

            async with get_session() as session:
                real_snap = await repo.get_portfolio_snapshot(session, "real")
                paper_snap = await repo.get_portfolio_snapshot(session, "paper")
                tax_state = await repo.get_cash_and_tax_state(session)
                recent_trades = await repo.get_recent_trades(session, limit=25)

                if real_snap.get("cash") is not None:
                    liquid_cash = float(getattr(real_snap["cash"], "liquid_cash", liquid_cash) or 0.0)
                    accrued_dividends = float(getattr(real_snap["cash"], "accrued_dividends", 0.0) or 0.0)
                if tax_state:
                    stcg_tax_reserve = float(tax_state.get("stcg_tax_reserve", 0.0) or 0.0)

                real_rows = list(real_snap.get("holdings", []))
                total_real_val = sum(
                    float(getattr(h, "quantity", 0) or 0)
                    * float(getattr(h, "current_price", None) or getattr(h, "average_price", 0) or 0)
                    for h in real_rows
                )
                live_equity = round(total_real_val + liquid_cash, 2)

                for h in real_rows:
                    qty = int(getattr(h, "quantity", 0) or 0)
                    avg_p = float(getattr(h, "average_price", 0.0) or 0.0)
                    cur_p = float(getattr(h, "current_price", None) or avg_p)
                    stop_p = float(getattr(h, "hard_stop_price", 0.0) or 0.0)
                    sector = str(getattr(h, "sector", "GENERAL") or "GENERAL")
                    pos_val = qty * cur_p
                    weight = round((pos_val / live_equity) * 100.0, 2) if live_equity > 0 else 0.0
                    mtm = round((cur_p - avg_p) * qty, 2)
                    pnl_pct = round(((cur_p - avg_p) / avg_p) * 100.0, 2) if avg_p > 0 else 0.0
                    breached = stop_p > 0 and cur_p <= stop_p
                    flags: list[str] = []
                    if breached:
                        breaches_detected += 1
                        flags.append(f"Stop loss breached at ₹{cur_p:,.2f}")
                    if weight > 25.0:
                        flags.append(f"Single stock weight {weight:.2f}% exceeds 25% cap")
                    sector_weights[sector] = round(sector_weights.get(sector, 0.0) + weight, 2)
                    holdings_data.append({
                        "symbol": str(getattr(h, "symbol", "")),
                        "sector": sector,
                        "quantity": qty,
                        "average_price": avg_p,
                        "current_price": cur_p,
                        "hard_stop_price": stop_p,
                        "weight_pct": weight,
                        "mtm_pnl": mtm,
                        "pnl_pct": pnl_pct,
                        "status": "STOP_BREACHED" if breached else ("WARNING" if flags else "HEALTHY"),
                        "flags": flags,
                    })

                if paper_snap.get("cash") is not None:
                    paper_cash = float(getattr(paper_snap["cash"], "available_cash", paper_cash) or 0.0)
                paper_rows = list(paper_snap.get("holdings", []))
                total_paper_val = sum(
                    float(getattr(h, "quantity", 0) or 0)
                    * float(getattr(h, "current_price", None) or getattr(h, "average_price", 0) or 0)
                    for h in paper_rows
                )
                paper_equity = round(total_paper_val + paper_cash, 2)
                for ph in paper_rows:
                    qty = int(getattr(ph, "quantity", 0) or 0)
                    avg_p = float(getattr(ph, "average_price", 0.0) or 0.0)
                    cur_p = float(getattr(ph, "current_price", None) or avg_p)
                    stop_p = float(getattr(ph, "hard_stop_price", 0.0) or 0.0)
                    mtm = round((cur_p - avg_p) * qty, 2)
                    pnl_pct = round(((cur_p - avg_p) / avg_p) * 100.0, 2) if avg_p > 0 else 0.0
                    paper_holdings_data.append({
                        "symbol": str(getattr(ph, "symbol", "")),
                        "sector": str(getattr(ph, "sector", "GENERAL") or "GENERAL"),
                        "quantity": qty,
                        "average_price": avg_p,
                        "current_price": cur_p,
                        "hard_stop_price": stop_p,
                        "mtm_pnl": mtm,
                        "pnl_pct": pnl_pct,
                        "status": "STOP_BREACHED" if (stop_p > 0 and cur_p <= stop_p) else "HEALTHY",
                    })
                for po in recent_trades.get("paper_orders", []):
                    paper_orders_data.append({
                        "paper_order_id": str(getattr(po, "paper_order_id", "")),
                        "symbol": str(getattr(po, "symbol", "")),
                        "side": str(getattr(po, "side", "BUY")),
                        "quantity": int(getattr(po, "quantity", 0) or 0),
                        "price": float(getattr(po, "price", 0.0) or 0.0),
                        "stop_loss": float(getattr(po, "stop_loss", 0.0) or 0.0),
                        "target_price": float(getattr(po, "target_price", 0.0) or 0.0),
                        "order_timing_status": str(getattr(po, "order_timing_status", "QUEUED_NEXT_OPEN")),
                        "date": str(getattr(po, "created_at", "")),
                        "notes": str(getattr(po, "notes", "") or ""),
                    })
        except Exception:
            baseline = ROOT / "artifacts" / "onboarding" / "baseline.json"
            if baseline.exists():
                try:
                    bdata = json.loads(baseline.read_text(encoding="utf-8"))
                    liquid_cash = float(bdata.get("cash", {}).get("liquid_cash", liquid_cash) or 0.0)
                    paper_cash = float(bdata.get("paper_cash", {}).get("available_cash", paper_cash) or 0.0)
                    for item in bdata.get("holdings", []):
                        qty = int(item.get("quantity", 0) or 0)
                        avg_p = float(item.get("average_price", 0.0) or 0.0)
                        cur_p = float(item.get("current_price", avg_p) or avg_p)
                        stop_p = float(item.get("hard_stop_price", 0.0) or 0.0)
                        holdings_data.append({
                            "symbol": str(item.get("symbol", "")).upper(),
                            "sector": str(item.get("sector", "GENERAL")),
                            "quantity": qty,
                            "average_price": avg_p,
                            "current_price": cur_p,
                            "hard_stop_price": stop_p,
                            "weight_pct": 0.0,
                            "mtm_pnl": round((cur_p - avg_p) * qty, 2),
                            "pnl_pct": round(((cur_p - avg_p) / avg_p) * 100.0, 2) if avg_p > 0 else 0.0,
                            "status": "STOP_BREACHED" if (stop_p > 0 and cur_p <= stop_p) else "HEALTHY",
                            "flags": [],
                        })
                    live_equity = round(sum(h["quantity"] * h["current_price"] for h in holdings_data) + liquid_cash, 2)
                    paper_equity = paper_cash
                except Exception:
                    pass

    return {
        "onboarding_complete": is_onboarded,
        "status": "INITIALIZED" if is_onboarded else "ONBOARDING_REQUIRED",
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scorecard": {
            "live_equity": live_equity,
            "paper_equity": paper_equity,
            "nifty_level": 0.0,
            "nifty_change_pct": 0.0,
            "liquid_cash": liquid_cash,
            "accrued_dividends": accrued_dividends,
            "stcg_tax_reserve": stcg_tax_reserve,
            "fii_dii_strip": {
                "date": datetime.now(timezone.utc).date().isoformat(),
                "fii_cash_net": 0.0,
                "dii_cash_net": 0.0,
                "combined_flow": 0.0,
                "source_url": "https://www.nseindia.com/reports/fii-dii",
            },
            "equity_curve": [],
        },
        "risk_matrix": {
            "holdings": holdings_data,
            "breaches_detected": breaches_detected,
            "sector_weights": sector_weights,
        },
        "correlation_matrix": {
            "alerts": [],
            "pairs": [],
        },
        "promoter_pledge_snapshot": [],
        "performance_60d": {
            "sessions": 60,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "max_drawdown": 0.0,
            "sharpe_ratio": 0.0,
            "executed_setups_avg_score": 0.0,
            "rejected_setups_avg_score": 0.0,
            "rubric_breakdown": [],
            "monte_carlo_distribution": [],
        },
        "paper_portfolio": {
            "available_cash": paper_cash,
            "starting_capital": 100000.0 if is_onboarded else 0.0,
            "total_valuation": paper_equity,
            "holdings": paper_holdings_data,
            "past_orders": paper_orders_data,
        },
        "recommendations": {
            "cut_actions": [],
            "add_on_setups": [],
        },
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
    qty_map = payload.get("holding_quantity_map")
    if qty_map is None:
        qty_map = {}
        try:
            from ledger_db.engine import get_session
            from ledger_db import repositories as repo

            async with get_session() as session:
                rows = await repo.get_holdings(session, "real")
                qty_map = {str(getattr(r, "symbol", "")).upper(): int(getattr(r, "quantity", 0) or 0) for r in rows}
        except Exception:
            qty_map = {}
    result = await invoke_ledger_intake(message, qty_map)
    if isinstance(result, dict) and result.get("batch_id"):
        try:
            result["hitl_token"] = mint_hitl_token(result["batch_id"])
        except Exception:
            pass
    return result


def _ist_to_utc_cron(hour_ist: int, minute_ist: int, days: str = "1-5") -> str:
    if not (0 <= hour_ist <= 23 and 0 <= minute_ist <= 59):
        raise ValueError("hour must be 0-23 and minute must be 0-59")
    total_ist_min = hour_ist * 60 + minute_ist
    total_utc_min = (total_ist_min - 330) % (24 * 60)
    utc_hour, utc_min = divmod(total_utc_min, 60)
    return f"{utc_min} {utc_hour} * * {days}"


def _utc_cron_to_ist(cron_expr: str) -> dict[str, Any]:
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        return {"hour": 16, "minute": 5, "days": "1-5"}
    utc_min, utc_hour, _, _, days = parts
    total_utc_min = int(utc_hour) * 60 + int(utc_min)
    total_ist_min = (total_utc_min + 330) % (24 * 60)
    ist_hour, ist_min = divmod(total_ist_min, 60)
    return {"hour": ist_hour, "minute": ist_min, "days": days}


async def _get_azure_arm_token() -> str:
    import httpx

    resource = "https://management.azure.com/"
    identity_endpoint = os.environ.get("IDENTITY_ENDPOINT")
    identity_header = os.environ.get("IDENTITY_HEADER")
    async with httpx.AsyncClient(timeout=10.0) as client:
        if identity_endpoint and identity_header:
            resp = await client.get(
                identity_endpoint,
                params={"api-version": "2019-08-01", "resource": resource},
                headers={"X-IDENTITY-HEADER": identity_header},
            )
        else:
            resp = await client.get(
                "http://169.254.169.254/metadata/identity/oauth2/token",
                params={"api-version": "2018-02-01", "resource": resource},
                headers={"Metadata": "true"},
            )
        resp.raise_for_status()
        return resp.json()["access_token"]


def _azure_job_arm_url() -> str | None:
    sub = os.environ.get("AZURE_SUBSCRIPTION_ID", "").strip()
    rg = os.environ.get("AZURE_RESOURCE_GROUP", "").strip()
    job = os.environ.get("AZURE_SCHEDULER_JOB_NAME", "").strip()
    if not (sub and rg and job):
        return None
    return (
        f"https://management.azure.com/subscriptions/{sub}/resourceGroups/{rg}"
        f"/providers/Microsoft.App/jobs/{job}?api-version=2024-03-01"
    )


@APP.get("/api/scheduler/schedule")
async def get_scheduler_schedule():
    url = _azure_job_arm_url()
    if not url:
        return {
            "configured": False,
            "mode": "local",
            "timezone": "Asia/Kolkata",
            "hour": 16,
            "minute": 5,
            "days": "1-5",
            "cron_utc": "35 10 * * 1-5",
        }
    import httpx

    try:
        token = await _get_azure_arm_token()
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})
            resp.raise_for_status()
            data = resp.json()
        cron_utc = (
            data.get("properties", {})
            .get("configuration", {})
            .get("scheduleTriggerConfig", {})
            .get("cronExpression", "35 10 * * 1-5")
        )
        ist = _utc_cron_to_ist(cron_utc)
        return {
            "configured": True,
            "mode": "azure_container_app_job",
            "timezone": "Asia/Kolkata",
            "hour": ist["hour"],
            "minute": ist["minute"],
            "days": ist["days"],
            "cron_utc": cron_utc,
        }
    except Exception as exc:
        return {
            "configured": False,
            "mode": "github_actions_cron",
            "timezone": "Asia/Kolkata",
            "hour": 16,
            "minute": 5,
            "days": "1-5",
            "cron_utc": "35 10 * * 1-5",
            "note": f"ACA Job Managed Identity unavailable ({type(exc).__name__}); using GitHub Actions cron.",
        }


@APP.put("/api/scheduler/schedule")
async def update_scheduler_schedule(payload: Dict[str, Any], _: None = Depends(require_trigger_auth)):
    if not _get_trigger_token():
        raise HTTPException(status_code=503, detail="SCHEDULER_AUTH_TOKEN is not configured")
    url = _azure_job_arm_url()
    if not url:
        raise HTTPException(status_code=503, detail="Azure scheduler job environment variables not configured")

    try:
        hour = int(payload.get("hour"))
        minute = int(payload.get("minute"))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Valid integer hour (0-23) and minute (0-59) are required") from exc
    days = str(payload.get("days", "1-5")).strip() or "1-5"
    try:
        cron_utc = _ist_to_utc_cron(hour, minute, days)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    import httpx

    try:
        token = await _get_azure_arm_token()
        patch_body = {
            "properties": {
                "configuration": {
                    "scheduleTriggerConfig": {
                        "cronExpression": cron_utc,
                    }
                }
            }
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.patch(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=patch_body,
            )
            resp.raise_for_status()
        return {
            "status": "UPDATED",
            "timezone": "Asia/Kolkata",
            "hour": hour,
            "minute": minute,
            "days": days,
            "cron_utc": cron_utc,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to update Azure scheduler job: {exc}") from exc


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
