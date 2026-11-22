"""Unit tests for indian_equity_fetcher."""
from unittest.mock import AsyncMock, patch
import pytest

from filings_news_mcp.indian_equity_fetcher import (
    _strip_nse_symbol,
    fetch_promoter_shareholding,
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


def test_strip_nse_symbol():
    assert _strip_nse_symbol("RELIANCE.NS") == "RELIANCE"
    assert _strip_nse_symbol("TCS.BO") == "TCS"
    assert _strip_nse_symbol("INFY") == "INFY"


def test_promoter_pledge_flagging_zero():
    mock_nse_data = {
        "promoter_holding_pct": 50.5,
        "promoter_pledge_pct": 0.0,
        "institutional_holding_pct": 30.0,
        "retail_holding_pct": 19.5,
        "pledge_warning": False,
        "source_url": "https://www.nseindia.com/...",
        "content_sha256": "a" * 64,
    }

    with patch(
        "filings_news_mcp.indian_equity_fetcher._fetch_from_nse",
        new=AsyncMock(return_value=mock_nse_data),
    ):
        res = _run_sync(fetch_promoter_shareholding("RELIANCE.NS"))

    assert res["promoter_holding_pct"] == 50.5
    assert res["promoter_pledge_pct"] == 0.0
    assert res["pledge_warning"] is False
    assert "source_url" in res
    assert "content_sha256" in res
    assert len(res["content_sha256"]) == 64


def test_promoter_pledge_flagging_warning():
    mock_nse_data = {
        "promoter_holding_pct": 45.0,
        "promoter_pledge_pct": 5.0,
        "institutional_holding_pct": 25.0,
        "retail_holding_pct": 30.0,
        "pledge_warning": True,
        "source_url": "https://www.nseindia.com/...",
        "content_sha256": "b" * 64,
    }

    with patch(
        "filings_news_mcp.indian_equity_fetcher._fetch_from_nse",
        new=AsyncMock(return_value=mock_nse_data),
    ):
        res = _run_sync(fetch_promoter_shareholding("TATAMOTORS.NS"))

    assert res["promoter_holding_pct"] == 45.0
    assert res["promoter_pledge_pct"] == 5.0
    assert res["pledge_warning"] is True


def test_fallback_to_screener_when_nse_fails():
    mock_screener_data = {
        "promoter_holding_pct": 60.0,
        "promoter_pledge_pct": 1.5,
        "institutional_holding_pct": 20.0,
        "retail_holding_pct": 20.0,
        "pledge_warning": True,
        "source_url": "https://www.screener.in/company/INFY/consolidated/",
        "content_sha256": "c" * 64,
    }

    with patch(
        "filings_news_mcp.indian_equity_fetcher._fetch_from_nse",
        new=AsyncMock(return_value=None),
    ), patch(
        "filings_news_mcp.indian_equity_fetcher._fetch_from_screener",
        new=AsyncMock(return_value=mock_screener_data),
    ):
        res = _run_sync(fetch_promoter_shareholding("INFY.NS"))

    assert res["promoter_holding_pct"] == 60.0
    assert res["promoter_pledge_pct"] == 1.5
    assert res["pledge_warning"] is True
    assert "screener.in" in res["source_url"]
