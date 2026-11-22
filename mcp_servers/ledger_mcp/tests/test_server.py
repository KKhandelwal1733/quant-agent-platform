"""
Unit tests for FastMCP server instantiation and tool registration in ledger_mcp.
"""

from ledger_mcp.server import mcp

MANDATED_TOOLS = {
    "get_portfolio_snapshot",
    "get_active_gtts",
    "get_recent_trades",
    "get_cash_and_tax_state",
    "get_strategy_rules",
    "get_watchlist",
    "preview_execution_batch",
    "execute_paper_order",
    "settle_queued_paper_orders",
    "commit_execution_batch",
    "record_daily_run_artifacts",
    "upsert_exchange_holidays",
    "get_exchange_holidays",
    "sync_exchange_holidays",
}


def test_fastmcp_instantiation():
    """Verify FastMCP server instance is initialized and named correctly."""
    assert mcp is not None
    assert mcp.name in ("ledger_mcp", "ledger-mcp")


def test_all_eleven_tools_registered():
    """Ensure all mandated domain tools are registered on FastMCP server."""
    tool_names = set()

    if hasattr(mcp, "list_tools") and callable(mcp.list_tools):
        tools = mcp.list_tools()
        tool_names = {t.name for t in tools}
    elif hasattr(mcp, "_tools"):
        tool_names = set(mcp._tools.keys())
    elif hasattr(mcp, "tool_manager") and hasattr(mcp.tool_manager, "list_tools"):
        tools = mcp.tool_manager.list_tools()
        tool_names = {t.name for t in tools}
    elif hasattr(mcp, "_tool_manager") and hasattr(mcp._tool_manager, "_tools"):
        tool_names = set(mcp._tool_manager._tools.keys())

    assert len(tool_names) == 14, f"Expected 14 registered tools, got {len(tool_names)}: {tool_names}"
    assert MANDATED_TOOLS == tool_names
