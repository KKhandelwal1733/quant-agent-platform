"""Tests for position sizing engine."""

import pytest
from risk_math_mcp.position_sizer import compute_size


def test_risk_limited_sizing():
    """Position size should be bound by the 1% equity risk cap when risk per share is wide."""
    # Equity = 1,000,000; 1% risk = 10,000.
    # Entry = 1000, Stop = 900 -> Risk/share = 100.
    # Shares by risk = 10,000 / 100 = 100 shares (value = 100,000 = 10% weight <= 25%).
    # Shares by weight = (1,000,000 * 0.25) / 1000 = 250 shares.
    # Result must be 100 shares.
    res = compute_size(equity=1_000_000.0, risk_pct=1.0, entry=1000.0, stop=900.0, max_weight_pct=25.0)
    assert res["position_size"] == 100
    assert res["shares_by_risk"] == 100
    assert res["shares_by_weight"] == 250
    assert res["actual_risk_pct"] == 1.0
    assert res["actual_weight_pct"] == 10.0


def test_weight_limited_sizing():
    """Position size should be bound by the 25% portfolio weight cap when stop is tight."""
    # Equity = 1,000,000; 1% risk = 10,000.
    # Entry = 1000, Stop = 995 -> Risk/share = 5.
    # Shares by risk = 10,000 / 5 = 2000 shares (would be 2,000,000 value = 200% weight!).
    # Shares by weight = (1,000,000 * 0.25) / 1000 = 250 shares.
    # Result must be 250 shares.
    res = compute_size(equity=1_000_000.0, risk_pct=1.0, entry=1000.0, stop=995.0, max_weight_pct=25.0)
    assert res["position_size"] == 250
    assert res["shares_by_weight"] == 250
    assert res["shares_by_risk"] == 2000
    assert res["actual_weight_pct"] == 25.0
    assert res["actual_risk_pct"] < 1.0


def test_min_of_both_constraints():
    """Position size must strictly equal min(shares_by_risk, shares_by_weight)."""
    # Test across multiple random parameters
    for entry, stop in [(500.0, 480.0), (1200.0, 1150.0), (340.0, 310.0)]:
        res = compute_size(equity=500_000.0, risk_pct=1.0, entry=entry, stop=stop, max_weight_pct=25.0)
        assert res["position_size"] == min(res["shares_by_risk"], res["shares_by_weight"])
        assert res["actual_risk_pct"] <= 1.0001
        assert res["actual_weight_pct"] <= 25.0001


def test_invalid_position_sizer_inputs():
    """Invalid equity, identical entry/stop, or negative values must raise ValueError."""
    with pytest.raises(ValueError):
        compute_size(equity=-1000, risk_pct=1.0, entry=100.0, stop=90.0)
    with pytest.raises(ValueError):
        # Stop equals entry -> 0 risk
        compute_size(equity=100000, risk_pct=1.0, entry=100.0, stop=100.0)
    with pytest.raises(ValueError):
        compute_size(equity=100000, risk_pct=-1.0, entry=100.0, stop=90.0)
