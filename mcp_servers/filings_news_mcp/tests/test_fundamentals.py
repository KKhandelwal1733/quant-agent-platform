"""Unit tests for fundamentals_fetcher."""
from unittest.mock import MagicMock, patch
import pandas as pd
import pytest

from filings_news_mcp.fundamentals_fetcher import (
    _qoq_growth,
    _safe_float,
    fetch_quarterly_financials,
)


def _run_sync(coro):
    stack = [coro]
    val = None
    while stack:
        curr = stack[-1]
        try:
            nxt = curr.send(val)
            val = None
            if hasattr(nxt, "send"):
                stack.append(nxt)
        except StopIteration as e:
            stack.pop()
            val = e.value
    return val


def test_safe_float():
    assert _safe_float(10.5) == 10.5
    assert _safe_float("20.5") == 20.5
    assert _safe_float(None) is None
    assert _safe_float("invalid") is None
    assert _safe_float(float("nan")) is None
    assert _safe_float(float("inf")) is None


def test_qoq_growth_deterministic():
    assert _qoq_growth(110.0, 100.0) == 10.0
    assert _qoq_growth(90.0, 100.0) == -10.0
    assert _qoq_growth(100.0, 0.0) is None
    assert _qoq_growth(None, 100.0) is None
    assert _qoq_growth(100.0, None) is None


def test_fetch_quarterly_financials_synthetic():
    dates = [
        pd.Timestamp("2024-03-31"),
        pd.Timestamp("2024-06-30"),
        pd.Timestamp("2024-09-30"),
        pd.Timestamp("2024-12-31"),
    ]

    df_income = pd.DataFrame(
        {
            "Total Revenue": [1000.0, 1100.0, 1210.0, 1331.0],
            "EBITDA": [200.0, 220.0, 242.0, 266.2],
            "Net Income": [100.0, 110.0, 121.0, 133.1],
            "Operating Income": [150.0, 165.0, 181.5, 199.65],
            "Diluted EPS": [1.0, 1.1, 1.21, 1.33],
        },
        index=dates,
    ).T

    df_bs = pd.DataFrame(
        {
            "Stockholders Equity": [500.0, 550.0, 605.0, 665.5],
            "Total Debt": [250.0, 275.0, 302.5, 332.75],
            "Total Assets": [1000.0, 1100.0, 1210.0, 1331.0],
        },
        index=dates,
    ).T

    mock_tk = MagicMock()
    mock_tk.quarterly_income_stmt = df_income
    mock_tk.quarterly_balance_sheet = df_bs

    with patch("filings_news_mcp.fundamentals_fetcher._get_ticker", return_value=mock_tk):
        res = _run_sync(fetch_quarterly_financials("TEST.US"))

    assert res["ticker"] == "TEST.US"
    assert "source_url" in res and res["source_url"] is not None
    assert "published_at" in res and res["published_at"] is not None
    assert "content_sha256" in res and len(res["content_sha256"]) == 64
    assert len(res["quarters"]) == 4

    # Validate deterministic QoQ growth on Q2 vs Q1: 1100 vs 1000 -> 10.0%
    q2 = res["quarters"][1]
    assert q2["revenue"] == 1100.0
    assert q2["revenue_qoq_growth"] == 10.0
    assert q2["ebitda_qoq_growth"] == 10.0
    assert q2["pat_qoq_growth"] == 10.0

    # Required fields per quarter
    for q in res["quarters"]:
        for field in [
            "quarter_end",
            "revenue",
            "ebitda",
            "net_income",
            "operating_margin",
            "eps_diluted",
            "roe",
            "roce",
            "debt_to_equity",
            "revenue_qoq_growth",
            "ebitda_qoq_growth",
            "pat_qoq_growth",
        ]:
            assert field in q
