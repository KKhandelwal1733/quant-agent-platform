"""
Unit tests for preview_execution_batch and charges math in ledger_mcp.
"""

import pytest
from ledger_mcp.server import compute_charges, preview_execution_batch


def test_compute_charges_correctness():
    """Verify deterministic Indian statutory charges math."""
    # Test BUY order: 100 shares @ ₹1000 = ₹100,000 turnover
    buy = compute_charges("BUY", 100, 1000.0)
    assert buy["turnover"] == 100000.0
    # Brokerage: min(100000 * 0.0003, 20.0) = min(30.0, 20.0) = ₹20.00
    assert buy["brokerage"] == 20.0
    # STT: 0 on BUY
    assert buy["stt"] == 0.0
    # Exchange txn: 100000 * 0.0000345 = ₹3.45
    assert buy["exchange_txn"] == 3.45
    # GST: 18% on (20.0 + 3.45) = 0.18 * 23.45 = 4.221 -> ₹4.22
    assert buy["gst"] == 4.22
    # SEBI fee: 100000 * 0.000001 = ₹0.10
    assert buy["sebi_fee"] == 0.10
    # Stamp duty: 100000 * 0.00015 = ₹15.00
    assert buy["stamp_duty"] == 15.00
    # Total charges: 20 + 0 + 3.45 + 4.22 + 0.10 + 15 = 42.77
    assert buy["total_charges"] == 42.77
    # Net amount: 100000 + 42.77 = ₹100,042.77
    assert buy["net_amount"] == 100042.77

    # Test SELL order: 50 shares @ ₹2000 = ₹100,000 turnover
    sell = compute_charges("SELL", 50, 2000.0)
    assert sell["turnover"] == 100000.0
    assert sell["brokerage"] == 20.0
    # STT: 0.025% on sell turnover = 100000 * 0.00025 = ₹25.00
    assert sell["stt"] == 25.0
    # Stamp duty: 0 on SELL
    assert sell["stamp_duty"] == 0.0
    # Total charges: 20 + 25 + 3.45 + 4.22 + 0.10 + 0 = 52.77
    assert sell["total_charges"] == 52.77
    # Net amount: 100000 - 52.77 = ₹99,947.23
    assert sell["net_amount"] == 99947.23


@pytest.mark.asyncio
async def test_preview_valid_two_buys(mock_ledger):
    """Test valid preview: 2 BUY actions with sufficient cash returns batch_id + diff."""
    mock_ledger.real_cash["liquid_cash"] = 200000.0
    actions = [
        {"symbol": "TCS", "side": "BUY", "quantity": 10, "price": 3500.0},
        {"symbol": "INFY", "side": "BUY", "quantity": 20, "price": 1500.0},
    ]
    res = await preview_execution_batch(actions=actions, raw_user_text="Buy 10 TCS and 20 INFY")

    assert "batch_id" in res
    assert "diff_preview" in res
    assert "charges_breakdown" in res
    assert len(res["charges_breakdown"]) == 2

    diff = res["diff_preview"]
    assert diff.current_cash == 200000.0
    # Projected cash must be less than current cash due to buys + charges
    assert diff.projected_cash < 200000.0
    assert len(diff.projected_holdings) >= 2

    # Verify pending batch stored in repository
    assert res["batch_id"] in mock_ledger.pending_batches
    saved_batch = mock_ledger.pending_batches[res["batch_id"]]
    assert saved_batch["user_prompt"] == "Buy 10 TCS and 20 INFY"


@pytest.mark.asyncio
async def test_preview_blocks_oversell(mock_ledger):
    """Test oversell block: SELL 100 shares when only 50 held raises ValueError."""
    # mock_ledger has 50 shares of TCS
    actions = [
        {"symbol": "TCS", "side": "SELL", "quantity": 100, "price": 3600.0}
    ]
    with pytest.raises(ValueError, match="Oversell blocked"):
        await preview_execution_batch(actions=actions, raw_user_text="Sell 100 TCS")


@pytest.mark.asyncio
async def test_preview_blocks_insufficient_cash(mock_ledger):
    """Test insufficient cash: BUY ₹100000 when cash=₹500 raises ValueError."""
    mock_ledger.real_cash["liquid_cash"] = 500.0
    actions = [
        {"symbol": "TCS", "side": "BUY", "quantity": 30, "price": 3500.0}  # ~105,000 required
    ]
    with pytest.raises(ValueError, match="Insufficient cash"):
        await preview_execution_batch(actions=actions, raw_user_text="Buy 30 TCS")
