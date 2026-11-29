"""
Daily Audit Orchestrator Graph for Quant Agent Platform (Milestone 3).

LangGraph StateGraph topology, compilation, and public facade delegating to
the modular `agents.daily_audit` package:
- `agents.daily_audit.state`: DailyAuditState & platform constants
- `agents.daily_audit.helpers`: calendar, valuation, 100-pt rubric, bracket tickets, citations
- `agents.daily_audit.nodes`: reconciler, scanner, risk_critic, paper_executor, live_ticket_agent
- `agents.daily_audit.reporting`: self_audit, Section H synthesis, report rendering & persistence
"""

from __future__ import annotations

from typing import Optional

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from agents.checkpointer import get_checkpointer, get_memory_checkpointer
from agents.daily_audit.helpers import (
    _extract_verified_citations,
    compute_holdings_valuation,
    evaluate_100pt_rubric,
    format_bracket_ticket,
    is_nse_market_holiday,
    is_nse_market_holiday_sync,
)
from agents.daily_audit.nodes import (
    live_ticket_agent_node,
    paper_executor_node,
    reconciler_node,
    risk_critic_node,
    scanner_node,
)
from agents.daily_audit.reporting import _synthesize_section_h_narrative, self_audit_node
from agents.daily_audit.state import (
    DEFAULT_RECURSION_LIMIT,
    DEFAULT_STRATEGY_RULES,
    MANDATORY_FOOTER,
    DailyAuditState,
)
from agents.llm_factory import invoke_audit_llm_with_fallback, invoke_web_search_llm
from mcp_servers.risk_math_mcp.monte_carlo import bootstrap_monte_carlo, replay_historical


def route_after_reconciler(state: DailyAuditState) -> str:
    """Route to self_audit if holiday, skipped, or awaiting onboarding; else scanner."""
    if state.get("session_status") in ("MARKET_CLOSED_SKIP", "AWAITING_USER_ONBOARDING") or state.get("is_market_holiday"):
        return "self_audit"
    return "scanner"


def build_daily_audit_graph() -> StateGraph:
    """Construct the uncompiled LangGraph StateGraph for the Daily Post-Close Audit."""
    workflow = StateGraph(DailyAuditState)

    workflow.add_node("reconciler", reconciler_node)
    workflow.add_node("scanner", scanner_node)
    workflow.add_node("risk_critic", risk_critic_node)
    workflow.add_node("paper_executor", paper_executor_node)
    workflow.add_node("live_ticket_agent", live_ticket_agent_node)
    workflow.add_node("self_audit", self_audit_node)

    workflow.add_edge(START, "reconciler")
    workflow.add_conditional_edges(
        "reconciler",
        route_after_reconciler,
        {
            "self_audit": "self_audit",
            "scanner": "scanner",
        },
    )
    workflow.add_edge("scanner", "risk_critic")
    workflow.add_edge("risk_critic", "paper_executor")
    workflow.add_edge("paper_executor", "live_ticket_agent")
    workflow.add_edge("live_ticket_agent", "self_audit")
    workflow.add_edge("self_audit", END)

    return workflow


def compile_daily_audit_graph(checkpointer: Optional[BaseCheckpointSaver] = None):
    """Compile the daily audit graph with MemorySaver (default) or provided checkpointer."""
    workflow = build_daily_audit_graph()
    cp = checkpointer if checkpointer is not None else get_memory_checkpointer()
    return workflow.compile(checkpointer=cp)


async def get_compiled_daily_audit_graph(
    use_postgres: bool = True,
    db_url: Optional[str] = None,
):
    """Asynchronous factory: compiles daily audit graph with AsyncPostgresSaver or fallback."""
    checkpointer = await get_checkpointer(use_postgres=use_postgres, db_url=db_url)
    workflow = build_daily_audit_graph()
    return workflow.compile(checkpointer=checkpointer)


__all__ = [
    "DailyAuditState",
    "DEFAULT_RECURSION_LIMIT",
    "MANDATORY_FOOTER",
    "DEFAULT_STRATEGY_RULES",
    "is_nse_market_holiday",
    "is_nse_market_holiday_sync",
    "compute_holdings_valuation",
    "evaluate_100pt_rubric",
    "format_bracket_ticket",
    "_extract_verified_citations",
    "_synthesize_section_h_narrative",
    "invoke_audit_llm_with_fallback",
    "invoke_web_search_llm",
    "bootstrap_monte_carlo",
    "replay_historical",
    "reconciler_node",
    "scanner_node",
    "risk_critic_node",
    "paper_executor_node",
    "live_ticket_agent_node",
    "self_audit_node",
    "route_after_reconciler",
    "build_daily_audit_graph",
    "compile_daily_audit_graph",
    "get_compiled_daily_audit_graph",
]
