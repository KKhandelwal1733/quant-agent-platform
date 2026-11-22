"""Tests for risk gate evaluation engine."""

import pytest
from risk_math_mcp.risk_gates import evaluate_gates


def test_equity_risk_cap_flag():
    """Trade exceeding 1% equity risk cap must generate a flag and fail approval."""
    portfolio = {"equity": 100_000.0, "holdings": []}
    # 1% equity = 1,000 max risk.
    # Entry 100, Stop 80 -> Risk/share = 20. Max shares allowed = 50.
    # If candidate requests qty = 100 shares, risk is 2,000 (2% of equity).
    candidate = {
        "ticker": "TATAMOTORS",
        "entry": 100.0,
        "stop": 80.0,
        "target": 150.0,
        "qty": 100,  # exceeds risk cap!
        "net_ev_r": 0.85,
    }
    res = evaluate_gates(portfolio_snapshot=portfolio, candidate_trade=candidate)
    assert not res["approved"]
    assert any("1.0% equity risk cap" in flag for flag in res["flags"])


def test_single_stock_weight_cap_flag():
    """Trade exceeding 25% portfolio weight cap must generate a flag."""
    portfolio = {"equity": 100_000.0, "holdings": []}
    # 25% equity = 25,000 max weight.
    # Entry 500, Stop 490. Requested qty = 100 shares -> 50,000 value (50% weight).
    candidate = {
        "ticker": "INFY",
        "entry": 500.0,
        "stop": 490.0,
        "target": 550.0,
        "qty": 100,
        "net_ev_r": 0.70,
    }
    res = evaluate_gates(portfolio_snapshot=portfolio, candidate_trade=candidate)
    assert not res["approved"]
    assert any("25.0% single-stock cap" in flag for flag in res["flags"])


def test_rr_ratio_below_minimum_flag():
    """Reward/Risk ratio below 1.80R must generate a flag and fail approval."""
    portfolio = {"equity": 500_000.0, "holdings": []}
    # Entry 100, Stop 90 (Risk 10), Target 115 (Reward 15) -> RR = 1.50R (< 1.80R)
    candidate = {
        "ticker": "TCS",
        "entry": 100.0,
        "stop": 90.0,
        "target": 115.0,
        "net_ev_r": 0.60,
    }
    res = evaluate_gates(portfolio_snapshot=portfolio, candidate_trade=candidate)
    assert not res["approved"]
    assert res["rr_ratio"] == 1.5
    assert any("below minimum requirement of 1.80R" in flag for flag in res["flags"])


def test_sector_concentration_alert():
    """Trade pushing any single sector weight above 30% must trigger alert and flag."""
    portfolio = {
        "equity": 100_000.0,
        "holdings": [
            {"symbol": "HDFCBANK", "qty": 15, "current_price": 1500.0},  # 22,500 Banking
        ],
    }
    # Candidate is ICICIBANK (also Banking). Adding 10,000 pushes Banking to 32,500 (32.5% > 30%).
    candidate = {
        "ticker": "ICICIBANK",
        "entry": 1000.0,
        "stop": 980.0,
        "target": 1050.0,
        "qty": 10,
        "net_ev_r": 0.75,
    }
    res = evaluate_gates(portfolio_snapshot=portfolio, candidate_trade=candidate)
    assert not res["approved"]
    assert len(res["sector_alerts"]) > 0
    assert any("Banking" in alert for alert in res["sector_alerts"])


def test_goldbees_silverbees_correlation_alert():
    """Existing GOLDBEES and SILVERBEES pair with high correlation must be alerted."""
    portfolio = {
        "equity": 500_000.0,
        "holdings": [
            {"symbol": "GOLDBEES", "qty": 1000, "current_price": 60.0},
        ],
    }
    candidate = {
        "ticker": "SILVERBEES",
        "entry": 80.0,
        "stop": 75.0,
        "target": 95.0,
        "net_ev_r": 0.65,
    }
    # Synthetic price history where GOLDBEES and SILVERBEES move together (corr > 0.70)
    t = [50.0 + i * 0.5 for i in range(60)]
    t2 = [70.0 + i * 0.7 for i in range(60)]
    price_history = {
        "GOLDBEES": t,
        "SILVERBEES": t2,
    }
    res = evaluate_gates(
        portfolio_snapshot=portfolio,
        candidate_trade=candidate,
        price_history=price_history,
    )
    assert len(res["correlation_alerts"]) > 0
    alert_symbols = [
        (ca["ticker_a"], ca["ticker_b"]) for ca in res["correlation_alerts"]
    ]
    assert any(
        ("GOLDBEES" in pair and "SILVERBEES" in pair) for pair in alert_symbols
    )


def test_fully_approved_trade():
    """Trade meeting all criteria should have approved=True and empty flags."""
    portfolio = {"equity": 500_000.0, "holdings": []}
    candidate = {
        "ticker": "TCS",
        "entry": 3500.0,
        "stop": 3400.0,  # Risk = 100
        "target": 3750.0,  # Reward = 250 -> RR = 2.50R
        "net_ev_r": 0.80,
    }
    res = evaluate_gates(portfolio_snapshot=portfolio, candidate_trade=candidate)
    assert res["approved"]
    assert len(res["flags"]) == 0
    assert res["rr_ratio"] == 2.5
    assert res["position_size_shares"] > 0
