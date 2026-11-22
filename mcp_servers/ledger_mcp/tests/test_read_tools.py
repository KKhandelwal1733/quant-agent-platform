"""
Unit tests for the 6 read-only tools on ledger_mcp FastMCP server.
"""

import pytest
from ledger_mcp.server import (
    get_portfolio_snapshot,
    get_active_gtts,
    get_recent_trades,
    get_cash_and_tax_state,
    get_strategy_rules,
    get_watchlist,
)


@pytest.mark.asyncio
async def test_get_portfolio_snapshot(mock_ledger):
    """Test get_portfolio_snapshot returns holdings, cash, and active GTTs."""
    snapshot = await get_portfolio_snapshot(account_type="real")
    assert isinstance(snapshot, dict)
    assert "holdings" in snapshot
    assert "cash" in snapshot
    assert "active_gtts" in snapshot

    holdings = snapshot["holdings"]
    assert len(holdings) == 2
    symbols = {h.symbol for h in holdings}
    assert "TCS" in symbols
    assert "INFY" in symbols

    assert snapshot["cash"]["liquid_cash"] == 100000.0
    assert len(snapshot["active_gtts"]) == 1


@pytest.mark.asyncio
async def test_get_active_gtts(mock_ledger):
    """Test get_active_gtts returns list of active GTT orders."""
    gtts = await get_active_gtts()
    assert isinstance(gtts, list)
    assert len(gtts) == 1
    assert gtts[0].order_id == "GTT-1"
    assert gtts[0].symbol == "TCS"
    assert gtts[0].trigger_price == 3300.0


@pytest.mark.asyncio
async def test_get_recent_trades(mock_ledger):
    """Test get_recent_trades returns trades list."""
    mock_ledger.real_trades.append({
        "trade_id": "TRD-1",
        "symbol": "TCS",
        "side": "BUY",
        "quantity": 10,
        "execution_price": 3500.0,
    })
    trades = await get_recent_trades(account_type="real", limit=10)
    assert isinstance(trades, list)
    assert len(trades) == 1
    assert trades[0].symbol == "TCS"
    assert trades[0].trade_id == "TRD-1"


@pytest.mark.asyncio
async def test_get_cash_and_tax_state(mock_ledger):
    """Test get_cash_and_tax_state returns accurate cash and tax fields."""
    cash_state = await get_cash_and_tax_state()
    assert isinstance(cash_state, dict)
    assert cash_state["portfolio_id"] == "default"
    assert cash_state["liquid_cash"] == 100000.0
    assert cash_state["stcg_tax_reserve"] == 5000.0
    assert cash_state["total_equity"] == 500000.0


@pytest.mark.asyncio
async def test_get_strategy_rules(mock_ledger):
    """Test get_strategy_rules returns list of active strategy rules."""
    rules = await get_strategy_rules()
    assert isinstance(rules, list)
    assert len(rules) == 2
    codes = {r.rule_code for r in rules}
    assert "MAX_RISK_PER_TRADE" in codes
    assert "MAX_SECTOR_EXPOSURE" in codes


@pytest.mark.asyncio
async def test_get_watchlist(mock_ledger):
    """Test get_watchlist returns watchlist symbols."""
    watchlist = await get_watchlist()
    assert isinstance(watchlist, list)
    assert len(watchlist) == 2
    symbols = {w.symbol for w in watchlist}
    assert "RELIANCE" in symbols
    assert "HDFCBANK" in symbols
