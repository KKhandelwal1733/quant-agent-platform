"""
Unit tests for paper trading tools: execute_paper_order and settle_queued_paper_orders.
"""

import pytest
from contracts.models.db_models import OrderTimingStatus
from ledger_mcp.server import execute_paper_order, settle_queued_paper_orders


@pytest.mark.asyncio
async def test_paper_order_filled_at_close(mock_ledger):
    """Test FILLED_AT_CLOSE: signal pre-close is filled immediately, updating paper holdings and cash."""
    order = {
        "symbol": "WIPRO",
        "side": "BUY",
        "quantity": 50,
        "price": 500.0,
        "stop_loss": 475.0,
        "is_pre_close": True,
    }
    initial_cash = mock_ledger.paper_cash["available_cash"]
    res = await execute_paper_order(order)

    assert res["order_timing_status"] == "FILLED_AT_CLOSE"
    assert "WIPRO" in mock_ledger.paper_holdings
    holding = mock_ledger.paper_holdings["WIPRO"]
    assert holding["quantity"] == 50
    assert holding["average_price"] == 500.0

    # Cash deducted
    expected_cost = 50 * 500.0
    assert mock_ledger.paper_cash["available_cash"] == initial_cash - expected_cost


@pytest.mark.asyncio
async def test_paper_order_queued_next_open(mock_ledger):
    """Test QUEUED_NEXT_OPEN: signal post-close is queued, NOT filled immediately."""
    order = {
        "symbol": "BAJFINANCE",
        "side": "BUY",
        "quantity": 10,
        "price": 7000.0,
        "stop_loss": 6800.0,
        "is_pre_close": False,
    }
    initial_cash = mock_ledger.paper_cash["available_cash"]
    res = await execute_paper_order(order)

    assert res["order_timing_status"] == "QUEUED_NEXT_OPEN"
    # Should NOT be in holdings yet
    assert "BAJFINANCE" not in mock_ledger.paper_holdings
    # Cash should NOT be deducted yet
    assert mock_ledger.paper_cash["available_cash"] == initial_cash
    # Journal should contain order
    assert len(mock_ledger.paper_orders) == 1
    assert mock_ledger.paper_orders[0]["symbol"] == "BAJFINANCE"


@pytest.mark.asyncio
async def test_settle_queued_orders(mock_ledger):
    """Test settle: queued order settles at open price, not signal price."""
    # First queue an order at price 7000.0
    order = {
        "symbol": "BAJFINANCE",
        "side": "BUY",
        "quantity": 10,
        "price": 7000.0,
        "stop_loss": 6800.0,
        "is_pre_close": False,
    }
    await execute_paper_order(order)

    # Now settle with next morning's open price = 7050.0
    open_prices = {"BAJFINANCE": 7050.0}
    settle_res = await settle_queued_paper_orders(open_prices)

    assert settle_res["settled_count"] == 1
    assert "BAJFINANCE" in mock_ledger.paper_holdings
    holding = mock_ledger.paper_holdings["BAJFINANCE"]
    # Filled at open price 7050.0, NOT original signal price 7000.0
    assert holding["average_price"] == 7050.0
    assert holding["quantity"] == 10



@pytest.mark.asyncio
async def test_paper_order_with_slippage_bps(mock_ledger):
    """Test FILLED_AT_CLOSE with explicit slippage_bps deducts cost + slippage_inr."""
    order = {
        "symbol": "TCS",
        "side": "BUY",
        "quantity": 10,
        "price": 4000.0,
        "stop_loss": 3800.0,
        "is_pre_close": True,
        "slippage_bps": 10.0,
    }
    initial_cash = mock_ledger.paper_cash["available_cash"]
    res = await execute_paper_order(order)

    assert res["slippage_bps"] == 10.0
    assert res["slippage_inr"] == 40.0
    expected_cost = (10 * 4000.0) + 40.0
    assert mock_ledger.paper_cash["available_cash"] == initial_cash - expected_cost
