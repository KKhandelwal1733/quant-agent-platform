"""Corporate actions fetcher — dividends, splits, bonuses, buybacks, rights.

Stateless.  NSE path for .NS tickers, yfinance for US/global tickers.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from typing import Any

import httpx
import yfinance as yf

_NSE_BASE = "https://www.nseindia.com"
_NSE_CA_URL = _NSE_BASE + "/api/corporate-actions?index=equities&symbol={symbol}"
_HEADERS_NSE = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
}

_MAX_RETRIES = 3
_BACKOFF_BASE = 1.0


def _sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def _is_indian(ticker: str) -> bool:
    return ticker.upper().endswith(".NS") or ticker.upper().endswith(".BO")


def _strip_nse_symbol(ticker: str) -> str:
    return ticker.replace(".NS", "").replace(".BO", "").upper()


def parse_corporate_action_adjustment(subject: str) -> dict[str, Any]:
    """Classify corporate action (SPLIT, BONUS, RIGHTS, MERGER, DEMERGER, DIVIDEND, BUYBACK)
    and compute deterministic price/quantity adjustment factor.
    """
    text = (subject or "").upper()
    ratio_match = re.search(r"(\d+(?:\.\d+)?)\s*[:/]\s*(\d+(?:\.\d+)?)", text)
    ratio_str = f"{ratio_match.group(1)}:{ratio_match.group(2)}" if ratio_match else None

    if "DEMERGER" in text:
        return {"normalized_type": "DEMERGER", "ratio": ratio_str, "adjustment_factor": 1.0}
    if "MERGER" in text or "AMALGAMATION" in text:
        return {"normalized_type": "MERGER", "ratio": ratio_str, "adjustment_factor": 1.0}
    if "BONUS" in text:
        factor = 1.0
        if ratio_match:
            new_shares = float(ratio_match.group(1))
            held_shares = float(ratio_match.group(2))
            if held_shares > 0:
                factor = held_shares / (held_shares + new_shares)
        return {"normalized_type": "BONUS", "ratio": ratio_str, "adjustment_factor": round(factor, 6)}
    if "SPLIT" in text or "SUB-DIVISION" in text or "SUBDIVISION" in text:
        factor = 1.0
        if ratio_match:
            a = float(ratio_match.group(1))
            b = float(ratio_match.group(2))
            if a > 0 and b > 0:
                factor = min(a, b) / max(a, b)
        return {"normalized_type": "SPLIT", "ratio": ratio_str, "adjustment_factor": round(factor, 6)}
    if "RIGHTS" in text:
        return {"normalized_type": "RIGHTS", "ratio": ratio_str, "adjustment_factor": 1.0}
    if "BUYBACK" in text:
        return {"normalized_type": "BUYBACK", "ratio": ratio_str, "adjustment_factor": 1.0}
    if "DIVIDEND" in text:
        return {"normalized_type": "DIVIDEND", "ratio": ratio_str, "adjustment_factor": 1.0}
    return {"normalized_type": "OTHER", "ratio": ratio_str, "adjustment_factor": 1.0}


# ---------------------------------------------------------------------------
# NSE path
# ---------------------------------------------------------------------------

async def _fetch_nse_actions(ticker: str, days: int) -> list[dict[str, Any]]:
    """Fetch corporate actions from NSE India API."""
    import asyncio

    clean = _strip_nse_symbol(ticker)
    cutoff = date.today() - timedelta(days=days)
    url = _NSE_CA_URL.format(symbol=clean)
    source_url = f"https://www.nseindia.com/companies-listing/corporate-filings-actions?symbol={clean}"

    for attempt in range(_MAX_RETRIES):
        try:
            async with httpx.AsyncClient(
                follow_redirects=True, timeout=15.0
            ) as client:
                await client.get(_NSE_BASE, headers=_HEADERS_NSE)
                resp = await client.get(url, headers=_HEADERS_NSE)
                if resp.status_code != 200:
                    raise httpx.HTTPStatusError(
                        f"NSE returned {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                data = resp.json()

            actions: list[dict[str, Any]] = []
            for item in data if isinstance(data, list) else []:
                ex_date_str = item.get("exDate", "")
                try:
                    ex_date = date.fromisoformat(ex_date_str[:10])
                except (ValueError, TypeError):
                    ex_date = date.today()

                if ex_date < cutoff:
                    continue

                subject_text = item.get("subject", "UNKNOWN")
                adj = parse_corporate_action_adjustment(subject_text)
                record = {
                    "ticker": ticker,
                    "action_type": subject_text,
                    "normalized_type": adj["normalized_type"],
                    "ratio": adj["ratio"],
                    "adjustment_factor": adj["adjustment_factor"],
                    "ex_date": ex_date.isoformat(),
                    "details": subject_text,
                    "source_url": source_url,
                    "published_at": ex_date.isoformat(),
                }
                record["content_sha256"] = _sha256(record)
                actions.append(record)

            return actions

        except (httpx.HTTPError, httpx.HTTPStatusError, json.JSONDecodeError):
            if attempt < _MAX_RETRIES - 1:
                await asyncio.sleep(_BACKOFF_BASE * (2 ** attempt))
            continue

    return []


# ---------------------------------------------------------------------------
# yfinance path (US / global)
# ---------------------------------------------------------------------------

def _get_ticker(ticker: str) -> Any:
    return yf.Ticker(ticker)


async def _fetch_yf_actions(ticker: str, days: int) -> list[dict[str, Any]]:
    """Fetch dividends & splits from yfinance."""
    tk = _get_ticker(ticker)
    cutoff = date.today() - timedelta(days=days)
    source_url = f"https://finance.yahoo.com/quote/{ticker}/history"

    actions: list[dict[str, Any]] = []

    # Dividends
    divs = tk.dividends
    if divs is not None and not divs.empty:
        for dt_idx, val in divs.items():
            d = dt_idx.date() if hasattr(dt_idx, "date") else date.today()
            if d < cutoff:
                continue
            record = {
                "ticker": ticker,
                "action_type": "DIVIDEND",
                "normalized_type": "DIVIDEND",
                "ratio": None,
                "adjustment_factor": 1.0,
                "ex_date": d.isoformat(),
                "details": f"Dividend ${float(val):.4f}",
                "source_url": source_url,
                "published_at": d.isoformat(),
            }
            record["content_sha256"] = _sha256(record)
            actions.append(record)

    # Splits
    splits = tk.splits
    if splits is not None and not splits.empty:
        for dt_idx, val in splits.items():
            d = dt_idx.date() if hasattr(dt_idx, "date") else date.today()
            if d < cutoff:
                continue
            split_val = float(val)
            adj_factor = round(1.0 / split_val, 6) if split_val > 0 else 1.0
            record = {
                "ticker": ticker,
                "action_type": "STOCK_SPLIT",
                "normalized_type": "SPLIT",
                "ratio": f"{split_val:.2f}:1",
                "adjustment_factor": adj_factor,
                "ex_date": d.isoformat(),
                "details": f"Split {split_val:.2f}:1",
                "source_url": source_url,
                "published_at": d.isoformat(),
            }
            record["content_sha256"] = _sha256(record)
            actions.append(record)

    return actions


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def fetch_corporate_actions(
    ticker: str, days: int = 30
) -> list[dict[str, Any]]:
    """Return recent corporate actions for *ticker*.

    For NSE (.NS/.BO) tickers → NSE API; otherwise → yfinance.
    Every record has ``source_url``, ``published_at``, ``content_sha256``.
    """
    if _is_indian(ticker):
        return await _fetch_nse_actions(ticker, days)
    return await _fetch_yf_actions(ticker, days)
