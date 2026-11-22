"""Tests for 60-day pairwise correlation calculator."""

import numpy as np
import pytest
from risk_math_mcp.correlation import (
    check_high_correlations,
    compute_pairwise_correlations,
    extract_price_series,
)


def test_perfectly_correlated_series():
    """Identical or perfectly linear series must produce correlation of 1.0."""
    t = np.linspace(100.0, 200.0, 60)
    history = {
        "STOCK_A": list(t),
        "STOCK_B": list(t * 2.5),  # perfectly linear
    }
    matrix = compute_pairwise_correlations(history, window=60)
    assert "STOCK_A" in matrix
    assert "STOCK_B" in matrix
    assert abs(matrix["STOCK_A"]["STOCK_B"] - 1.0) < 1e-4
    assert matrix["STOCK_A"]["STOCK_A"] == 1.0


def test_uncorrelated_series():
    """Uncorrelated white-noise series should yield correlation near 0."""
    np.random.seed(42)
    s1 = 100.0 * np.exp(np.cumsum(np.random.normal(0, 0.01, 100)))
    s2 = 100.0 * np.exp(np.cumsum(np.random.normal(0, 0.01, 100)))

    history = {
        "SERIES_1": list(s1),
        "SERIES_2": list(s2),
    }
    matrix = compute_pairwise_correlations(history, window=60)
    corr = matrix["SERIES_1"]["SERIES_2"]
    # With seed 42, random walks will have modest correlation well below 0.70
    assert abs(corr) < 0.40


def test_alert_threshold():
    """Pairs exceeding 0.70 correlation must trigger alert dicts."""
    corr_matrix = {
        "GOLDBEES": {"SILVERBEES": 0.88, "SBIN": 0.15},
        "SILVERBEES": {"GOLDBEES": 0.88, "SBIN": 0.10},
        "SBIN": {"GOLDBEES": 0.15, "SILVERBEES": 0.10},
    }
    alerts = check_high_correlations(corr_matrix, threshold=0.70)
    assert len(alerts) == 1
    alert = alerts[0]
    assert set([alert["ticker_a"], alert["ticker_b"]]) == {"GOLDBEES", "SILVERBEES"}
    assert alert["correlation"] == 0.88
    assert "High correlation" in alert["alert"]


def test_extract_price_series_formats():
    """extract_price_series should accept dict of lists, list of dicts (long & wide)."""
    # Dict format
    data_dict = {"SBIN": [10, 20, 30]}
    res1 = extract_price_series(data_dict)
    assert "SBIN" in res1
    assert len(res1["SBIN"]) == 3

    # Long list format
    data_long = [
        {"ticker": "SBIN", "close": 10},
        {"ticker": "SBIN", "close": 20},
        {"ticker": "RELIANCE", "close": 2000},
    ]
    res2 = extract_price_series(data_long)
    assert "SBIN" in res2
    assert "RELIANCE" in res2

    # Wide list format
    data_wide = [
        {"date": "2026-01-01", "SBIN": 500, "INFY": 1500},
        {"date": "2026-01-02", "SBIN": 505, "INFY": 1510},
    ]
    res3 = extract_price_series(data_wide)
    assert "SBIN" in res3
    assert "INFY" in res3
    assert len(res3["SBIN"]) == 2
