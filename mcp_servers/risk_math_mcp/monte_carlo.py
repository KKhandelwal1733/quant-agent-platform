"""Monte Carlo simulation engine — Part A 60-day historical replay & Part B 10k bootstrap.

Vectorized NumPy calculations for path simulation, hitting probabilities, and net EV in R-multiples.
"""

from __future__ import annotations

import numpy as np


def replay_historical(
    ohlcv: list[dict],
    entry: float,
    stop: float,
    target: float,
    sessions: int = 60,
) -> dict:
    """Part A: 60-trading-session historical base-rate replay.

    Simulates forward windows from historical OHLCV data.
    Evaluates whether price reached target first, stop first, or remained open.

    Args:
        ohlcv: List of daily dicts containing 'open', 'high', 'low', 'close'.
        entry: Order entry price.
        stop: Stop-loss price.
        target: Profit target price.
        sessions: Forward window length in sessions (default 60).

    Returns:
        Dict with historical_hit_target_pct, historical_hit_stop_pct, historical_still_open_pct,
        and total_windows_tested.
    """
    if not ohlcv:
        return {
            "historical_hit_target_pct": 0.0,
            "historical_hit_stop_pct": 0.0,
            "historical_still_open_pct": 100.0,
            "total_windows_tested": 0,
        }

    is_long = target > entry
    n = len(ohlcv)
    hits_target = 0
    hits_stop = 0
    still_open = 0
    total_windows = 0

    closes = np.array([float(bar.get("close", bar.get("c", entry))) for bar in ohlcv])
    highs = np.array([float(bar.get("high", bar.get("h", bar.get("close", entry)))) for bar in ohlcv])
    lows = np.array([float(bar.get("low", bar.get("l", bar.get("close", entry)))) for bar in ohlcv])

    # We test windows starting at each session i
    for i in range(n):
        end_idx = min(i + sessions + 1, n)
        if end_idx <= i + 1:
            # End of series, 0 forward steps
            still_open += 1
            total_windows += 1
            continue

        base_close = closes[i]
        if base_close <= 0:
            continue

        # Scale future highs/lows relative to entry price
        window_highs = entry * (highs[i + 1 : end_idx] / base_close)
        window_lows = entry * (lows[i + 1 : end_idx] / base_close)

        hit_t_step = -1
        hit_s_step = -1

        for step in range(len(window_highs)):
            h = window_highs[step]
            l = window_lows[step]

            if is_long:
                t_hit = h >= target
                s_hit = l <= stop
            else:
                t_hit = l <= target
                s_hit = h >= stop

            if t_hit and s_hit:
                # Conservative: stop assumed hit first on simultaneous breach
                hit_s_step = step
                break
            elif t_hit:
                hit_t_step = step
                break
            elif s_hit:
                hit_s_step = step
                break

        if hit_t_step != -1:
            hits_target += 1
        elif hit_s_step != -1:
            hits_stop += 1
        else:
            still_open += 1

        total_windows += 1

    if total_windows == 0:
        return {
            "historical_hit_target_pct": 0.0,
            "historical_hit_stop_pct": 0.0,
            "historical_still_open_pct": 100.0,
            "total_windows_tested": 0,
        }

    return {
        "historical_hit_target_pct": round((hits_target / total_windows) * 100.0, 2),
        "historical_hit_stop_pct": round((hits_stop / total_windows) * 100.0, 2),
        "historical_still_open_pct": round((still_open / total_windows) * 100.0, 2),
        "total_windows_tested": total_windows,
    }


