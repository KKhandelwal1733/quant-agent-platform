"""
Deterministic technical indicator computations.
All math uses NumPy / pandas — no LLM approximation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_sma(series: pd.Series, window: int) -> pd.Series:
    """Simple Moving Average over *window* periods."""
    return series.rolling(window=window, min_periods=window).mean()


def compute_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> pd.Series:
    """Average True Range using Wilder's smoothing method."""
    h_l = high - low
    h_pc = (high - close.shift(1)).abs()
    l_pc = (low - close.shift(1)).abs()
    tr = pd.concat([h_l, h_pc, l_pc], axis=1).max(axis=1)

    atr = pd.Series(np.nan, index=tr.index, dtype=np.float64)
    # Seed with simple mean of the first *period* true ranges
    atr.iloc[period - 1] = tr.iloc[:period].mean()
    for i in range(period, len(tr)):
        atr.iloc[i] = (atr.iloc[i - 1] * (period - 1) + tr.iloc[i]) / period
    return atr


def compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index using Wilder's smoothing."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta.clip(upper=0.0))

    avg_gain = pd.Series(np.nan, index=close.index, dtype=np.float64)
    avg_loss = pd.Series(np.nan, index=close.index, dtype=np.float64)

    avg_gain.iloc[period] = gain.iloc[1 : period + 1].mean()
    avg_loss.iloc[period] = loss.iloc[1 : period + 1].mean()

    for i in range(period + 1, len(close)):
        avg_gain.iloc[i] = (avg_gain.iloc[i - 1] * (period - 1) + gain.iloc[i]) / period
        avg_loss.iloc[i] = (avg_loss.iloc[i - 1] * (period - 1) + loss.iloc[i]) / period

    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi


def compute_vwap_proxy(
    close: pd.Series,
    volume: pd.Series,
    window: int = 20,
) -> pd.Series:
    """VWAP proxy = cumsum(close*volume) / cumsum(volume) over rolling *window*."""
    cv = close * volume
    return cv.rolling(window=window, min_periods=window).sum() / volume.rolling(
        window=window, min_periods=window
    ).sum()


def compute_pivots(
    high: float | np.floating,
    low: float | np.floating,
    close: float | np.floating,
) -> dict[str, float]:
    """Classic pivot points from prior-day H/L/C (scalar inputs)."""
    h = float(high)
    l_ = float(low)
    c = float(close)
    pivot = (h + l_ + c) / 3.0
    return {
        "pivot": pivot,
        "s1": 2.0 * pivot - h,
        "s2": pivot - (h - l_),
        "r1": 2.0 * pivot - l_,
        "r2": pivot + (h - l_),
    }


def compute_relative_strength(
    ticker_returns: pd.Series,
    benchmark_returns: pd.Series,
    window: int,
) -> pd.Series:
    """Cumulative relative strength = cum_ticker / cum_bench over *window*."""
    cum_t = (1 + ticker_returns).rolling(window=window, min_periods=window).apply(np.prod, raw=True)
    cum_b = (1 + benchmark_returns).rolling(window=window, min_periods=window).apply(np.prod, raw=True)
    return cum_t / cum_b
