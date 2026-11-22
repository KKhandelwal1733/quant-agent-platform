"""Position sizing engine — pure deterministic arithmetic.

Implements 1% equity risk cap and 25% single-stock portfolio weight cap.
"""

from __future__ import annotations

import math


def compute_size(
    equity: float,
    risk_pct: float,
    entry: float,
    stop: float,
    max_weight_pct: float = 25.0,
) -> dict:
    """Compute position size in shares satisfying both risk-cap and weight-cap.

    Args:
        equity: Total portfolio equity / capital in ₹.
        risk_pct: Max risk percentage of equity (e.g. 1.0 for 1%).
        entry: Planned entry price per share in ₹.
        stop: Planned stop-loss price per share in ₹.
        max_weight_pct: Maximum single-stock allocation as % of equity (default 25.0).

    Returns:
        Dict with position_size, risk_per_share, max_risk, shares_by_risk,
        shares_by_weight, actual_risk_pct, and actual_weight_pct.
    """
    if equity <= 0:
        raise ValueError("equity must be positive")
    if entry <= 0:
        raise ValueError("entry must be positive")
    if stop <= 0:
        raise ValueError("stop must be positive")
    if risk_pct <= 0:
        raise ValueError("risk_pct must be positive")

    risk_per_share = abs(entry - stop)
    if risk_per_share == 0:
        raise ValueError("entry and stop prices cannot be identical (zero risk per share)")

    max_risk = equity * (risk_pct / 100.0)
    shares_by_risk = math.floor(max_risk / risk_per_share)
    shares_by_weight = math.floor((equity * (max_weight_pct / 100.0)) / entry)

    position_size = max(0, min(shares_by_risk, shares_by_weight))

    actual_risk_pct = (position_size * risk_per_share / equity) * 100.0 if equity > 0 else 0.0
    actual_weight_pct = (position_size * entry / equity) * 100.0 if equity > 0 else 0.0

    return {
        "position_size": int(position_size),
        "risk_per_share": round(risk_per_share, 4),
        "max_risk": round(max_risk, 2),
        "shares_by_risk": int(shares_by_risk),
        "shares_by_weight": int(shares_by_weight),
        "actual_risk_pct": round(actual_risk_pct, 4),
        "actual_weight_pct": round(actual_weight_pct, 4),
    }
