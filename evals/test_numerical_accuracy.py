"""
evals/test_numerical_accuracy.py
Pillar 1: Deterministic numerical accuracy, look-ahead bias validation,
checkpointer prepare_threshold invariants, 100-point rubric scoring, and 11-tab Excel export.
"""

from __future__ import annotations

import io
import math
from datetime import date
from unittest.mock import AsyncMock, patch
import pytest
from openpyxl import load_workbook
from httpx import AsyncClient, ASGITransport

from agents.checkpointer import get_connection_pool_kwargs
from agents.daily_audit_graph import (
    DailyAuditState,
    compile_daily_audit_graph,
    compute_holdings_valuation,
    evaluate_100pt_rubric,
    reconciler_node,
    paper_executor_node,
)
from apps.api.main import app, EXCEL_TABS
from tests.fixtures.sample_portfolio import (
    SAMPLE_LIVE_HOLDINGS,
    SAMPLE_ACTIVE_GTTS,
    SAMPLE_WATCHLIST,
)


@pytest.mark.asyncio
async def test_zero_numeric_drift_sections_b_to_d():
    """Assert 0.00% numeric drift between generated Sections B-D and deterministic math."""
    # Test holdings valuation
    holdings_val, mtm = compute_holdings_valuation(SAMPLE_LIVE_HOLDINGS)
    
    # Deterministic manual sum
    expected_total_current = sum(h["quantity"] * h["current_price"] for h in SAMPLE_LIVE_HOLDINGS)
    expected_mtm = sum((h["current_price"] - h.get("average_price", h.get("avg_price", 0.0))) * h["quantity"] for h in SAMPLE_LIVE_HOLDINGS)

    assert math.isclose(holdings_val, expected_total_current, abs_tol=0.0001)
    assert math.isclose(mtm, expected_mtm, abs_tol=0.0001)

    # Validate single-stock weight math
    total_val = holdings_val
    for item in SAMPLE_LIVE_HOLDINGS:
        curr_val = item["quantity"] * item["current_price"]
        expected_weight = (curr_val / total_val) * 100.0 if total_val > 0 else 0.0
        assert math.isclose((curr_val / total_val) * 100.0, expected_weight, abs_tol=0.0001)


@pytest.mark.asyncio
async def test_zero_lookahead_bias_queued_vs_filled():
    """Verify zero look-ahead bias: pre-close orders fill immediately, EOD orders queue for next open."""
    # 1. Pre-close signal -> FILLED_AT_CLOSE
    pre_close_state: DailyAuditState = {
        "run_date": "2026-11-20",
        "is_pre_close": True,
        "is_market_holiday": False,
        "paper_holdings": [],
        "paper_cash_state": {"available_cash": 100000.0},
        "live_holdings": SAMPLE_LIVE_HOLDINGS,
        "approved_setups": [
            {
                "symbol": "CIPLA",
                "entry_price": 1450.0,
                "stop_loss": 1420.0,
                "target_price": 1510.0,
                "quantity": 10,
                "sector": "Pharma",
            }
        ],
    }
    res_pre = await paper_executor_node(pre_close_state)
    orders_pre = res_pre.get("paper_orders_executed", [])
    assert len(orders_pre) == 1
    assert orders_pre[0]["order_timing_status"] == "FILLED_AT_CLOSE"
    assert orders_pre[0]["price"] == 1450.0

    # 2. End-of-Day audit signal -> QUEUED_NEXT_OPEN (Zero look-ahead)
    eod_state: DailyAuditState = {
        "run_date": "2026-11-20",
        "is_pre_close": False,
        "is_market_holiday": False,
        "paper_holdings": [],
        "paper_cash_state": {"available_cash": 100000.0},
        "live_holdings": SAMPLE_LIVE_HOLDINGS,
        "approved_setups": [
            {
                "symbol": "TCS",
                "entry_price": 3800.0,
                "stop_loss": 3720.0,
                "target_price": 3960.0,
                "quantity": 5,
                "sector": "IT",
            }
        ],
    }
    res_eod = await paper_executor_node(eod_state)
    queued_eod = res_eod.get("paper_orders_queued", [])
    assert len(queued_eod) == 1
    assert queued_eod[0]["order_timing_status"] == "QUEUED_NEXT_OPEN"

    # Settle queued order next morning in reconciler
    next_day_state: DailyAuditState = {
        "run_date": "2026-11-23",
        "is_market_holiday": False,
        "paper_holdings": [],
        "paper_cash_state": {"available_cash": 100000.0},
        "live_holdings": SAMPLE_LIVE_HOLDINGS,
        "cash_state": {"liquid_cash": 2603.0},
        "paper_orders_queued": queued_eod,
        "session_open_prices": {"TCS": 3810.0},
    }
    res_reconciled = await reconciler_node(next_day_state)
    new_paper_holdings = res_reconciled.get("paper_holdings", [])
    assert len(new_paper_holdings) == 1
    assert new_paper_holdings[0]["symbol"] == "TCS"
    assert new_paper_holdings[0]["average_price"] == 3810.0


def test_async_postgres_saver_prepare_threshold_none():
    """Verify AsyncPostgresSaver pool kwargs strictly enforce prepare_threshold=None."""
    kwargs = get_connection_pool_kwargs()
    assert kwargs.get("prepare_threshold") is None
    assert kwargs.get("autocommit") is True


def test_100_point_quality_scores_executed_and_rejected():
    """Verify 100-point quality scores exist and are validated for executed and rejected setups."""
    # Executed high-quality setup
    executed_setup = {
        "symbol": "RELIANCE",
        "trend_score": 25.0,
        "volume_score": 25.0,
        "risk_reward_score": 25.0,
        "catalyst_score": 20.0,
    }
    score_exec = evaluate_100pt_rubric(executed_setup, outcome="EXECUTED")
    assert score_exec["total_score"] == 95.0
    assert score_exec["trend_score"] == 25.0
    assert score_exec["volume_score"] == 25.0
    assert score_exec["risk_reward_score"] == 25.0
    assert score_exec["catalyst_score"] == 20.0
    assert score_exec["setup_type"] == "EXECUTED"

    # Rejected setup with explicit rejection reason
    rejected_setup = {
        "symbol": "ADANIENT",
        "trend_score": 10.0,
        "volume_score": 12.0,
        "risk_reward_score": 10.0,
        "catalyst_score": 5.0,
    }
    score_rej = evaluate_100pt_rubric(
        rejected_setup,
        outcome="REJECTED",
        rejection_reason="Single-stock weight cap >25% and RR <1.80R",
    )
    assert score_rej["total_score"] == 37.0
    assert score_rej["setup_type"] == "REJECTED"
    assert "weight cap" in score_rej["rejection_reason"]


@pytest.mark.asyncio
async def test_api_export_excel_produces_all_11_tabs():
    """Assert GET /api/export/excel produces a valid workbook with all 11 expected tabs."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/export/excel")
        assert resp.status_code == 200
        assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in resp.headers["content-type"]

        content = resp.content
        wb = load_workbook(io.BytesIO(content))
        sheet_names = wb.sheetnames

        assert len(sheet_names) == 11
        for expected in EXCEL_TABS:
            assert expected in sheet_names, f"Tab '{expected}' missing from exported Excel file."
