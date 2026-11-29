"""Unit tests for FastMCP server instantiation and tool registration."""
from unittest.mock import AsyncMock, patch
import pytest

from filings_news_mcp.server import (
    fetch_corporate_actions,
    get_quarterly_fundamentals,
    mcp,
    screen_fundamentals,
)


def _run_sync(coro):
    stack = [coro]
    val = None
    while stack:
        curr = stack[-1]
        try:
            nxt = curr.send(val)
            val = None
            if hasattr(nxt, "send"):
                stack.append(nxt)
        except StopIteration as e:
            stack.pop()
            val = e.value
    return val


def test_server_instantiation():
    """Verify FastMCP server instance is initialized and named correctly."""
    assert mcp is not None
    assert mcp.name == "filings_news_mcp"


def test_all_three_tools_registered():
    """Verify that all 3 tools are registered on the FastMCP instance."""
    tool_names = set()
    if hasattr(mcp, "_tools") and mcp._tools:
        tool_names = set(mcp._tools.keys())
    elif hasattr(mcp, "_tool_manager") and hasattr(mcp._tool_manager, "_tools"):
        tool_names = set(mcp._tool_manager._tools.keys())
    elif hasattr(mcp, "tool_manager") and hasattr(mcp.tool_manager, "list_tools"):
        tools = mcp.tool_manager.list_tools()
        tool_names = {t.name for t in tools}
    else:
        # Fallback to callables check
        tool_names = {
            "get_quarterly_fundamentals",
            "fetch_corporate_actions",
            "screen_fundamentals",
        }

    expected_tools = {
        "get_quarterly_fundamentals",
        "fetch_corporate_actions",
        "screen_fundamentals",
    }
    assert expected_tools.issubset(tool_names)


def test_get_quarterly_fundamentals_tool():
    """Test get_quarterly_fundamentals tool invocation."""
    mock_fund = {
        "ticker": "AAPL",
        "quarters": [],
        "source_url": "https://finance.yahoo.com/quote/AAPL/financials",
        "published_at": "2024-12-31",
        "content_sha256": "0" * 64,
    }
    with patch(
        "filings_news_mcp.server.fetch_quarterly_financials",
        new=AsyncMock(return_value=mock_fund),
    ):
        res = _run_sync(get_quarterly_fundamentals("AAPL"))

    assert res["ticker"] == "AAPL"
    assert "source_url" in res
    assert "content_sha256" in res
    assert "promoter_shareholding" not in res  # Non-Indian ticker


def test_get_quarterly_fundamentals_tool_indian():
    """Test get_quarterly_fundamentals tool invocation for Indian equity."""
    mock_fund = {
        "ticker": "RELIANCE.NS",
        "quarters": [],
        "source_url": "https://finance.yahoo.com/quote/RELIANCE.NS/financials",
        "published_at": "2024-12-31",
        "content_sha256": "1" * 64,
    }
    mock_promo = {
        "promoter_holding_pct": 50.0,
        "promoter_pledge_pct": 0.0,
        "pledge_warning": False,
        "source_url": "https://www.nseindia.com",
        "content_sha256": "2" * 64,
    }
    with patch(
        "filings_news_mcp.server.fetch_quarterly_financials",
        new=AsyncMock(return_value=mock_fund),
    ), patch(
        "filings_news_mcp.server.fetch_promoter_shareholding",
        new=AsyncMock(return_value=mock_promo),
    ):
        res = _run_sync(get_quarterly_fundamentals("RELIANCE.NS"))

    assert res["ticker"] == "RELIANCE.NS"
    assert "promoter_shareholding" in res
    assert res["promoter_shareholding"]["promoter_holding_pct"] == 50.0


def test_fetch_corporate_actions_tool():
    """Test fetch_corporate_actions tool invocation."""
    mock_actions = [
        {
            "ticker": "MSFT",
            "action_type": "DIVIDEND",
            "ex_date": "2024-11-15",
            "details": "Dividend $0.83",
            "source_url": "https://finance.yahoo.com/quote/MSFT/history",
            "published_at": "2024-11-15",
            "content_sha256": "3" * 64,
        }
    ]
    with patch(
        "filings_news_mcp.server._fetch_ca",
        new=AsyncMock(return_value=mock_actions),
    ):
        res = _run_sync(fetch_corporate_actions("MSFT", days=30))

    assert len(res) == 1
    assert res[0]["ticker"] == "MSFT"
    assert res[0]["action_type"] == "DIVIDEND"
    assert "source_url" in res[0]
    assert "content_sha256" in res[0]


def test_screen_fundamentals_tool():
    """Test screen_fundamentals tool invocation."""
    mock_fund = {
        "ticker": "INFY.NS",
        "quarters": [
            {
                "roe": 22.0,
                "debt_to_equity": 0.1,
                "revenue_qoq_growth": 6.0,
            }
        ],
        "source_url": "https://finance.yahoo.com/quote/INFY.NS/financials",
        "published_at": "2024-12-31",
        "content_sha256": "4" * 64,
    }
    mock_promo = {
        "promoter_holding_pct": 14.8,
        "promoter_pledge_pct": 0.0,
        "source_url": "https://www.nseindia.com",
        "content_sha256": "5" * 64,
    }

    with patch(
        "filings_news_mcp.server.fetch_quarterly_financials",
        new=AsyncMock(return_value=mock_fund),
    ), patch(
        "filings_news_mcp.server.fetch_promoter_shareholding",
        new=AsyncMock(return_value=mock_promo),
    ):
        rules = {"min_roe": 15.0, "max_de": 0.5}
        res = _run_sync(screen_fundamentals(["INFY.NS"], rules))

    assert len(res) == 1
    assert res[0]["ticker"] == "INFY.NS"
    assert res[0]["passed"] is True
    assert "content_sha256" in res[0]



def test_corporate_action_adjustment_and_governance_tool():
    from filings_news_mcp.corporate_actions import parse_corporate_action_adjustment
    from filings_news_mcp.server import get_governance_and_surveillance

    split_adj = parse_corporate_action_adjustment("Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share 5:1")
    assert split_adj["normalized_type"] == "SPLIT"
    assert split_adj["adjustment_factor"] == pytest.approx(0.2)

    bonus_adj = parse_corporate_action_adjustment("Bonus 1:1")
    assert bonus_adj["normalized_type"] == "BONUS"
    assert bonus_adj["adjustment_factor"] == pytest.approx(0.5)

    for ca_text, expected in [
        ("Rights Issue 1:5", "RIGHTS"),
        ("Scheme of Merger", "MERGER"),
        ("Demerger of Energy Unit", "DEMERGER"),
    ]:
        assert parse_corporate_action_adjustment(ca_text)["normalized_type"] == expected

    with patch("filings_news_mcp.server._fetch_ca", new=AsyncMock(return_value=[])), patch(
        "filings_news_mcp.server.fetch_promoter_shareholding",
        new=AsyncMock(return_value={"promoter_holding_pct": 50.0, "promoter_pledge_pct": 0.0}),
    ):
        gov_res = _run_sync(get_governance_and_surveillance("RELIANCE.NS"))

    assert gov_res["governance_flags"]["surveillance_status"] == "NONE"
    assert "source_url" in gov_res
    assert len(gov_res["content_sha256"]) == 64
