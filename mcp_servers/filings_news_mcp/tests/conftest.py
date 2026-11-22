"""Pytest configuration and offline fixtures for filings_news_mcp tests."""
import sys
from pathlib import Path
import pandas as pd
import pytest

# Ensure mcp_servers is on sys.path
_PKG_ROOT = Path(__file__).resolve().parent.parent
_MCP_DIR = _PKG_ROOT.parent

if str(_MCP_DIR) not in sys.path:
    sys.path.insert(0, str(_MCP_DIR))
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))


@pytest.fixture(autouse=True)
def offline_mocks(monkeypatch):
    """Mock yfinance and HTTP calls so offline sandbox tests don't wait for DNS/network timeouts."""
    dates = [
        pd.Timestamp("2024-03-31"),
        pd.Timestamp("2024-06-30"),
        pd.Timestamp("2024-09-30"),
        pd.Timestamp("2024-12-31"),
    ]

    df_income = pd.DataFrame(
        {
            "Total Revenue": [1000.0, 1100.0, 1210.0, 1331.0],
            "EBITDA": [200.0, 220.0, 242.0, 266.2],
            "Net Income": [100.0, 110.0, 121.0, 133.1],
            "Operating Income": [150.0, 165.0, 181.5, 199.65],
            "Diluted EPS": [1.0, 1.1, 1.21, 1.33],
        },
        index=dates,
    ).T

    df_bs = pd.DataFrame(
        {
            "Stockholders Equity": [500.0, 550.0, 605.0, 665.5],
            "Total Debt": [250.0, 275.0, 302.5, 332.75],
            "Total Assets": [1000.0, 1100.0, 1210.0, 1331.0],
        },
        index=dates,
    ).T

    div_series = pd.Series(
        [0.5, 0.75],
        index=[
            pd.Timestamp.now() - pd.Timedelta(days=10),
            pd.Timestamp.now() - pd.Timedelta(days=5),
        ],
    )
    split_series = pd.Series([], dtype=float)

    class MockTicker:
        def __init__(self, ticker: str, *args, **kwargs):
            self.ticker = ticker
            self.quarterly_income_stmt = df_income
            self.quarterly_balance_sheet = df_bs
            self.dividends = div_series
            self.splits = split_series

    def mock_get_ticker(ticker: str):
        return MockTicker(ticker)

    monkeypatch.setattr("filings_news_mcp.fundamentals_fetcher._get_ticker", mock_get_ticker)
    monkeypatch.setattr("filings_news_mcp.corporate_actions._get_ticker", mock_get_ticker)

    # Fast offline mock for NSE and Screener HTTP requests in indian_equity_fetcher
    async def mock_fetch_nse(symbol: str):
        return {
            "promoter_holding_pct": 52.0,
            "promoter_pledge_pct": 0.0,
            "institutional_holding_pct": 28.0,
            "retail_holding_pct": 20.0,
            "pledge_warning": False,
            "source_url": f"https://www.nseindia.com/companies-listing/corporate-filings-shareholding-pattern?symbol={symbol}",
            "content_sha256": "f" * 64,
        }

    monkeypatch.setattr("filings_news_mcp.indian_equity_fetcher._fetch_from_nse", mock_fetch_nse)
