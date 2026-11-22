import asyncio
from unittest.mock import AsyncMock, patch
import pytest
import pandas as pd
from market_data_mcp import market_regime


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


def test_classify_regime_high_volatility():
    # VIX > 22 overrides everything
    closes = pd.Series([100.0] * 60)
    fii_flows = [100.0, 100.0, 100.0, 100.0, 100.0]
    regime = market_regime.classify_regime(closes, fii_flows, vix=23.5)
    assert regime == "HIGH_VOLATILITY_UNCERTAIN"


def test_classify_regime_bullish():
    # Closes strictly trending up: last close > 20-DMA, FII net > 0 for 3+ of 5, VIX < 18
    closes = pd.Series([100.0 + i for i in range(60)])
    fii_flows = [50.0, -10.0, 100.0, 80.0, -20.0]  # 3 positive sessions
    regime = market_regime.classify_regime(closes, fii_flows, vix=15.0)
    assert regime == "BULLISH"


def test_classify_regime_bearish():
    # Closes strictly trending down: last close < 50-DMA, FII net < 0 for 3+ of 5
    closes = pd.Series([200.0 - i for i in range(60)])
    fii_flows = [-50.0, -10.0, 100.0, -80.0, 20.0]  # 3 negative sessions
    regime = market_regime.classify_regime(closes, fii_flows, vix=19.0)
    assert regime == "BEARISH"


def test_classify_regime_sideways():
    # Closes flat or mixed
    closes = pd.Series([100.0] * 60)
    fii_flows = [10.0, -10.0, -10.0, 10.0, -10.0]  # 2 positive, 3 negative, but closes flat == 50-DMA
    regime = market_regime.classify_regime(closes, fii_flows, vix=15.0)
    assert regime == "SIDEWAYS"


def test_fetch_fii_dii_flows_fallback():
    # Verify that fetch_fii_dii_flows returns structured fallback when offline
    data = _run_sync(market_regime.fetch_fii_dii_flows())
    assert "flows" in data
    assert "source_url" in data
    assert "content_sha256" in data
    assert len(data["content_sha256"]) == 64
