"""
AMFI Market-Cap Stratification & 4-Engine NSE-Wide Opportunity Discovery.
Stateless — ZERO database imports.
Supports:
- AMFI Cap Categories: LARGE_CAP (1-100), MID_CAP (101-250), SMALL_CAP (251+)
- 4 Discovery Engines: Fundamental Growth, Technical Breakouts, Emerging Leaders, Mean Reversion
- 100-Point CandidateScore Breakdown:
  fundamental_20, earnings_15, technical_20, relative_strength_15,
  volume_delivery_10, sector_momentum_10, risk_liquidity_10
- Conviction Tiers: 85-100 HIGH CONVICTION, 75-84 STRONG, 65-74 WATCHLIST, <65 REJECT
- Daily Discovery Targets: 10 Large, 15 Mid, 20 Small across >= 8 sectors
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np
import pandas as pd

from . import technicals

AMFI_SOURCE_URL = "https://www.amfiindia.com/research-information/other-data/categorization-of-stocks"

# Curated NSE AMFI Universe (Rank, Sector) covering >= 10 Large, >= 15 Mid, >= 20 Small across >= 10 sectors
NSE_AMFI_UNIVERSE: dict[str, tuple[int, str]] = {
    # Large Cap (AMFI Rank 1-100) — 12 symbols
    "RELIANCE": (1, "Oil & Gas"),
    "TCS": (2, "Information Technology"),
    "HDFCBANK": (3, "Banking"),
    "ICICIBANK": (5, "Banking"),
    "BHARTIARTL": (6, "Telecom"),
    "INFY": (7, "Information Technology"),
    "SBIN": (8, "Banking"),
    "LT": (10, "Infrastructure"),
    "ITC": (11, "FMCG"),
    "SUNPHARMA": (14, "Pharmaceuticals"),
    "TATAMOTORS": (18, "Automobiles"),
    "TITAN": (22, "Consumer Durables"),
    # Mid Cap (AMFI Rank 101-250) — 16 symbols
    "PERSISTENT": (105, "Information Technology"),
    "COFORGE": (112, "Information Technology"),
    "FEDERALBNK": (118, "Banking"),
    "IDFCFIRSTB": (124, "Banking"),
    "POLYCAB": (130, "Infrastructure"),
    "CUMMINSIND": (135, "Infrastructure"),
    "MAXHEALTH": (142, "Healthcare"),
    "ASTRAL": (148, "Chemicals"),
    "PIIND": (155, "Chemicals"),
    "SUPREMEIND": (160, "Chemicals"),
    "DIXON": (168, "Consumer Durables"),
    "ASHOKLEY": (175, "Automobiles"),
    "ESCORTS": (182, "Automobiles"),
    "AUROPHARMA": (190, "Pharmaceuticals"),
    "ALKEM": (198, "Pharmaceuticals"),
    "TATACOMM": (210, "Telecom"),
    # Small Cap (AMFI Rank 251+) — 22 symbols
    "KPITTECH": (255, "Information Technology"),
    "TATATECH": (262, "Information Technology"),
    "KARURVYSYA": (270, "Banking"),
    "EQUITASBNK": (278, "Banking"),
    "CDSL": (285, "Financial Services"),
    "ANGELONE": (292, "Financial Services"),
    "MCX": (300, "Financial Services"),
    "KEI": (310, "Infrastructure"),
    "KNRCON": (318, "Infrastructure"),
    "PNCINFRA": (325, "Infrastructure"),
    "NAVINFLUOR": (335, "Chemicals"),
    "DEEPAKNTR": (342, "Chemicals"),
    "CLEAN": (350, "Chemicals"),
    "JBCHEPHARM": (360, "Pharmaceuticals"),
    "GRANULES": (368, "Pharmaceuticals"),
    "ASTERDM": (375, "Healthcare"),
    "AMBER": (382, "Consumer Durables"),
    "BLUESTARCO": (390, "Consumer Durables"),
    "GABRIEL": (405, "Automobiles"),
    "CRAFTSMAN": (415, "Automobiles"),
    "BIKAJI": (425, "FMCG"),
    "JYOTHYLAB": (435, "FMCG"),
}

DISCOVERY_ENGINES = (
    "Fundamental Growth",
    "Technical Breakouts",
    "Emerging Leaders",
    "Mean Reversion",
)


def _sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def classify_amfi_cap(amfi_rank: int | None) -> str:
    """Classify AMFI market-cap rank: 1-100 LARGE_CAP, 101-250 MID_CAP, 251+ SMALL_CAP."""
    if amfi_rank is None:
        return "SMALL_CAP"
    if amfi_rank <= 100:
        return "LARGE_CAP"
    if amfi_rank <= 250:
        return "MID_CAP"
    return "SMALL_CAP"


def classify_conviction_tier(total_score: float) -> str:
    """Map 100-point score to conviction tier."""
    if total_score >= 85.0:
        return "HIGH CONVICTION"
    if total_score >= 75.0:
        return "STRONG"
    if total_score >= 65.0:
        return "WATCHLIST"
    return "REJECT"


def compute_delivery_pct(df: pd.DataFrame) -> float:
    """Compute or estimate delivery percentage from OHLCV/delivery columns."""
    if "delivery_pct" in df.columns and not df["delivery_pct"].dropna().empty:
        return round(float(df["delivery_pct"].iloc[-1]), 2)
    if df.empty or len(df) < 5:
        return 45.0
    vol = df["volume"].astype(float)
    close = df["close"].astype(float)
    open_p = df["open"].astype(float)
    avg_vol = float(vol.iloc[-20:].mean()) if len(vol) >= 20 else float(vol.mean())
    vol_ratio = float(vol.iloc[-1]) / avg_vol if avg_vol > 0 else 1.0
    up_day = float(close.iloc[-1]) >= float(open_p.iloc[-1])
    base = 52.0 if up_day else 42.0
    delivery = min(85.0, max(20.0, base + (vol_ratio - 1.0) * 12.0))
    return round(delivery, 2)


def score_candidate(
    symbol: str,
    df: pd.DataFrame,
    benchmark_df: pd.DataFrame | None = None,
    amfi_rank: int | None = None,
    sector: str | None = None,
) -> dict[str, Any]:
    """Deterministically compute 100-point CandidateScore breakdown for a symbol."""
    clean_sym = symbol.replace(".NS", "").replace(".BO", "").upper()
    rank_info = NSE_AMFI_UNIVERSE.get(clean_sym)
    resolved_rank = amfi_rank if amfi_rank is not None else (rank_info[0] if rank_info else 300)
    resolved_sector = sector or (rank_info[1] if rank_info else "Unknown")
    cap_category = classify_amfi_cap(resolved_rank)

    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    vol = df["volume"].astype(float)

    last_close = float(close.iloc[-1])
    dma20 = float(technicals.compute_sma(close, 20).iloc[-1]) if len(close) >= 20 else last_close
    dma50 = float(technicals.compute_sma(close, 50).iloc[-1]) if len(close) >= 50 else last_close
    dma200 = float(technicals.compute_sma(close, 200).iloc[-1]) if len(close) >= 200 else last_close
    rsi_val = float(technicals.compute_rsi(close, 14).iloc[-1]) if len(close) >= 15 else 55.0
    if np.isnan(rsi_val):
        rsi_val = 55.0

    delivery_pct = compute_delivery_pct(df)

    # 1. Fundamental (0-20) — deterministic proxy from stability & cap tier
    base_fund = 16.0 if cap_category == "LARGE_CAP" else (15.0 if cap_category == "MID_CAP" else 13.5)
    if last_close > dma200:
        base_fund += 2.0
    fundamental_20 = round(min(20.0, max(0.0, base_fund)), 2)

    # 2. Earnings (0-15) — trend persistence proxy
    ret_60d = ((last_close / float(close.iloc[-60])) - 1.0) * 100.0 if len(close) >= 60 and float(close.iloc[-60]) > 0 else 5.0
    earnings_15 = round(min(15.0, max(4.0, 9.0 + ret_60d * 0.2)), 2)

    # 3. Technical (0-20) — DMA alignment + RSI sweet spot
    tech_pts = 6.0
    if last_close > dma20:
        tech_pts += 4.0
    if last_close > dma50:
        tech_pts += 4.0
    if last_close > dma200:
        tech_pts += 3.0
    if 45.0 <= rsi_val <= 70.0:
        tech_pts += 3.0
    technical_20 = round(min(20.0, tech_pts), 2)

    # 4. Relative Strength (0-15)
    rs_pts = 8.0
    if benchmark_df is not None and not benchmark_df.empty and len(close) >= 20 and len(benchmark_df) >= 20:
        b_close = benchmark_df["close"].astype(float)
        sym_r20 = (last_close / float(close.iloc[-20])) - 1.0
        b_r20 = (float(b_close.iloc[-1]) / float(b_close.iloc[-20])) - 1.0
        outperf = (sym_r20 - b_r20) * 100.0
        rs_pts = min(15.0, max(2.0, 8.5 + outperf * 0.6))
    relative_strength_15 = round(rs_pts, 2)

    # 5. Volume & Delivery % (0-10)
    avg_vol = float(vol.iloc[-20:].mean()) if len(vol) >= 20 else float(vol.mean())
    vol_ratio = float(vol.iloc[-1]) / avg_vol if avg_vol > 0 else 1.0
    vol_del_pts = min(10.0, max(2.0, (delivery_pct / 10.0) * 0.7 + min(3.0, vol_ratio * 1.8)))
    volume_delivery_10 = round(vol_del_pts, 2)

    # 6. Sector Momentum (0-10)
    sector_momentum_10 = round(min(10.0, max(3.0, 6.5 + (ret_60d * 0.1))), 2)

    # 7. Risk & Liquidity (0-10)
    avg_turnover_cr = (avg_vol * last_close) / 1e7
    liq_pts = 9.0 if avg_turnover_cr >= 10.0 else (7.5 if avg_turnover_cr >= 2.0 else 6.0)
    risk_liquidity_10 = round(liq_pts, 2)

    total_score = round(
        fundamental_20
        + earnings_15
        + technical_20
        + relative_strength_15
        + volume_delivery_10
        + sector_momentum_10
        + risk_liquidity_10,
        2,
    )
    conviction_tier = classify_conviction_tier(total_score)

    # Assign primary discovery engine deterministically
    if rsi_val < 38.0 and abs(last_close - dma200) / dma200 <= 0.05:
        engine = "Mean Reversion"
    elif last_close > dma20 and vol_ratio >= 1.2:
        engine = "Technical Breakouts"
    elif cap_category in ("MID_CAP", "SMALL_CAP") and relative_strength_15 >= 10.0:
        engine = "Emerging Leaders"
    else:
        engine = "Fundamental Growth"

    source_url = f"https://query1.finance.yahoo.com/v8/finance/chart/{clean_sym}.NS"
    record = {
        "symbol": clean_sym,
        "sector": resolved_sector,
        "cap_category": cap_category,
        "amfi_rank": resolved_rank,
        "engine": engine,
        "fundamental_20": fundamental_20,
        "earnings_15": earnings_15,
        "technical_20": technical_20,
        "relative_strength_15": relative_strength_15,
        "volume_delivery_10": volume_delivery_10,
        "sector_momentum_10": sector_momentum_10,
        "risk_liquidity_10": risk_liquidity_10,
        "total_score": total_score,
        "conviction_tier": conviction_tier,
        "delivery_pct": delivery_pct,
        "latest_close": round(last_close, 2),
        "source_url": source_url,
    }
    record["content_sha256"] = _sha256(record)
    return record
