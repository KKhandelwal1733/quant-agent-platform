"""Deterministic calendar, valuation, rubric, ticket, and citation helpers."""

from __future__ import annotations

from datetime import date
import logging
import os
from typing import Any, Dict, List, Optional, Tuple
import uuid

from agents.daily_audit.state import DailyAuditState

logger = logging.getLogger("agents.daily_audit.helpers")


async def is_nse_market_holiday(target_date: date) -> Tuple[bool, Optional[str]]:
    """
    Check if target_date is a weekend or official NSE holiday using dynamic database calendar.
    Auto-syncs current year's calendar if exchange_holidays has no rows for target year.
    Returns (is_closed: bool, reason: Optional[str]).
    """
    if target_date.weekday() in (5, 6):
        return True, "Weekend Closure (Saturday/Sunday)"

    if not os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TEST_DATABASE_URL"):
        try:
            from ledger_db.engine import get_session
            from ledger_db import repositories as repo

            async with get_session() as session:
                count = await repo.count_exchange_holidays(session, "NSE", target_date.year)
                if count == 0:
                    from mcp_servers.market_data_mcp.server import sync_exchange_holidays

                    res = sync_exchange_holidays("NSE", year=target_date.year)
                    if res.get("holidays"):
                        await repo.upsert_exchange_holidays(session, res["holidays"])
                return await repo.is_market_closed(session, "NSE", target_date)
        except Exception as exc:
            logger.debug("Database dynamic holiday check skipped/offline: %s", exc)

    try:
        from mcp_servers.market_data_mcp.server import sync_exchange_holidays

        res = sync_exchange_holidays("NSE", year=target_date.year)
        target_str = target_date.strftime("%Y-%m-%d")
        for h in res.get("holidays", []):
            if h.get("holiday_date") == target_str:
                if h.get("session_type") == "FULL_CLOSURE":
                    return True, h.get("description", "Exchange Holiday")
                if h.get("session_type") == "SPECIAL_SESSION":
                    return False, f"Special Trading Session: {h.get('description')}"
    except Exception as exc:
        logger.debug("market_data_mcp holiday sync error: %s", exc)

    return False, None


def is_nse_market_holiday_sync(target_date: date) -> bool:
    """Synchronous fallback check for weekends and known standard holidays."""
    if target_date.weekday() in (5, 6):
        return True
    try:
        from mcp_servers.market_data_mcp.server import sync_exchange_holidays

        res = sync_exchange_holidays("NSE", year=target_date.year)
        target_str = target_date.strftime("%Y-%m-%d")
        for h in res.get("holidays", []):
            if h.get("holiday_date") == target_str and h.get("session_type") == "FULL_CLOSURE":
                return True
    except Exception:
        pass
    return False


def compute_holdings_valuation(holdings: List[Dict[str, Any]]) -> Tuple[float, float]:
    """Compute (market_value, unrealized_mtm) across holdings deterministically."""
    val = 0.0
    mtm = 0.0
    for h in holdings:
        qty = float(h.get("quantity", h.get("qty", 0)))
        current_p = float(h.get("current_price", h.get("price", 0.0)))
        avg_p = float(h.get("average_price", current_p))
        val += qty * current_p
        mtm += (current_p - avg_p) * qty
    return round(val, 2), round(mtm, 2)


