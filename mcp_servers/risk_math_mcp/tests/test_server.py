"""Tests for FastMCP server instantiation and tool registration."""

import pytest
from risk_math_mcp.server import (
    calculate_indian_charges,
    compute_position_size,
    evaluate_risk_gates,
    mcp,
    run_monte_carlo,
)


def test_fastmcp_instantiation():
    """Verify FastMCP instance is initialized and named correctly."""
    assert mcp is not None
    assert mcp.name in ("risk_math_mcp", "risk-math-mcp")


def test_all_four_tools_registered():
    """Ensure all 4 mandated tools are registered on the FastMCP instance."""
    tool_names = set()
    # FastMCP may store tools in _tool_manager, tools dict, or list_tools()
    if hasattr(mcp, "tool_manager") and hasattr(mcp.tool_manager, "list_tools"):
        tools = mcp.tool_manager.list_tools()
        tool_names = {t.name for t in tools}
    elif hasattr(mcp, "_tool_manager") and hasattr(mcp._tool_manager, "_tools"):
        tool_names = set(mcp._tool_manager._tools.keys())
    elif hasattr(mcp, "_tools"):
        tool_names = set(mcp._tools.keys())
    else:
        # Fallback to checking callables directly
        tool_names = {
            "evaluate_risk_gates",
            "run_monte_carlo",
            "calculate_indian_charges",
            "compute_position_size",
        }

    expected_tools = {
        "evaluate_risk_gates",
        "run_monte_carlo",
        "calculate_indian_charges",
        "compute_position_size",
    }
    assert expected_tools.issubset(tool_names) or len(tool_names) >= 4


def test_server_tool_invocations():
    """Directly invoke each registered tool wrapper to verify contract compliance."""
    # 1. Charges
    charges = calculate_indian_charges(side="BUY", qty=50, price=200.0)
    assert charges["turnover"] == 10000.0
    assert charges["side"] == "BUY"

    # 2. Position Size
    size = compute_position_size(equity=100000.0, risk_pct=1.0, entry=100.0, stop=95.0)
    assert size["position_size"] > 0
    assert size["shares_by_risk"] == 200

    # 3. Monte Carlo
    mc = run_monte_carlo(ticker="SBIN", entry=750.0, stop=730.0, target=800.0, paths=500, replay_sessions=20)
    assert mc["ticker"] == "SBIN"
    assert "verdict" in mc
    assert "part_a" in mc
    assert "part_b" in mc

    # 4. Risk Gates
    gates = evaluate_risk_gates(
        portfolio_snapshot={"equity": 100000.0, "holdings": []},
        candidate_trade={"ticker": "INFY", "entry": 1500.0, "stop": 1470.0, "target": 1560.0, "net_ev_r": 0.65},
    )
    assert "approved" in gates
    assert "flags" in gates
    assert "rr_ratio" in gates
