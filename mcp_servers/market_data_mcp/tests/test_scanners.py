import pandas as pd
import pytest
from market_data_mcp import scanners


def test_scan_breakout_20d():
    # WAITING case: last close is not above 20d high
    prices = [100.0] * 25
    df_wait = pd.DataFrame({"close": prices})
    res_wait = scanners.scan_breakout_20d(df_wait)
    assert res_wait["status"] == "WAITING"

    # TRIGGERED case: last close is higher than prior 20
    prices[-1] = 150.0
    df_trig = pd.DataFrame({"close": prices})
    res_trig = scanners.scan_breakout_20d(df_trig)
    assert res_trig["status"] == "TRIGGERED"


def test_scan_orb():
    # WAITING case: close lower than open
    df_wait = pd.DataFrame({
        "open": [100.0],
        "high": [105.0],
        "low": [95.0],
        "close": [98.0],
    })
    res_wait = scanners.scan_orb(df_wait)
    assert res_wait["status"] == "WAITING"

    # TRIGGERED case: strong day where close > open and close near high
    df_trig = pd.DataFrame({
        "open": [100.0],
        "high": [110.0],
        "low": [99.0],
        "close": [110.0],
    })
    res_trig = scanners.scan_orb(df_trig)
    assert res_trig["status"] == "TRIGGERED"


def test_scan_bull_flag():
    # 45 bars. 30 bars run-up: 100 to 130 (+30%), then 10 bars tight consolidation (129 to 130)
    prices = [100.0 + i for i in range(30)] + [130.0] * 15
    df = pd.DataFrame({
        "close": prices,
        "high": [p + 1.0 for p in prices],
        "low": [p - 1.0 for p in prices],
    })
    # ATR is 2.0, 0.5 * ATR = 1.0. 10d range is 0.0 < 1.0 -> TRIGGERED
    res_trig = scanners.scan_bull_flag(df, atr=2.0)
    assert res_trig["status"] == "TRIGGERED"

    # WAITING case: wide 10d range
    prices[-10:] = [120.0, 135.0, 122.0, 134.0, 120.0, 135.0, 121.0, 133.0, 120.0, 135.0]
    df_wait = pd.DataFrame({"close": prices})
    res_wait = scanners.scan_bull_flag(df_wait, atr=2.0)
    assert res_wait["status"] == "WAITING"


def test_scan_oversold_reversion():
    # RSI < 30 and price within 2% of 200-DMA -> TRIGGERED
    res_trig = scanners.scan_oversold_reversion(rsi=25.0, close=99.0, dma200=100.0)
    assert res_trig["status"] == "TRIGGERED"

    # RSI >= 30 -> WAITING
    res_wait1 = scanners.scan_oversold_reversion(rsi=35.0, close=99.0, dma200=100.0)
    assert res_wait1["status"] == "WAITING"

    # Price > 2% away from 200-DMA -> WAITING
    res_wait2 = scanners.scan_oversold_reversion(rsi=25.0, close=90.0, dma200=100.0)
    assert res_wait2["status"] == "WAITING"



def test_discover_nse_opportunities_amfi_and_4_engines():
    from market_data_mcp.server import discover_nse_opportunities

    res = discover_nse_opportunities()
    assert len(res["large_cap_candidates"]) == 10
    assert len(res["mid_cap_candidates"]) == 15
    assert len(res["small_cap_candidates"]) == 20
    assert res["sector_count"] >= 8
    assert res["targets"]["targets_met"] is True
    assert set(res["engines"].keys()) == {
        "Fundamental Growth",
        "Technical Breakouts",
        "Emerging Leaders",
        "Mean Reversion",
    }
    assert res["source_url"].startswith("https://")
    assert len(res["content_sha256"]) == 64

    sample = res["all_candidates"][0]
    for key in (
        "fundamental_20",
        "earnings_15",
        "technical_20",
        "relative_strength_15",
        "volume_delivery_10",
        "sector_momentum_10",
        "risk_liquidity_10",
        "total_score",
        "conviction_tier",
        "cap_category",
        "source_url",
        "content_sha256",
    ):
        assert key in sample
