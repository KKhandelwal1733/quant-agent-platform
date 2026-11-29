"""Tests for Monte Carlo simulation engine (Part A replay + Part B bootstrap)."""

import numpy as np
import pytest
from risk_math_mcp.monte_carlo import bootstrap_monte_carlo, replay_historical


def test_monte_carlo_probabilities_sum_to_one():
    """p_hit_target_first + p_hit_stop_first + p_still_open_60d must sum to 1.0."""
    np.random.seed(42)
    daily_returns = np.random.normal(0.001, 0.015, size=100)
    res = bootstrap_monte_carlo(
        daily_returns=daily_returns,
        entry=1000.0,
        stop=960.0,
        target=1080.0,
        paths=10000,
        sessions=60,
        charges_pct=0.15,
        seed=42,
    )

    total_p = res["p_hit_target_first"] + res["p_hit_stop_first"] + res["p_still_open_60d"]
    assert abs(total_p - 1.0) < 1e-4
    assert 0.0 <= res["p_hit_target_first"] <= 1.0
    assert 0.0 <= res["p_hit_stop_first"] <= 1.0
    assert 0.0 <= res["p_still_open_60d"] <= 1.0


def test_deterministic_seed_reproducibility():
    """Identical seed must yield identical bootstrap outcomes."""
    daily_returns = np.random.normal(0.0005, 0.012, size=100)
    res1 = bootstrap_monte_carlo(
        daily_returns=daily_returns,
        entry=500.0,
        stop=480.0,
        target=540.0,
        paths=5000,
        sessions=60,
        seed=12345,
    )
    res2 = bootstrap_monte_carlo(
        daily_returns=daily_returns,
        entry=500.0,
        stop=480.0,
        target=540.0,
        paths=5000,
        sessions=60,
        seed=12345,
    )
    assert res1["p_hit_target_first"] == res2["p_hit_target_first"]
    assert res1["p_hit_stop_first"] == res2["p_hit_stop_first"]
    assert res1["net_ev_r"] == res2["net_ev_r"]
    assert res1["verdict"] == res2["verdict"]


def test_verdict_classification_thresholds():
    """Verify verdict labels according to net_ev_r thresholds:
    HIGH-EDGE (>= 0.50), COIN FLIP (-0.20 < EV < 0.50), NEGATIVE EV (<= -0.20).
    """
    # Strongly positive drift returns -> HIGH-EDGE
    pos_returns = np.full(50, 0.02)
    res_pos = bootstrap_monte_carlo(
        daily_returns=pos_returns,
        entry=100.0,
        stop=90.0,
        target=120.0,
        paths=1000,
        seed=42,
    )
    assert res_pos["net_ev_r"] >= 0.50
    assert res_pos["verdict"] == "HIGH-EDGE"

    # Strongly negative drift returns -> NEGATIVE EV
    neg_returns = np.full(50, -0.02)
    res_neg = bootstrap_monte_carlo(
        daily_returns=neg_returns,
        entry=100.0,
        stop=90.0,
        target=120.0,
        paths=1000,
        seed=42,
    )
    assert res_neg["net_ev_r"] <= -0.20
    assert res_neg["verdict"] == "NEGATIVE EV"


def test_historical_replay_synthetic(synthetic_ohlcv):
    """60-day historical replay must compute valid percentages summing to 100%."""
    res = replay_historical(
        ohlcv=synthetic_ohlcv,
        entry=1000.0,
        stop=950.0,
        target=1100.0,
        sessions=30,
    )
    total_pct = (
        res["historical_hit_target_pct"]
        + res["historical_hit_stop_pct"]
        + res["historical_still_open_pct"]
    )
    assert abs(total_pct - 100.0) < 0.2
    assert res["total_windows_tested"] > 0



def test_monte_carlo_mae_mfe_max_drawdown():
    """Verify mae_r, mfe_r, and max_drawdown_pct are returned and bounded properly."""
    np.random.seed(7)
    daily_returns = np.random.normal(0.001, 0.015, size=80)
    res = bootstrap_monte_carlo(
        daily_returns=daily_returns,
        entry=1000.0,
        stop=950.0,
        target=1100.0,
        paths=2000,
        sessions=60,
        seed=7,
    )
    assert "mae_r" in res
    assert "mfe_r" in res
    assert "max_drawdown_pct" in res
    assert res["mae_r"] <= 0.0
    assert res["mfe_r"] >= 0.0
    assert res["max_drawdown_pct"] <= 0.0
