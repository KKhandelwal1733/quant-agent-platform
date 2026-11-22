"""60-day pairwise correlation calculator using NumPy.

Computes pairwise Pearson correlation matrices and detects pairs exceeding threshold (default 0.70).
"""

from __future__ import annotations

import numpy as np


def extract_price_series(
    price_history: dict[str, list[float]] | list[dict],
    window: int = 60,
) -> dict[str, np.ndarray]:
    """Normalize various price_history formats into {ticker: np.ndarray of closes}."""
    series: dict[str, list[float]] = {}

    if isinstance(price_history, dict):
        for ticker, vals in price_history.items():
            if isinstance(vals, list):
                if vals and isinstance(vals[0], dict):
                    # List of dicts like [{"close": 100}, ...]
                    series[ticker.upper()] = [
                        float(v.get("close", v.get("close_price", v.get("price", 0.0))))
                        for v in vals
                    ]
                else:
                    series[ticker.upper()] = [float(v) for v in vals]
    elif isinstance(price_history, list):
        if not price_history:
            return {}
        first = price_history[0]
        if isinstance(first, dict):
            # Could be wide format: [{"date": ..., "TICKER1": 100, "TICKER2": 200}, ...]
            # Or long format: [{"ticker": "TICKER1", "close": 100}, ...]
            if "ticker" in first or "symbol" in first:
                for row in price_history:
                    t = str(row.get("ticker", row.get("symbol"))).upper()
                    c = float(row.get("close", row.get("close_price", row.get("price", 0.0))))
                    series.setdefault(t, []).append(c)
            else:
                # Wide format: keys other than date/time/timestamp are tickers
                for row in price_history:
                    for k, v in row.items():
                        if k.lower() not in ("date", "time", "timestamp", "datetime") and isinstance(
                            v, (int, float)
                        ):
                            series.setdefault(k.upper(), []).append(float(v))

    result: dict[str, np.ndarray] = {}
    for ticker, vals in series.items():
        arr = np.array(vals, dtype=np.float64)
        if len(arr) > window:
            arr = arr[-window:]
        result[ticker] = arr
    return result


def compute_pairwise_correlations(
    price_history: dict[str, list[float]] | list[dict],
    window: int = 60,
) -> dict[str, dict[str, float]]:
    """Compute pairwise Pearson correlation matrix from price history.

    Args:
        price_history: Dict or list representing closing price series per ticker.
        window: Trailing window size in trading sessions (default 60).

    Returns:
        Nested dict: corr_matrix[ticker1][ticker2] = correlation_float.
    """
    series_map = extract_price_series(price_history, window=window)
    tickers = sorted(series_map.keys())
    matrix: dict[str, dict[str, float]] = {t1: {} for t1 in tickers}

    for i, t1 in enumerate(tickers):
        s1 = series_map[t1]
        for j, t2 in enumerate(tickers):
            if i == j:
                matrix[t1][t2] = 1.0
                continue
            if j < i:
                # Symmetric
                matrix[t1][t2] = matrix[t2][t1]
                continue

            s2 = series_map[t2]
            min_len = min(len(s1), len(s2))
            if min_len < 2:
                # Cannot compute correlation with fewer than 2 points
                matrix[t1][t2] = 0.0
                continue

            v1 = s1[-min_len:]
            v2 = s2[-min_len:]

            # Daily returns or price correlation?
            # Standard financial correlation is computed on daily returns, but works on prices as well.
            # If returns can be computed (min_len >= 3):
            if min_len >= 3 and not (np.all(v1 == v1[0]) or np.all(v2 == v2[0])):
                # Compute returns
                r1 = np.diff(v1) / v1[:-1]
                r2 = np.diff(v2) / v2[:-1]
                std1 = np.std(r1)
                std2 = np.std(r2)
                if std1 > 1e-12 and std2 > 1e-12:
                    corr = float(np.corrcoef(r1, r2)[0, 1])
                else:
                    corr = 0.0
            else:
                std1 = np.std(v1)
                std2 = np.std(v2)
                if std1 > 1e-12 and std2 > 1e-12:
                    corr = float(np.corrcoef(v1, v2)[0, 1])
                else:
                    corr = 0.0

            if np.isnan(corr):
                corr = 0.0
            matrix[t1][t2] = round(corr, 4)

    return matrix


def check_high_correlations(
    corr_matrix: dict[str, dict[str, float]],
    threshold: float = 0.70,
) -> list[dict]:
    """Scan correlation matrix for pairs exceeding threshold.

    Args:
        corr_matrix: Nested dict of pairwise correlations.
        threshold: Max correlation before flagging (default 0.70).

    Returns:
        List of alert dicts for each flagged pair.
    """
    alerts = []
    seen = set()
    tickers = sorted(corr_matrix.keys())

    for t1 in tickers:
        for t2 in tickers:
            if t1 >= t2:
                continue
            pair_key = (t1, t2)
            if pair_key in seen:
                continue
            seen.add(pair_key)

            corr = corr_matrix.get(t1, {}).get(t2, 0.0)
            if corr > threshold:
                alerts.append({
                    "ticker_a": t1,
                    "ticker_b": t2,
                    "correlation": corr,
                    "threshold": threshold,
                    "alert": f"High correlation ({corr:.2f} > {threshold:.2f}) between {t1} and {t2}",
                })

    return alerts
