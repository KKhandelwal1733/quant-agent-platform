"""FastMCP server for stateless risk mathematics in quantitative trading.

CRITICAL: ZERO database access. All data arrives via tool arguments.
Deterministic calculations only — no LLM arithmetic.
"""

from __future__ import annotations

from typing import Any

try:
    from fastmcp import FastMCP
except ImportError:
    # Graceful fallback shim when fastmcp package is not yet installed in runtime
    class FastMCP:  # type: ignore[no-redef]
        def __init__(self, name: str = "fastmcp", **kwargs: Any) -> None:
            self.name = name
            self._tools: dict[str, Any] = {}

        def tool(self, name: str | None = None, description: str | None = None):
            def decorator(fn: Any) -> Any:
                tool_name = name or fn.__name__
                self._tools[tool_name] = fn
                return fn
            return decorator

        def run(self, *args: Any, **kwargs: Any) -> None:
            pass

from .correlation import check_high_correlations, compute_pairwise_correlations
from .indian_charges import calculate_charges
from .monte_carlo import bootstrap_monte_carlo, replay_historical
from .position_sizer import compute_size
from .risk_gates import evaluate_gates

mcp = FastMCP("risk_math_mcp")


@mcp.tool()
def evaluate_risk_gates(
    portfolio_snapshot: dict[str, Any],
    candidate_trade: dict[str, Any],
    price_history: list[dict] | None = None,
) -> dict[str, Any]:
    """Deterministically evaluate risk gates for a candidate trade.

    Gates:
    - 1% equity risk cap & 25% single-stock weight cap
    - Reward/Risk ratio >= 1.80R
    - Net EV >= +0.50R after statutory charges
    - NSE sector concentration <= 30.0%
    - 60-day pairwise correlation <= 0.70

    Returns:
        Dict with approved, flags, position_size_shares, risk_pct, weight_pct,
        rr_ratio, net_ev_r, sector_alerts, and correlation_alerts.
    """
    return evaluate_gates(
        portfolio_snapshot=portfolio_snapshot,
        candidate_trade=candidate_trade,
        price_history=price_history,
    )


@mcp.tool()
def run_monte_carlo(
    ticker: str,
    entry: float,
    stop: float,
    target: float,
    paths: int = 10000,
    replay_sessions: int = 60,
    price_history: list[dict] | None = None,
) -> dict[str, Any]:
    """Run Part A (60-session historical base-rate replay) and Part B (10k bootstrap Monte Carlo).

    Args:
        ticker: Symbol/ticker of the instrument.
        entry: Planned entry price.
        stop: Stop-loss price.
        target: Profit target price.
        paths: Number of bootstrap paths (default 10,000).
        replay_sessions: Historical session replay window (default 60).
        price_history: Historical OHLCV list of dicts.

    Returns:
        Dict containing Part A replay metrics, Part B bootstrap MC metrics,
        and final edge verdict.
    """
    ohlcv = price_history or []
    part_a = replay_historical(
        ohlcv=ohlcv,
        entry=entry,
        stop=stop,
        target=target,
        sessions=replay_sessions,
    )

    daily_returns: list[float] = []
    if ohlcv:
        closes = [
            float(b.get("close", b.get("c", b.get("price", entry))))
            for b in ohlcv
            if "close" in b or "c" in b or "price" in b
        ]
        if len(closes) >= 2:
            import numpy as np
            c_arr = np.array(closes)
            daily_returns = list((c_arr[1:] - c_arr[:-1]) / c_arr[:-1])

    part_b = bootstrap_monte_carlo(
        daily_returns=daily_returns,
        entry=entry,
        stop=stop,
        target=target,
        paths=paths,
        sessions=replay_sessions,
        charges_pct=0.15,
    )

    return {
        "ticker": ticker,
        "entry": entry,
        "stop": stop,
        "target": target,
        "part_a": part_a,
        "part_b": part_b,
        # Direct access convenience fields
        "historical_hit_target_pct": part_a["historical_hit_target_pct"],
        "historical_hit_stop_pct": part_a["historical_hit_stop_pct"],
        "historical_still_open_pct": part_a["historical_still_open_pct"],
        "p_hit_target_first": part_b["p_hit_target_first"],
        "p_hit_stop_first": part_b["p_hit_stop_first"],
        "p_still_open_60d": part_b["p_still_open_60d"],
        "net_ev_r": part_b["net_ev_r"],
        "gross_ev_r": part_b["gross_ev_r"],
        "mae_r": part_b["mae_r"],
        "mfe_r": part_b["mfe_r"],
        "max_drawdown_pct": part_b["max_drawdown_pct"],
        "verdict": part_b["verdict"],
    }


@mcp.tool()
def calculate_indian_charges(
    side: str,
    qty: int,
    price: float,
    slippage_bps: float = 0.0,
    reserved_cash: float = 0.0,
) -> dict[str, Any]:
    """Deterministically calculate all Indian statutory charges and slippage for equity delivery.

    Components:
    - Brokerage: 0.03% or ₹20 (lower)
    - STT: 0.025% on sell-side turnover
    - Exchange txn fee: 0.00345%
    - GST: 18% on (brokerage + exchange txn)
    - SEBI fee: 0.0001%
    - Stamp duty: 0.015% on buy-side turnover
    - Slippage: slippage_bps basis points on turnover
    """
    res = calculate_charges(side=side, qty=qty, price=price, slippage_bps=slippage_bps)
    res["reserved_cash"] = round(float(reserved_cash), 2)
    return res


@mcp.tool()
def compute_position_size(
    equity: float,
    risk_pct: float,
    entry: float,
    stop: float,
    max_weight_pct: float = 25.0,
) -> dict[str, Any]:
    """Deterministically compute position size capped by 1% equity risk and 25% single-stock weight.

    Formula:
        risk_per_share = abs(entry - stop)
        max_risk = equity * (risk_pct / 100.0)
        shares_by_risk = floor(max_risk / risk_per_share)
        shares_by_weight = floor((equity * max_weight_pct / 100.0) / entry)
        position_size = min(shares_by_risk, shares_by_weight)
    """
    return compute_size(
        equity=equity,
        risk_pct=risk_pct,
        entry=entry,
        stop=stop,
        max_weight_pct=max_weight_pct,
    )


def main():
    mcp.run()


if __name__ == "__main__":
    main()
