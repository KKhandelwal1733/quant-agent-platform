"""FastMCP server — filings_news_mcp.

Three tools: get_quarterly_fundamentals, fetch_corporate_actions, screen_fundamentals.
Stateless — ZERO database imports.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any

try:
    from fastmcp import FastMCP
except ImportError:
    class FastMCP:  # type: ignore[no-redef]
        """Lightweight FastMCP fallback when fastmcp package is not installed."""
        def __init__(self, name: str = "filings_news_mcp", **kwargs: Any) -> None:
            self.name = name
            self._tools: dict[str, Any] = {}

        def tool(self, name: str | None = None, description: str | None = None):
            def decorator(fn: Any) -> Any:
                t_name = name or fn.__name__
                self._tools[t_name] = fn
                return fn
            return decorator

        def run(self, *args: Any, **kwargs: Any) -> None:
            pass

from filings_news_mcp.corporate_actions import (
    fetch_corporate_actions as _fetch_ca,
)
from filings_news_mcp.fundamentals_fetcher import fetch_quarterly_financials
from filings_news_mcp.governance import fetch_governance_flags
from filings_news_mcp.indian_equity_fetcher import fetch_promoter_shareholding
from filings_news_mcp.screener import screen_tickers

mcp = FastMCP("filings_news_mcp")


def _is_indian(ticker: str) -> bool:
    return ticker.upper().endswith(".NS") or ticker.upper().endswith(".BO")


def _sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(raw).hexdigest()


# ---- Tool 1 ---------------------------------------------------------------

@mcp.tool()
async def get_quarterly_fundamentals(ticker: str) -> dict[str, Any]:
    """Fetch last-4-quarter financials for *ticker*.

    For Indian equities (.NS/.BO), also returns promoter holding & pledge %,
    corporate action adjustments, and ASM/GSM governance flags.
    Every record carries ``source_url``, ``published_at``, ``content_sha256``.
    """
    result = await fetch_quarterly_financials(ticker)

    if _is_indian(ticker):
        promo = await fetch_promoter_shareholding(ticker)
        result["promoter_shareholding"] = promo

    gov = await fetch_governance_flags(ticker)
    result["governance_flags"] = gov
    if "source_url" not in result:
        result["source_url"] = gov["source_url"]
    if "content_sha256" not in result:
        result["content_sha256"] = _sha256(result)

    return result


@mcp.tool()
async def get_governance_and_surveillance(
    ticker: str, days: int = 90
) -> dict[str, Any]:
    """Fetch corporate action adjustments (split/bonus/rights/merger/demerger),
    ASM/GSM surveillance status, governance red flags, and promoter holding/pledge %.
    Every record carries ``source_url`` and ``content_sha256``.
    """
    gov = await fetch_governance_flags(ticker)
    actions = await _fetch_ca(ticker, days=days)
    promo = await fetch_promoter_shareholding(ticker) if _is_indian(ticker) else None
    payload: dict[str, Any] = {
        "ticker": ticker.upper(),
        "governance_flags": gov,
        "corporate_actions": actions,
        "promoter_shareholding": promo,
        "source_url": gov["source_url"],
    }
    payload["content_sha256"] = _sha256(payload)
    return payload


# ---- Tool 2 ---------------------------------------------------------------

@mcp.tool()
async def fetch_corporate_actions(ticker: str, days: int = 30) -> list[dict[str, Any]]:
    """Fetch recent corporate actions (dividends, splits, bonuses, buybacks, rights).

    For NSE tickers uses the NSE API; for US tickers uses yfinance.
    Every record carries ``source_url``, ``published_at``, ``content_sha256``.
    """
    return await _fetch_ca(ticker, days)


# ---- Tool 3 ---------------------------------------------------------------

@mcp.tool()
async def screen_fundamentals(
    tickers: list[str], rules: dict[str, Any]
) -> list[dict[str, Any]]:
    """Screen tickers against fundamental rules.

    Accepts rules like ``{"min_roe": 15, "max_de": 1.0, ...}``.
    Returns ``[{ticker, passed, scores, violations, source_url, content_sha256}]``.
    All computation is deterministic.
    """
    all_fund: list[dict[str, Any]] = []
    for t in tickers:
        fund = await fetch_quarterly_financials(t)
        if _is_indian(t):
            promo = await fetch_promoter_shareholding(t)
            fund["promoter_shareholding"] = promo
        all_fund.append(fund)

    return screen_tickers(all_fund, rules)


# ---- Entrypoint ------------------------------------------------------------

def main() -> None:  # pragma: no cover
    mcp.run()


if __name__ == "__main__":
    main()
