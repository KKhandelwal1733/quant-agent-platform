"""Tests for Indian statutory charges calculator."""

import pytest
from risk_math_mcp.indian_charges import calculate_charges, round_trip_charges_pct


def test_buy_charges_components():
    """BUY orders must include stamp duty (0.015%) and zero STT."""
    charges = calculate_charges(side="BUY", qty=100, price=500.0)
    # turnover = 50,000
    assert charges["turnover"] == 50000.0
    # brokerage: min(50000 * 0.0003, 20) = min(15, 20) = 15.0
    assert charges["brokerage"] == 15.0
    # STT on buy must be 0
    assert charges["stt"] == 0.0
    # Stamp duty on buy: 50000 * 0.00015 = 7.5
    assert charges["stamp_duty"] == 7.5
    # Exchange txn: 50000 * 0.0000345 = 1.725 -> 1.72 or 1.73
    assert abs(charges["exchange_txn"] - 1.73) <= 0.02
    # GST: 18% of (15 + 1.725) = 3.0105
    assert abs(charges["gst"] - 3.01) <= 0.02
    # Net amount for BUY is turnover + total_charges
    assert charges["net_amount"] > charges["turnover"]
    assert charges["net_amount"] == round(charges["turnover"] + charges["total_charges"], 2)


def test_sell_charges_components():
    """SELL orders must include STT (0.025%) and zero stamp duty."""
    charges = calculate_charges(side="SELL", qty=100, price=500.0)
    assert charges["turnover"] == 50000.0
    # STT on sell: 50000 * 0.00025 = 12.5
    assert charges["stt"] == 12.5
    # Stamp duty on sell must be 0
    assert charges["stamp_duty"] == 0.0
    # Net amount for SELL is turnover - total_charges
    assert charges["net_amount"] < charges["turnover"]
    assert charges["net_amount"] == round(charges["turnover"] - charges["total_charges"], 2)


def test_brokerage_cap_at_20_rupees():
    """Brokerage must be capped at ₹20 per order for high turnover."""
    # turnover = 1,000,000 (0.03% would be ₹300)
    charges = calculate_charges(side="BUY", qty=1000, price=1000.0)
    assert charges["turnover"] == 1_000_000.0
    assert charges["brokerage"] == 20.0


def test_total_charges_sum_of_components():
    """Total charges must strictly equal the sum of each individual component."""
    for side in ("BUY", "SELL"):
        charges = calculate_charges(side=side, qty=250, price=1234.50)
        expected_sum = (
            charges["brokerage"]
            + charges["stt"]
            + charges["exchange_txn"]
            + charges["gst"]
            + charges["sebi_fee"]
            + charges["stamp_duty"]
        )
        assert abs(charges["total_charges"] - expected_sum) <= 0.02


def test_invalid_charges_inputs():
    """Invalid side or non-positive qty/price must raise ValueError."""
    with pytest.raises(ValueError):
        calculate_charges(side="HOLD", qty=10, price=100.0)
    with pytest.raises(ValueError):
        calculate_charges(side="BUY", qty=0, price=100.0)
    with pytest.raises(ValueError):
        calculate_charges(side="BUY", qty=10, price=-50.0)



def test_charges_with_slippage_and_stateless_invariant():
    """Verify slippage_bps/slippage_inr calculation and that risk_math_mcp has zero DB imports."""
    import pathlib

    buy_slip = calculate_charges(side="BUY", qty=100, price=1000.0, slippage_bps=10.0)
    assert buy_slip["slippage_bps"] == 10.0
    assert buy_slip["slippage_inr"] == 100.0
    assert buy_slip["net_amount"] == round(buy_slip["turnover"] + buy_slip["total_charges"] + 100.0, 2)

    sell_slip = calculate_charges(side="SELL", qty=100, price=1000.0, slippage_bps=10.0)
    assert sell_slip["slippage_inr"] == 100.0
    assert sell_slip["net_amount"] == round(sell_slip["turnover"] - sell_slip["total_charges"] - 100.0, 2)

    # Statelessness check
    risk_dir = pathlib.Path(__file__).resolve().parents[1]
    for py_file in risk_dir.glob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        assert "DATABASE_URL" not in content, f"DATABASE_URL found in {py_file.name}"
        assert "ledger_db" not in content, f"ledger_db import found in {py_file.name}"
