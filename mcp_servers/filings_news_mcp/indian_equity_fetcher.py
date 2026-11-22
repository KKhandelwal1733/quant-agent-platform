"""Indian-equity shareholding fetcher — promoter holding & pledge % from NSE/BSE.

Stateless, no DB imports.  Primary: NSE API.  Fallback: Screener.in scraping.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from typing import Any

import httpx

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_NSE_BASE = "https://www.nseindia.com"
_NSE_SHP_URL = _NSE_BASE + "/api/corporate-shareholding?symbol={symbol}&section=promoter"
_SCREENER_URL = "https://www.screener.in/company/{symbol}/consolidated/"

_HEADERS_NSE = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9",
}

_MAX_RETRIES = 3
_BACKOFF_BASE = 1.0  # seconds


def _sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        if f != f:
            return None
        return f
    except (TypeError, ValueError):
        return None


def _strip_nse_symbol(ticker: str) -> str:
    """'RELIANCE.NS' → 'RELIANCE'."""
    return ticker.replace(".NS", "").replace(".BO", "").upper()


# ---------------------------------------------------------------------------
# Primary: NSE shareholding API
# ---------------------------------------------------------------------------

async def _fetch_from_nse(symbol: str) -> dict[str, Any] | None:
    """Try the NSE corporate-shareholding API with retry + exponential backoff."""
    import asyncio

    clean = _strip_nse_symbol(symbol)
    url = _NSE_SHP_URL.format(symbol=clean)
    source_url = f"https://www.nseindia.com/companies-listing/corporate-filings-shareholding-pattern?symbol={clean}"

    for attempt in range(_MAX_RETRIES):
        try:
            async with httpx.AsyncClient(
                follow_redirects=True, timeout=15.0
            ) as client:
                # NSE requires a cookie from the homepage first
                await client.get(_NSE_BASE, headers=_HEADERS_NSE)
                resp = await client.get(url, headers=_HEADERS_NSE)
                if resp.status_code != 200:
                    raise httpx.HTTPStatusError(
                        f"NSE returned {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                data = resp.json()

            # Parse promoter block
            promoter_pct = _safe_float(data.get("promoterHolding"))
            pledge_pct = _safe_float(data.get("promoterPledge", 0.0))
            institutional_pct = _safe_float(data.get("institutionalHolding"))
            retail_pct = _safe_float(data.get("retailHolding"))

            if promoter_pct is None:
                return None

            result: dict[str, Any] = {
                "promoter_holding_pct": promoter_pct,
                "promoter_pledge_pct": pledge_pct if pledge_pct is not None else 0.0,
                "institutional_holding_pct": institutional_pct,
                "retail_holding_pct": retail_pct,
                "source_url": source_url,
            }
            if result["promoter_pledge_pct"] > 0.0:
                result["pledge_warning"] = True
            else:
                result["pledge_warning"] = False
            result["content_sha256"] = _sha256(result)
            return result

        except (httpx.HTTPError, httpx.HTTPStatusError, KeyError, json.JSONDecodeError):
            if attempt < _MAX_RETRIES - 1:
                await asyncio.sleep(_BACKOFF_BASE * (2 ** attempt))
            continue

    return None


# ---------------------------------------------------------------------------
# Fallback: Screener.in scraping
# ---------------------------------------------------------------------------

async def _fetch_from_screener(symbol: str) -> dict[str, Any] | None:
    """Scrape Screener.in for promoter holding as fallback."""
    import asyncio

    clean = _strip_nse_symbol(symbol)
    url = _SCREENER_URL.format(symbol=clean)

    for attempt in range(_MAX_RETRIES):
        try:
            async with httpx.AsyncClient(
                follow_redirects=True, timeout=15.0
            ) as client:
                resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
                if resp.status_code != 200:
                    raise httpx.HTTPStatusError(
                        f"Screener returned {resp.status_code}",
                        request=resp.request,
                        response=resp,
                    )
                html = resp.text

            # Crude regex extraction — Screener shows "Promoter XX.XX%"
            m_promoter = re.search(r"Promoters?\s*[\s:]+\s*([\d.]+)\s*%", html, re.IGNORECASE)
            m_pledge = re.search(r"Pledge[d]?\s*[\s:]+\s*([\d.]+)\s*%", html, re.IGNORECASE)
            m_inst = re.search(r"(?:FII|DII|Institutional)\s*[\s:]+\s*([\d.]+)\s*%", html, re.IGNORECASE)
            m_retail = re.search(r"(?:Public|Retail)\s*[\s:]+\s*([\d.]+)\s*%", html, re.IGNORECASE)

            promoter_pct = float(m_promoter.group(1)) if m_promoter else None
            if promoter_pct is None:
                return None

            pledge_pct = float(m_pledge.group(1)) if m_pledge else 0.0

            result: dict[str, Any] = {
                "promoter_holding_pct": promoter_pct,
                "promoter_pledge_pct": pledge_pct,
                "institutional_holding_pct": float(m_inst.group(1)) if m_inst else None,
                "retail_holding_pct": float(m_retail.group(1)) if m_retail else None,
                "source_url": url,
            }
            if pledge_pct > 0.0:
                result["pledge_warning"] = True
            else:
                result["pledge_warning"] = False
            result["content_sha256"] = _sha256(result)
            return result

        except (httpx.HTTPError, httpx.HTTPStatusError, Exception):
            if attempt < _MAX_RETRIES - 1:
                await asyncio.sleep(_BACKOFF_BASE * (2 ** attempt))
            continue

    return None


# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------

async def fetch_promoter_shareholding(ticker: str) -> dict[str, Any]:
    """Return promoter-holding snapshot for an Indian equity ticker.

    Tries NSE API first, falls back to Screener.in.
    Returns a dict compatible with ``PromoterHoldingSnapshot`` fields.
    """
    result = await _fetch_from_nse(ticker)
    if result is None:
        result = await _fetch_from_screener(ticker)
    if result is None:
        # Return empty-but-valid structure so callers stay type-safe
        result = {
            "promoter_holding_pct": None,
            "promoter_pledge_pct": None,
            "institutional_holding_pct": None,
            "retail_holding_pct": None,
            "pledge_warning": False,
            "source_url": None,
            "content_sha256": _sha256({"ticker": ticker, "empty": True}),
        }

    result.setdefault("snapshot_date", date.today().isoformat())
    result.setdefault("published_at", date.today().isoformat())
    return result
