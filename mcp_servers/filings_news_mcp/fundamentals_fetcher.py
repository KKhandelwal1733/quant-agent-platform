"""Quarterly financials fetcher using yfinance — stateless, deterministic."""
from __future__ import annotations

import hashlib
import json
from datetime import date, timezone
from typing import Any

import yfinance as yf


def _sha256(obj: Any) -> str:
    """Deterministic SHA-256 of a JSON-serialisable object."""
    raw = json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def _safe_float(val: Any) -> float | None:
    """Convert a value to float, returning None on failure."""
    if val is None:
        return None
    try:
        f = float(val)
        # nan / inf → None
        if f != f or f == float("inf") or f == float("-inf"):
            return None
        return f
    except (TypeError, ValueError):
        return None


def _qoq_growth(current: float | None, previous: float | None) -> float | None:
    """Quarter-over-quarter growth rate in %. Deterministic."""
    if current is None or previous is None or previous == 0.0:
        return None
    return round((current - previous) / abs(previous) * 100.0, 4)


def _get_ticker(ticker: str) -> Any:
    print(f"DEBUG: calling REAL _get_ticker for {ticker}", flush=True)
    return yf.Ticker(ticker)


async def fetch_quarterly_financials(ticker: str) -> dict[str, Any]:
    print("DEBUG: entering fetch_quarterly_financials", flush=True)
    tk = _get_ticker(ticker)
    print(f"DEBUG: tk is {type(tk)}", flush=True)

    # ---- pull raw quarterly frames ------------------------------------------
    inc = tk.quarterly_income_stmt  # columns = quarter-end dates, newest first
    print("DEBUG: got inc", flush=True)
    bs = tk.quarterly_balance_sheet
    print("DEBUG: got bs", flush=True)

    if inc is None or inc.empty:
        return {
            "ticker": ticker,
            "quarters": [],
            "source_url": f"https://finance.yahoo.com/quote/{ticker}/financials",
            "published_at": date.today().isoformat(),
            "content_sha256": _sha256({"ticker": ticker, "quarters": []}),
        }

    # Normalise column order: oldest → newest
    quarter_dates = sorted(inc.columns)[-4:]  # last 4 quarters available

    quarters: list[dict[str, Any]] = []
    prev_revenue: float | None = None
    prev_ebitda: float | None = None
    prev_pat: float | None = None

    for qd in quarter_dates:
        revenue = _safe_float(inc.at["Total Revenue", qd]) if "Total Revenue" in inc.index else None
        ebitda = _safe_float(inc.at["EBITDA", qd]) if "EBITDA" in inc.index else None
        pat = _safe_float(inc.at["Net Income", qd]) if "Net Income" in inc.index else None
        op_income = _safe_float(inc.at["Operating Income", qd]) if "Operating Income" in inc.index else None

        operating_margin: float | None = None
        if op_income is not None and revenue is not None and revenue != 0.0:
            operating_margin = round(op_income / revenue * 100.0, 4)

        eps_diluted = _safe_float(inc.at["Diluted EPS", qd]) if "Diluted EPS" in inc.index else None

        # Balance-sheet ratios (best-effort)
        total_equity = None
        total_debt = None
        total_assets = None
        if bs is not None and not bs.empty and qd in bs.columns:
            total_equity = _safe_float(bs.at["Stockholders Equity", qd]) if "Stockholders Equity" in bs.index else None
            total_debt = _safe_float(bs.at["Total Debt", qd]) if "Total Debt" in bs.index else None
            total_assets = _safe_float(bs.at["Total Assets", qd]) if "Total Assets" in bs.index else None

        roe: float | None = None
        if pat is not None and total_equity is not None and total_equity != 0.0:
            roe = round(pat / total_equity * 100.0, 4)

        roce: float | None = None
        if op_income is not None and total_assets is not None and total_assets != 0.0:
            roce = round(op_income / total_assets * 100.0, 4)

        de_ratio: float | None = None
        if total_debt is not None and total_equity is not None and total_equity != 0.0:
            de_ratio = round(total_debt / total_equity, 4)

        q_record: dict[str, Any] = {
            "quarter_end": qd.date().isoformat() if hasattr(qd, "date") else str(qd),
            "revenue": revenue,
            "ebitda": ebitda,
            "net_income": pat,
            "operating_margin": operating_margin,
            "eps_diluted": eps_diluted,
            "roe": roe,
            "roce": roce,
            "debt_to_equity": de_ratio,
            "revenue_qoq_growth": _qoq_growth(revenue, prev_revenue),
            "ebitda_qoq_growth": _qoq_growth(ebitda, prev_ebitda),
            "pat_qoq_growth": _qoq_growth(pat, prev_pat),
        }

        prev_revenue = revenue
        prev_ebitda = ebitda
        prev_pat = pat

        quarters.append(q_record)

    source_url = f"https://finance.yahoo.com/quote/{ticker}/financials"
    published_at = quarters[-1]["quarter_end"] if quarters else date.today().isoformat()
    content_sha256 = _sha256({"ticker": ticker, "quarters": quarters})

    return {
        "ticker": ticker,
        "quarters": quarters,
        "source_url": source_url,
        "published_at": published_at,
        "content_sha256": content_sha256,
    }