def evaluate_100pt_rubric(
    setup: Dict[str, Any],
    outcome: str = "EXECUTED",
    rejection_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Evaluate 100-Point Trade Quality Score for BOTH executed and rejected setups
    across 4 pillars (Trend, Volume, Risk-Reward, Catalyst; max 25.0 each).
    """
    sym = setup.get("symbol", setup.get("ticker", "UNKNOWN"))
    setup_id = setup.get("setup_id", f"SETUP-{sym}-{uuid.uuid4().hex[:6].upper()}")

    trend_score = float(setup.get("trend_score", 0.0))
    if trend_score <= 0.0:
        p_above_200 = setup.get("price_above_200dma", True)
        p_above_50 = setup.get("price_above_50dma", True)
        ma_alignment = setup.get("ma_aligned", True)
        t_calc = (10.0 if p_above_200 else 0.0) + (8.0 if p_above_50 else 0.0) + (7.0 if ma_alignment else 0.0)
        trend_score = min(25.0, t_calc)

    volume_score = float(setup.get("volume_score", 0.0))
    if volume_score <= 0.0:
        vol_ratio = float(setup.get("volume_ratio", 1.6))
        v_calc = (12.0 if vol_ratio >= 2.0 else (8.0 if vol_ratio >= 1.5 else 4.0)) + 8.0 + 5.0
        volume_score = min(25.0, v_calc)

    rr_score = float(setup.get("risk_reward_score", 0.0))
    if rr_score <= 0.0:
        entry = float(setup.get("entry_price", setup.get("entry", 100.0)))
        stop = float(setup.get("stop_loss", setup.get("stop", 95.0)))
        target = float(setup.get("target_price", setup.get("target", 115.0)))
        risk = abs(entry - stop)
        reward = abs(target - entry)
        rr_ratio = reward / risk if risk > 0 else 0.0
        stop_pct = (risk / entry) * 100.0 if entry > 0 else 5.0

        r_pts = 15.0 if rr_ratio >= 2.50 else (10.0 if rr_ratio >= 1.80 else 4.0)
        s_pts = 10.0 if stop_pct <= 3.0 else (6.0 if stop_pct <= 5.0 else 2.0)
        rr_score = min(25.0, r_pts + s_pts)

    catalyst_score = float(setup.get("catalyst_score", 0.0))
    if catalyst_score <= 0.0:
        has_pat_growth = setup.get("pat_growth_gt_20", True)
        low_pledge = setup.get("promoter_pledge_low", True)
        inst_inflow = setup.get("institutional_inflow", True)
        c_calc = (10.0 if has_pat_growth else 5.0) + (5.0 if low_pledge else 0.0) + (10.0 if inst_inflow else 5.0)
        catalyst_score = min(25.0, c_calc)

    total_score = round(min(100.0, trend_score + volume_score + rr_score + catalyst_score), 2)

    return {
        "setup_id": setup_id,
        "symbol": sym,
        "setup_type": outcome,
        "trend_score": round(trend_score, 1),
        "volume_score": round(volume_score, 1),
        "risk_reward_score": round(rr_score, 1),
        "catalyst_score": round(catalyst_score, 1),
        "total_score": total_score,
        "rejection_reason": rejection_reason if outcome == "REJECTED" else None,
        "evaluator_notes": f"Scored across 4 quantitative pillars. Outcome: {outcome}.",
    }


def format_bracket_ticket(setup: Dict[str, Any], state: DailyAuditState) -> Dict[str, Any]:
    """Format executable order ticket strictly adhering to trader-broker format."""
    sym = setup.get("symbol", setup.get("ticker", "UNKNOWN"))
    qty = int(setup.get("position_size_shares", setup.get("quantity", 1)))
    entry = float(setup.get("entry_price", setup.get("entry", 0.0)))
    stop = float(setup.get("stop_loss", setup.get("stop", 0.0)))
    target = float(setup.get("target_price", setup.get("target", 0.0)))
    trailing_offset = float(setup.get("trailing_stop_offset", round(abs(entry - stop) * 0.5, 2)))
    risk_amount = round(abs(entry - stop) * qty, 2)
    risk_pct = float(setup.get("risk_pct", 1.0))
    weight_pct = float(setup.get("weight_pct", 10.0))

    ticket_id = f"TICKET-{sym}-{uuid.uuid4().hex[:8].upper()}"

    formatted_text = (
        f"Ticket ID: {ticket_id}\n"
        f"Symbol: {sym}\n"
        f"Action: BUY\n"
        f"Order Type: LIMIT\n"
        f"Quantity: {qty}\n"
        f"Entry Limit Price: ₹{entry:.2f}\n"
        f"Hard Stop Price: ₹{stop:.2f}\n"
        f"Profit Target: ₹{target:.2f}\n"
        f"Trailing Offset: ₹{trailing_offset:.2f}\n"
        f"Trade Risk: ₹{risk_amount:.2f} ({risk_pct:.2f}%)\n"
        f"Post-Trade Weight: {weight_pct:.2f}%"
    )

    return {
        "ticket_id": ticket_id,
        "symbol": sym,
        "action": "BUY",
        "side": "BUY",
        "order_type": "LIMIT",
        "entry_order_type": "LIMIT",
        "quantity": qty,
        "entry_price": entry,
        "hard_stop_price": stop,
        "target_price": target,
        "trailing_stop_offset": trailing_offset,
        "trade_risk": risk_amount,
        "risk_pct": risk_pct,
        "weight_pct": weight_pct,
        "formatted_text": formatted_text,
    }


def _extract_verified_citations(state: DailyAuditState) -> List[Dict[str, str]]:
    """Collect grounded source_url + content_sha256 citations from deterministic state."""
    citations: List[Dict[str, str]] = []
    for bucket_name in ("fii_dii_flows", "promoter_snapshots", "corporate_actions", "governance_flags"):
        for item in state.get(bucket_name) or []:
            if not isinstance(item, dict):
                continue
            url = str(item.get("source_url") or "").strip()
            sha = str(item.get("content_sha256") or "").strip()
            if url and len(sha) == 64:
                citations.append({
                    "category": bucket_name,
                    "symbol": str(item.get("symbol") or item.get("ticker") or "MARKET"),
                    "source_url": url,
                    "content_sha256": sha,
                })
    for finding in state.get("web_search_findings") or []:
        if not isinstance(finding, dict):
            continue
        syms = ",".join(str(s) for s in (finding.get("symbols") or [])) or "MARKET"
        for cite in finding.get("citations") or []:
            if not isinstance(cite, dict):
                continue
            url = str(cite.get("source_url") or "").strip()
            sha = str(cite.get("content_sha256") or "").strip()
            if url and len(sha) == 64:
                citations.append({
                    "category": "web_search_findings",
                    "symbol": syms,
                    "source_url": url,
                    "content_sha256": sha,
                })
    return citations
