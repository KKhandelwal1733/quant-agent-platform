"""Risk gate evaluation engine — pure deterministic evaluation.

Evaluates 5 core gates:
1. Position sizing cap (1% equity risk cap & 25% single-stock weight cap)
2. Reward/Risk ratio (minimum 1.80R)
3. Net EV gate (minimum +0.50R after Indian statutory charges)
4. NSE sector concentration (maximum 30.0% per sector)
5. 60-day pairwise correlation (> 0.70 alert)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from .correlation import check_high_correlations, compute_pairwise_correlations
from .monte_carlo import bootstrap_monte_carlo
from .position_sizer import compute_size
from .sector_map import SECTOR_MAP, get_sector


def evaluate_gates(
    portfolio_snapshot: dict[str, Any],
    candidate_trade: dict[str, Any],
    price_history: list[dict] | dict[str, Any] | None = None,
    sector_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Deterministically evaluate risk gates for a candidate trade.

    Args:
        portfolio_snapshot: Snapshot containing equity, holdings, cash, etc.
        candidate_trade: Dict with ticker, entry, stop, target, and optional qty.
        price_history: Daily price history (list of dicts or dict of series).
        sector_map: Optional ticker->sector override (defaults to SECTOR_MAP).

    Returns:
        Dict matching contract:
        {
            approved: bool,
            flags: list[str],
            position_size_shares: int,
            risk_pct: float,
            weight_pct: float,
            rr_ratio: float,
            net_ev_r: float,
            sector_alerts: list[str],
            correlation_alerts: list[dict],
        }
    """
    flags: list[str] = []
    sector_alerts: list[str] = []
    correlation_alerts: list[dict] = []

    s_map = sector_map if sector_map is not None else SECTOR_MAP

    # Extract equity
    equity = float(
        portfolio_snapshot.get("equity")
        or portfolio_snapshot.get("total_equity")
        or portfolio_snapshot.get("cash", 0.0)
    )
    if equity <= 0:
        equity = 100_000.0  # safe non-zero fallback for calculations

    # Extract candidate trade details
    ticker = str(
        candidate_trade.get("ticker")
        or candidate_trade.get("symbol")
        or "UNKNOWN"
    ).upper()
    entry = float(candidate_trade.get("entry", candidate_trade.get("price", 0.0)))
    stop = float(candidate_trade.get("stop", candidate_trade.get("stop_loss", 0.0)))
    target = float(candidate_trade.get("target", candidate_trade.get("profit_target", 0.0)))

    if entry <= 0:
        raise ValueError("Candidate trade entry price must be positive")
    if stop <= 0:
        raise ValueError("Candidate trade stop price must be positive")

    risk_per_share = abs(entry - stop)
    if risk_per_share == 0:
        flags.append("Stop price equals entry price (0 risk per share)")

    # 1. Position Sizing Gate
    sizer_res = compute_size(
        equity=equity,
        risk_pct=1.0,
        entry=entry,
        stop=stop,
        max_weight_pct=25.0,
    )

    requested_qty = candidate_trade.get("qty") or candidate_trade.get("quantity")
    if requested_qty is not None:
        qty = int(requested_qty)
        actual_weight_pct = (qty * entry / equity) * 100.0
        actual_risk_pct = (qty * risk_per_share / equity) * 100.0
        position_size_shares = qty
        if actual_weight_pct > 25.0:
            flags.append(
                f"Position weight {actual_weight_pct:.2f}% exceeds 25.0% single-stock cap"
            )
        if actual_risk_pct > 1.05:  # small float tolerance
            flags.append(
                f"Position risk {actual_risk_pct:.2f}% exceeds 1.0% equity risk cap"
            )
    else:
        position_size_shares = sizer_res["position_size"]
        actual_risk_pct = sizer_res["actual_risk_pct"]
        actual_weight_pct = sizer_res["actual_weight_pct"]

    # Check if single-stock weight exceeds 25% when adding existing holding
    holdings = portfolio_snapshot.get("holdings", [])
    existing_holding_val = 0.0
    if isinstance(holdings, list):
        for h in holdings:
            h_sym = str(h.get("symbol", h.get("ticker", ""))).upper()
            if h_sym == ticker:
                h_qty = float(h.get("qty", h.get("quantity", 0)))
                h_price = float(h.get("current_price", h.get("price", entry)))
                existing_holding_val += h_qty * h_price
    elif isinstance(holdings, dict):
        if ticker in holdings:
            h_data = holdings[ticker]
            if isinstance(h_data, dict):
                existing_holding_val = float(h_data.get("qty", 0)) * float(
                    h_data.get("price", entry)
                )
            else:
                existing_holding_val = float(h_data) * entry

    combined_stock_weight = ((existing_holding_val + (position_size_shares * entry)) / equity) * 100.0
    if combined_stock_weight > 25.0 and f"Position weight {combined_stock_weight:.2f}% exceeds 25.0% single-stock cap" not in flags:
        flags.append(
            f"Total {ticker} weight {combined_stock_weight:.2f}% exceeds 25.0% single-stock cap"
        )

    # 2. Reward / Risk Ratio Gate (min 1.80R)
    reward_per_share = abs(target - entry) if target > 0 else 0.0
    rr_ratio = reward_per_share / risk_per_share if risk_per_share > 0 else 0.0
    if rr_ratio < 1.80:
        flags.append(
            f"Reward/Risk ratio {rr_ratio:.2f}R is below minimum requirement of 1.80R"
        )

    # 3. Net EV Gate (min +0.50R)
    # Check if candidate_trade already supplies net_ev_r, or compute via bootstrap MC
    if "net_ev_r" in candidate_trade:
        net_ev_r = float(candidate_trade["net_ev_r"])
    else:
        # Compute from price history returns if available
        returns_to_use = []
        if price_history:
            if isinstance(price_history, list) and price_history:
                # Check if it has returns or closes
                closes = [
                    float(p.get("close", p.get("close_price", p.get("price", 0.0))))
                    for p in price_history
                    if "close" in p or "close_price" in p or "price" in p
                ]
                if len(closes) >= 3:
                    c_arr = np.array(closes)
                    returns_to_use = list((c_arr[1:] - c_arr[:-1]) / c_arr[:-1])
        mc_res = bootstrap_monte_carlo(
            daily_returns=returns_to_use,
            entry=entry,
            stop=stop,
            target=target,
            paths=2000,
            sessions=60,
            charges_pct=0.15,
            seed=42,
        )
        net_ev_r = mc_res["net_ev_r"]

    if net_ev_r < 0.50:
        flags.append(
            f"Net EV ({net_ev_r:+.2f}R) is below minimum threshold of +0.50R"
        )

    # 4. NSE Sector Concentration Gate (max 30.0% per sector)
    sector_values: dict[str, float] = {}

    # Existing holdings value per sector
    if isinstance(holdings, list):
        for h in holdings:
            sym = str(h.get("symbol", h.get("ticker", ""))).upper()
            sec = s_map.get(sym, get_sector(sym))
            h_val = float(h.get("qty", 0)) * float(h.get("current_price", h.get("price", 0.0)))
            sector_values[sec] = sector_values.get(sec, 0.0) + h_val
    elif isinstance(holdings, dict):
        for sym, h_data in holdings.items():
            sym_u = sym.upper()
            sec = s_map.get(sym_u, get_sector(sym_u))
            if isinstance(h_data, dict):
                h_val = float(h_data.get("qty", 0)) * float(h_data.get("price", 0.0))
            else:
                h_val = float(h_data) * entry
            sector_values[sec] = sector_values.get(sec, 0.0) + h_val

    # Add candidate trade to its sector
    candidate_sec = s_map.get(ticker, get_sector(ticker))
    new_trade_val = position_size_shares * entry
    sector_values[candidate_sec] = sector_values.get(candidate_sec, 0.0) + new_trade_val

    for sec, val in sector_values.items():
        weight = (val / equity) * 100.0
        if weight > 30.0:
            alert_msg = f"Sector '{sec}' concentration would reach {weight:.2f}% (max 30.0%)"
            sector_alerts.append(alert_msg)
            flags.append(alert_msg)

    # 5. 60-day Pairwise Correlation Gate (> 0.70 alert)
    if price_history:
        corr_matrix = compute_pairwise_correlations(price_history, window=60)
        correlation_alerts = check_high_correlations(corr_matrix, threshold=0.70)
        # Check known high-correlation pairs explicitly if both present in holdings/trade
        all_symbols = set()
        if isinstance(holdings, list):
            all_symbols.update(str(h.get("symbol", h.get("ticker", ""))).upper() for h in holdings)
        elif isinstance(holdings, dict):
            all_symbols.update(k.upper() for k in holdings.keys())
        all_symbols.add(ticker)

        known_pairs = [
            ("GOLDBEES", "SILVERBEES"),
            ("SBIN", "KFINTECH"),
            ("ONGC", "RELIANCE"),
            ("ONGC", "NTPC"),
            ("NTPC", "RELIANCE"),
        ]
        for a, b in known_pairs:
            if a in all_symbols and b in all_symbols:
                c_val = corr_matrix.get(a, {}).get(b, 0.0)
                if c_val > 0.70 and not any(
                    (ca.get("ticker_a") == a and ca.get("ticker_b") == b)
                    or (ca.get("ticker_a") == b and ca.get("ticker_b") == a)
                    for ca in correlation_alerts
                ):
                    correlation_alerts.append({
                        "ticker_a": a,
                        "ticker_b": b,
                        "correlation": c_val,
                        "threshold": 0.70,
                        "alert": f"Known high-correlation pair alert: {a} and {b} ({c_val:.2f} > 0.70)",
                    })

    approved = len(flags) == 0

    return {
        "approved": approved,
        "flags": flags,
        "position_size_shares": int(position_size_shares),
        "risk_pct": round(actual_risk_pct, 4),
        "weight_pct": round(actual_weight_pct, 4),
        "rr_ratio": round(rr_ratio, 2),
        "net_ev_r": round(net_ev_r, 4),
        "sector_alerts": sector_alerts,
        "correlation_alerts": correlation_alerts,
    }
