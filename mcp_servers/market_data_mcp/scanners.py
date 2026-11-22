"""
Breakout, bull-flag, oversold scanners.
All logic is deterministic — no LLM calls.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import technicals


def scan_breakout_20d(ohlcv_df: pd.DataFrame) -> dict:
    """
    20-day breakout: latest close > max(close[-20:]) (excluding today).
    Returns {status, signal_details}.
    """
    if len(ohlcv_df) < 21:
        return {"status": "WAITING", "signal_details": "Insufficient data (<21 bars)"}
    close = ohlcv_df["close"]
    latest_close = float(close.iloc[-1])
    prior_max = float(close.iloc[-21:-1].max())
    if latest_close > prior_max:
        return {
            "status": "TRIGGERED",
            "signal_details": f"Close {latest_close:.2f} broke 20d high {prior_max:.2f}",
        }
    return {
        "status": "WAITING",
        "signal_details": f"Close {latest_close:.2f} below 20d high {prior_max:.2f}",
    }


def scan_orb(ohlcv_df: pd.DataFrame) -> dict:
    """
    Opening Range Breakout (EOD approximation):
    Latest close > first bar's high of the day.
    """
    if ohlcv_df.empty:
        return {"status": "WAITING", "signal_details": "No data"}
    first_bar_high = float(ohlcv_df["high"].iloc[-1])
    # For daily bars the ORB is approximated: close > open AND close == high (strong day)
    latest_close = float(ohlcv_df["close"].iloc[-1])
    latest_open = float(ohlcv_df["open"].iloc[-1])
    if latest_close > latest_open and latest_close >= first_bar_high * 0.998:
        return {
            "status": "TRIGGERED",
            "signal_details": f"Close {latest_close:.2f} above open-range high {first_bar_high:.2f}",
        }
    return {
        "status": "WAITING",
        "signal_details": f"Close {latest_close:.2f} did not break ORB high {first_bar_high:.2f}",
    }


def scan_bull_flag(ohlcv_df: pd.DataFrame, atr: float) -> dict:
    """
    Bull-flag / high-tight consolidation:
    - 10-day price range < 0.5 * ATR(14)
    - After a 20%+ run-up in the prior 30 days.
    """
    if len(ohlcv_df) < 40:
        return {"status": "WAITING", "signal_details": "Insufficient data (<40 bars)"}
    close = ohlcv_df["close"]
    recent_10 = close.iloc[-10:]
    range_10d = float(recent_10.max() - recent_10.min())
    # run-up: close 10 days ago vs close 40 days ago
    close_30d_ago = float(close.iloc[-40])
    close_10d_ago = float(close.iloc[-10])
    runup_pct = (close_10d_ago - close_30d_ago) / close_30d_ago * 100.0 if close_30d_ago > 0 else 0.0
    tight = range_10d < 0.5 * atr
    strong_runup = runup_pct >= 20.0
    if tight and strong_runup:
        return {
            "status": "TRIGGERED",
            "signal_details": (
                f"10d range {range_10d:.2f} < 0.5*ATR({atr:.2f})={0.5*atr:.2f}; "
                f"prior 30d runup {runup_pct:.1f}%"
            ),
        }
    return {
        "status": "WAITING",
        "signal_details": (
            f"10d range {range_10d:.2f} vs 0.5*ATR={0.5*atr:.2f}; runup {runup_pct:.1f}%"
        ),
    }


def scan_oversold_reversion(rsi: float, close: float, dma200: float) -> dict:
    """
    Oversold mean-reversion: RSI(14) < 30 AND price within 2% of 200-DMA.
    """
    if np.isnan(rsi) or np.isnan(dma200) or dma200 == 0:
        return {"status": "WAITING", "signal_details": "Indicator data unavailable"}
    pct_from_dma = abs(close - dma200) / dma200 * 100.0
    if rsi < 30.0 and pct_from_dma <= 2.0:
        return {
            "status": "TRIGGERED",
            "signal_details": f"RSI {rsi:.1f} < 30 & price {close:.2f} within {pct_from_dma:.1f}% of 200-DMA {dma200:.2f}",
        }
    return {
        "status": "WAITING",
        "signal_details": f"RSI {rsi:.1f}, distance from 200-DMA {pct_from_dma:.1f}%",
    }
