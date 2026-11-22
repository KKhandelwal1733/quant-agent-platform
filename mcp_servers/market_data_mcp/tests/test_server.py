import asyncio
import pytest
from market_data_mcp.server import (
    mcp,
    get_eod_ohlcv,
    compute_technicals,
    scan_setups,
    get_market_regime,
    sync_exchange_holidays,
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


def test_server_instantiation():
    assert mcp.name == "market_data_mcp"
    expected_tools = ["get_eod_ohlcv", "compute_technicals", "scan_setups", "get_market_regime", "sync_exchange_holidays"]
    for expected in expected_tools:
        assert callable(globals()[expected])


def test_get_eod_ohlcv_tool():
    results = get_eod_ohlcv(["TCS"], exchange="NSE")
    assert isinstance(results, list)
    assert len(results) > 0
    first = results[0]
    assert "ticker" in first
    assert "source_url" in first
    assert "content_sha256" in first
    assert len(first["content_sha256"]) == 64


def test_compute_technicals_tool():
    result = compute_technicals("INFY")
    assert isinstance(result, dict)
    assert result["ticker"] == "INFY"
    assert "dma_20" in result
    assert "dma_50" in result
    assert "dma_200" in result
    assert "atr_14" in result
    assert "rsi_14" in result
    assert "vwap_proxy_20" in result
    assert "pivots" in result
    assert "relative_strength" in result
    assert "source_url" in result
    assert "content_sha256" in result


def test_sync_exchange_holidays_tool():
    res = sync_exchange_holidays("NSE", year=2026)
    assert res["exchange"] == "NSE"
    assert res["year"] == 2026
    assert res["holidays_count"] > 0
    assert len(res["holidays"]) > 0
    first = res["holidays"][0]
    assert "holiday_date" in first
    assert "session_type" in first
    assert "description" in first
    assert "content_sha256" in res
    assert len(res["content_sha256"]) == 64


def test_scan_setups_tool():
    results = scan_setups(["RELIANCE"])
    assert isinstance(results, list)
    assert len(results) == 4
    for r in results:
        assert r["ticker"] == "RELIANCE"
        assert r["status"] in ("TRIGGERED", "WAITING")
        assert "source_url" in r
        assert "content_sha256" in r
        assert len(r["content_sha256"]) == 64


def test_get_market_regime_tool():
    result = _run_sync(get_market_regime())
    assert isinstance(result, dict)
    assert "regime" in result
    assert result["regime"] in ("BULLISH", "BEARISH", "HIGH_VOLATILITY_UNCERTAIN", "SIDEWAYS")
    assert "nifty50_level" in result
    assert "nifty_bank_level" in result
    assert "india_vix" in result
    assert "fii_net_5d" in result
    assert "dii_net_5d" in result
    assert "fii_dii_flows" in result
    assert "source_url" in result
    assert "content_sha256" in result


def test_sync_exchange_holidays_tool():
    res = sync_exchange_holidays("NSE", year=2026)
    assert res["exchange"] == "NSE"
    assert res["year"] == 2026
    assert res["holidays_count"] > 0
    assert len(res["holidays"]) > 0
    first = res["holidays"][0]
    assert "holiday_date" in first
    assert "session_type" in first
    assert "description" in first
    assert "content_sha256" in res
    assert len(res["content_sha256"]) == 64
