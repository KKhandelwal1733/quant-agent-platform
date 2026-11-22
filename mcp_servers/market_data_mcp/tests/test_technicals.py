import numpy as np
import pandas as pd
import pytest

from market_data_mcp import technicals


def test_compute_sma():
    s = pd.Series([10.0, 20.0, 30.0, 40.0, 50.0])
    sma3 = technicals.compute_sma(s, window=3)
    assert np.isnan(sma3.iloc[0])
    assert np.isnan(sma3.iloc[1])
    assert sma3.iloc[2] == pytest.approx(20.0)
    assert sma3.iloc[3] == pytest.approx(30.0)
    assert sma3.iloc[4] == pytest.approx(40.0)


def test_compute_pivots():
    pivots = technicals.compute_pivots(high=110.0, low=90.0, close=100.0)
    # P = (110+90+100)/3 = 100.0
    assert pivots["pivot"] == pytest.approx(100.0)
    # S1 = 2*P - H = 200 - 110 = 90.0
    assert pivots["s1"] == pytest.approx(90.0)
    # S2 = P - (H - L) = 100 - 20 = 80.0
    assert pivots["s2"] == pytest.approx(80.0)
    # R1 = 2*P - L = 200 - 90 = 110.0
    assert pivots["r1"] == pytest.approx(110.0)
    # R2 = P + (H - L) = 100 + 20 = 120.0
    assert pivots["r2"] == pytest.approx(120.0)


def test_compute_vwap_proxy():
    # close: [100, 110], vol: [10, 20]
    # vwap at 2 = (100*10 + 110*20) / (10 + 20) = (1000 + 2200) / 30 = 3200 / 30 = 106.6667
    close = pd.Series([100.0, 110.0, 120.0])
    volume = pd.Series([10.0, 20.0, 30.0])
    vwap = technicals.compute_vwap_proxy(close, volume, window=2)
    assert np.isnan(vwap.iloc[0])
    assert vwap.iloc[1] == pytest.approx((1000.0 + 2200.0) / 30.0)
    # at index 2: window 2 uses rows 1 and 2: (110*20 + 120*30) / (20 + 30) = (2200 + 3600) / 50 = 116.0
    assert vwap.iloc[2] == pytest.approx(116.0)


def test_compute_atr():
    # 20 bars of data
    np.random.seed(42)
    high = pd.Series([105.0 + i for i in range(20)])
    low = pd.Series([95.0 + i for i in range(20)])
    close = pd.Series([100.0 + i for i in range(20)])
    atr = technicals.compute_atr(high, low, close, period=14)
    assert np.isnan(atr.iloc[12])
    # The 14th bar (index 13) must be non-nan
    assert not np.isnan(atr.iloc[13])
    # True range for all these is 10.0 (high - low = 10, shift diffs <= 10)
    assert atr.iloc[13] == pytest.approx(10.0)
    assert atr.iloc[19] == pytest.approx(10.0)


def test_compute_rsi():
    # Continuous upward series -> RSI should approach 100
    close = pd.Series([float(i) for i in range(30)])
    rsi = technicals.compute_rsi(close, period=14)
    assert np.isnan(rsi.iloc[13])
    assert not np.isnan(rsi.iloc[14])
    # Gain each period is 1.0, loss is 0.0 -> RSI is 100.0
    assert rsi.iloc[14] == pytest.approx(100.0)


def test_compute_relative_strength():
    t_ret = pd.Series([0.01] * 25)
    b_ret = pd.Series([0.01] * 25)
    rs = technicals.compute_relative_strength(t_ret, b_ret, window=20)
    assert np.isnan(rs.iloc[18])
    assert rs.iloc[19] == pytest.approx(1.0)