def bootstrap_monte_carlo(
    daily_returns: list[float] | np.ndarray,
    entry: float,
    stop: float,
    target: float,
    paths: int = 10000,
    sessions: int = 60,
    charges_pct: float = 0.15,
    seed: int | None = None,
) -> dict:
    """Part B: 10,000-path vectorized NumPy bootstrap Monte Carlo.

    Args:
        daily_returns: Array or list of historical daily returns.
        entry: Entry price.
        stop: Stop-loss price.
        target: Target price.
        paths: Number of Monte Carlo bootstrap paths (default 10000).
        sessions: Forward window length in sessions (default 60).
        charges_pct: Round-trip statutory charges percentage (default ~0.15%).
        seed: Optional RNG seed for deterministic reproducibility.

    Returns:
        Dict with p_hit_target_first, p_hit_stop_first, p_still_open_60d, net_ev_r, verdict.
    """
    if seed is not None:
        np.random.seed(seed)

    returns_arr = np.asarray(daily_returns, dtype=np.float64)
    # Filter out NaNs and infinities
    returns_arr = returns_arr[np.isfinite(returns_arr)]

    if len(returns_arr) < 2:
        # Fallback to zero-drift 1.2% daily vol if insufficient returns provided
        returns_arr = np.random.normal(0.0005, 0.012, size=60)

    is_long = target > entry
    r_unit = abs(entry - stop)
    if r_unit == 0:
        raise ValueError("Stop loss cannot equal entry price")

    target_r = abs(target - entry) / r_unit

    # Bootstrap sample: shape (paths, sessions)
    sampled_indices = np.random.randint(0, len(returns_arr), size=(paths, sessions))
    sampled_returns = returns_arr[sampled_indices]

    # Compute price paths: shape (paths, sessions + 1)
    cum_factors = np.cumprod(1.0 + sampled_returns, axis=1)
    full_paths = np.empty((paths, sessions + 1), dtype=np.float64)
    full_paths[:, 0] = entry
    full_paths[:, 1:] = entry * cum_factors

    if is_long:
        target_breaches = full_paths >= target
        stop_breaches = full_paths <= stop
    else:
        target_breaches = full_paths <= target
        stop_breaches = full_paths >= stop

    # Find first hitting index for each path (0 if never, but check any())
    has_target = np.any(target_breaches, axis=1)
    has_stop = np.any(stop_breaches, axis=1)

    # argmax returns the first index of True
    first_target_step = np.where(has_target, np.argmax(target_breaches, axis=1), 999999)
    first_stop_step = np.where(has_stop, np.argmax(stop_breaches, axis=1), 999999)

    # Classify each path:
    # Target first: target hit strictly earlier than stop
    target_first = (first_target_step < first_stop_step) & has_target
    # Stop first: stop hit strictly earlier, OR simultaneous breach where stop conservative precedence applies
    stop_first = (first_stop_step <= first_target_step) & has_stop
    # Still open: neither breached
    still_open = (~has_target) & (~has_stop)

    p_hit_target = float(np.mean(target_first))
    p_hit_stop = float(np.mean(stop_first))
    p_still_open = float(np.mean(still_open))

    # Payoff in R
    # Target hits give +target_r
    # Stop hits give -1.0 R
    # Still open gives terminal R payoff: (end_price - entry) / r_unit for long, (entry - end_price) / r_unit for short
    terminal_prices = full_paths[:, -1]
    if is_long:
        terminal_r = (terminal_prices - entry) / r_unit
    else:
        terminal_r = (entry - terminal_prices) / r_unit

    open_r_contrib = float(np.sum(terminal_r[still_open]) / paths) if np.any(still_open) else 0.0

    gross_ev_r = (p_hit_target * target_r) + (p_hit_stop * (-1.0)) + open_r_contrib

    # Round-trip Indian charges in R: charges_pct of entry / r_unit
    charge_drag_r = (entry * (charges_pct / 100.0)) / r_unit
    net_ev_r = gross_ev_r - charge_drag_r

    # MAE (Maximum Adverse Excursion), MFE (Maximum Favorable Excursion) in R, and Max Drawdown %
    if is_long:
        path_r = (full_paths - entry) / r_unit
    else:
        path_r = (entry - full_paths) / r_unit
    mae_r = float(np.mean(np.min(path_r, axis=1)))
    mfe_r = float(np.mean(np.max(path_r, axis=1)))

    running_max = np.maximum.accumulate(full_paths, axis=1)
    drawdowns = (full_paths - running_max) / running_max * 100.0
    max_drawdown_pct = float(np.mean(np.min(drawdowns, axis=1)))

    # Verdict classification:
    # HIGH-EDGE: net_ev_r >= 0.50
    # COIN FLIP: -0.20 < net_ev_r < 0.50
    # NEGATIVE EV: net_ev_r <= -0.20
    if net_ev_r >= 0.50:
        verdict = "HIGH-EDGE"
    elif net_ev_r <= -0.20:
        verdict = "NEGATIVE EV"
    else:
        verdict = "COIN FLIP"

    return {
        "p_hit_target_first": round(p_hit_target, 4),
        "p_hit_stop_first": round(p_hit_stop, 4),
        "p_still_open_60d": round(p_still_open, 4),
        "net_ev_r": round(float(net_ev_r), 4),
        "gross_ev_r": round(float(gross_ev_r), 4),
        "charge_drag_r": round(float(charge_drag_r), 4),
        "target_r": round(float(target_r), 2),
        "mae_r": round(mae_r, 4),
        "mfe_r": round(mfe_r, 4),
        "max_drawdown_pct": round(max_drawdown_pct, 4),
        "verdict": verdict,
    }
