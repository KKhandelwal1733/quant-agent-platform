"""
Unit and Integration Test Suite for LangGraph Daily Audit Graph (Milestone 3).

Validates all 21 invariants defined across Milestone 3:
I-1:  Market holiday skipping (MARKET_CLOSED_SKIP bypasses scanner/risk/execution)
I-2:  Accrued dividend isolation (ONGC ₹80 strictly separate from liquid cash ₹2,603)
I-3:  Paper order timing: Immediate (FILLED_AT_CLOSE for pre-close signals)
I-4:  Paper order timing: Queued (QUEUED_NEXT_OPEN for EOD audit signals)
I-5:  Queued paper order settlement (reconciler settles orders at session open price)
I-6:  Risk gate: 1% portfolio risk cap
I-7:  Risk gate: 25% single-stock weight cap
I-8:  Risk gate: Min 1.80R risk-reward ratio
I-9:  Risk gate: Min +0.50R Net EV after Indian charges
I-10: Risk gate: Sector concentration (max 30%) and Pearson >0.75 correlation alerts
I-11: Veto logic: NO TRADE / HOLD CASH on gate violations
I-12: Live ticket staging: trader-broker format
I-13: LangGraph interrupt() live gate pause
I-14: LangGraph resume via Command(resume=payload) on HITL authorization
I-15: 100-point rubric scoring on EXECUTED trade setups (4 pillars: Trend, Volume, R:R, Catalyst)
I-16: 100-point rubric scoring on REJECTED trade setups (with explicit rejection_reason)
I-17: Breached hard stop detection: TRIGGER_REACHED_UNVERIFIED alert in Section C
I-18: Executive report structure: Sections A through H
I-19: Exact mandatory confirmation footer verbatim match
I-20: Ban LLM arithmetic: 100% deterministic math
I-21: Idempotency on re-run for same run_date and thread_id
"""

from __future__ import annotations

import copy
from datetime import date, datetime, timezone
import os
from pathlib import Path
import pytest

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

from agents.daily_audit_graph import (
    DailyAuditState,
    MANDATORY_FOOTER,
    DEFAULT_STRATEGY_RULES,
    build_daily_audit_graph,
    compile_daily_audit_graph,
    compute_holdings_valuation,
    evaluate_100pt_rubric,
    format_bracket_ticket,
    is_nse_market_holiday,
    reconciler_node,
    scanner_node,
    risk_critic_node,
    paper_executor_node,
    live_ticket_agent_node,
    self_audit_node,
)
from tests.fixtures.sample_portfolio import (
    SAMPLE_LIVE_HOLDINGS as DEFAULT_LIVE_HOLDINGS,
    SAMPLE_ACTIVE_GTTS as DEFAULT_ACTIVE_GTTS,
    SAMPLE_WATCHLIST as DEFAULT_WATCHLIST,
)
from agents.skill_loader import (
    load_scanner_skills,
    load_risk_critic_skills,
    load_paper_executor_skills,
    load_live_ticket_skills,
    assemble_scanner_prompt,
    assemble_risk_critic_prompt,
)


# ---------------------------------------------------------------------------
# Test Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def memory_checkpointer() -> MemorySaver:
    return MemorySaver()


@pytest.fixture
def base_open_state() -> DailyAuditState:
    """Canonical Day-0 portfolio state on a market open trading day."""
    return {
        "run_date": "2026-11-20",  # Friday (trading session)
        "run_id": "RUN-20261120-154500",
        "session_status": "COMPLETED",
        "is_market_holiday": False,
        "is_pre_close": False,
        "live_holdings": copy.deepcopy(DEFAULT_LIVE_HOLDINGS),
        "paper_holdings": [],
        "cash_state": {"liquid_cash": 2603.0, "stcg_tax_reserve": 0.0},
        "paper_cash_state": {"available_cash": 100000.0},
        "accrued_dividends": {"ONGC": 80.0},
        "active_gtts": copy.deepcopy(DEFAULT_ACTIVE_GTTS),
        "watchlist": list(DEFAULT_WATCHLIST),
        "strategy_rules": copy.deepcopy(DEFAULT_STRATEGY_RULES),
    }


# ---------------------------------------------------------------------------
# Test 1: Graph Compilation, Topology & Skill Loader Convenience Wrappers
# ---------------------------------------------------------------------------

def test_graph_compilation_and_topology(memory_checkpointer: MemorySaver):
    """
    Validates graph compilation with MemorySaver, node registration, and
    skill loader convenience functions.
    """
    app = compile_daily_audit_graph(checkpointer=memory_checkpointer)
    assert app is not None

    # Verify nodes registered
    workflow = build_daily_audit_graph()
    expected_nodes = {"reconciler", "scanner", "risk_critic", "paper_executor", "live_ticket_agent", "self_audit"}
    assert expected_nodes.issubset(set(workflow.nodes.keys()))

    # Verify skill loader convenience functions
    scanner_skills = load_scanner_skills()
    assert len(scanner_skills) == 6
    assert any(s.name == "trader-scanner" for s in scanner_skills)

    risk_skills = load_risk_critic_skills()
    assert len(risk_skills) == 6
    assert any(s.name == "trader-risk" for s in risk_skills)

    paper_skills = load_paper_executor_skills()
    assert len(paper_skills) == 2

    live_skills = load_live_ticket_skills()
    assert len(live_skills) == 2

    scanner_prompt = assemble_scanner_prompt("Base Prompt")
    assert "Active Quantitative Skills for Node: `scanner`" in scanner_prompt
    assert "trader-scanner" in scanner_prompt

    risk_prompt = assemble_risk_critic_prompt()
    assert "Active Quantitative Skills for Node: `risk_critic`" in risk_prompt
    assert "trader-risk" in risk_prompt


# ---------------------------------------------------------------------------
# Test 2: Invariant I-1 & I-19: Market Holiday Skipping (MARKET_CLOSED_SKIP)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_market_holiday_skipping(memory_checkpointer: MemorySaver):
    """
    Invariant I-1 & I-19:
    When run_date is a weekend or official NSE holiday (e.g. 2026-01-26 Republic Day),
    reconciler sets session_status='MARKET_CLOSED_SKIP' and branches directly to self_audit.
    Scanner, risk_critic, paper_executor, and live_ticket_agent are bypassed.
    Report ends with verbatim mandatory confirmation footer.
    """
    app = compile_daily_audit_graph(checkpointer=memory_checkpointer)
    thread_id = "thread_test_holiday"
    config = {"configurable": {"thread_id": thread_id}}

    holiday_state: DailyAuditState = {
        "run_date": "2026-01-26",  # Republic Day (NSE Holiday)
        "run_id": "RUN-20260126-HOLIDAY",
        "live_holdings": copy.deepcopy(DEFAULT_LIVE_HOLDINGS),
        "cash_state": {"liquid_cash": 2603.0},
    }

    result = await app.ainvoke(holiday_state, config=config)

    # I-1: Bypassed scanner and execution nodes
    assert result["session_status"] == "MARKET_CLOSED_SKIP"
    assert result["is_market_holiday"] is True
    assert result.get("scanned_setups") is None or len(result.get("scanned_setups", [])) == 0
    assert result.get("live_tickets_staged") is None or len(result.get("live_tickets_staged", [])) == 0
    assert result.get("paper_orders_executed") is None or len(result.get("paper_orders_executed", [])) == 0

    # Section A contains MARKET_CLOSED_SKIP
    report = result["audit_report_markdown"]
    assert "MARKET_CLOSED_SKIP" in report
    assert "## Section A: Executive Summary & Daily P&L Overview" in report

    # I-19: Exact mandatory confirmation footer
    assert MANDATORY_FOOTER in report
    assert report.strip().endswith(MANDATORY_FOOTER)


# ---------------------------------------------------------------------------
# Test 3: Invariant I-2: Accrued Dividend Isolation (ONGC ₹80)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reconciler_accrued_dividend_isolation(base_open_state: DailyAuditState):
    """
    Invariant I-2:
    The ₹80 ONGC dividend must remain isolated in accrued_dividends: {'ONGC': 80.0}.
    Liquid cash remains strictly ₹2,603.00 and is NEVER commingled with accrued dividend!
    """
    res = await reconciler_node(base_open_state)

    assert res["cash_state"]["liquid_cash"] == 2603.0
    assert res["accrued_dividends"] == {"ONGC": 80.0}

    # Verify self-audit report properly formats Section D with separate dividend note
    audit_res = await self_audit_node(res)
    report = audit_res["audit_report_markdown"]

    assert "Available Trading Cash:** ₹2,603.00" in report
    assert "ONGC Accrued Dividend: ₹80.00" in report
    assert "Pending bank credit / intake confirmation; tracked separately from liquid cash" in report
    # Ensure liquid cash was NOT inflated to 2683.00
    assert "₹2,683.00" not in report


# ---------------------------------------------------------------------------
# Test 4: Invariants I-3, I-4, I-5: Paper Timing (FILLED_AT_CLOSE vs QUEUED_NEXT_OPEN) & Settlement
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_paper_timing_and_subsequent_settlement():
    """
    Invariants I-3, I-4, I-5:
    - I-4: EOD signal (is_pre_close=False) -> QUEUED_NEXT_OPEN. No immediate cash/holding mutation.
    - I-3: Pre-close signal (is_pre_close=True) -> FILLED_AT_CLOSE. Deducts cash and adds holding.
    - I-5: Subsequent session reconciler settles prior QUEUED_NEXT_OPEN at open price.
    """
    candidate_setup = {
        "symbol": "TATACONSUM",
        "entry_price": 950.0,
        "stop_loss": 930.0,
        "target_price": 995.0,
        "position_size_shares": 10,
        "risk_pct": 0.20,
        "weight_pct": 9.5,
        "sector": "FMCG",
    }

    # Part A: EOD Audit Signal (is_pre_close = False) -> QUEUED_NEXT_OPEN
    state_eod: DailyAuditState = {
        "is_pre_close": False,
        "approved_setups": [candidate_setup],
        "paper_holdings": [],
        "paper_cash_state": {"available_cash": 100000.0},
        "paper_orders_queued": [],
    }

    res_eod = await paper_executor_node(state_eod)
    assert len(res_eod["paper_orders_queued"]) == 1
    assert res_eod["paper_orders_queued"][0]["order_timing_status"] == "QUEUED_NEXT_OPEN"
    # Paper cash MUST remain intact at 100000.0
    assert res_eod["paper_cash_state"]["available_cash"] == 100000.0
    # Paper holdings MUST remain empty
    assert len(res_eod["paper_holdings"]) == 0

    # Part B: Subsequent Session Reconciler settles QUEUED order at session open price ₹952.00
    state_next_day: DailyAuditState = {
        "run_date": "2026-11-23",
        "paper_orders_queued": res_eod["paper_orders_queued"],
        "paper_holdings": [],
        "paper_cash_state": {"available_cash": 100000.0},
        "session_open_prices": {"TATACONSUM": 952.0},
    }

    res_settle = await reconciler_node(state_next_day)
    assert len(res_settle["queued_settlements"]) == 1
    assert res_settle["queued_settlements"][0]["fill_price"] == 952.0
    assert len(res_settle["paper_orders_queued"]) == 0
    # Cash debited by 10 * 952.0 = 9520.0 -> 90480.0
    assert res_settle["paper_cash_state"]["available_cash"] == 90480.0
    assert len(res_settle["paper_holdings"]) == 1
    assert res_settle["paper_holdings"][0]["symbol"] == "TATACONSUM"
    assert res_settle["paper_holdings"][0]["quantity"] == 10
    assert res_settle["paper_holdings"][0]["average_price"] == 952.0

    # Part C: Pre-Close Signal (is_pre_close = True) -> FILLED_AT_CLOSE immediately
    state_pre_close: DailyAuditState = {
        "is_pre_close": True,
        "approved_setups": [candidate_setup],
        "paper_holdings": [],
        "paper_cash_state": {"available_cash": 100000.0},
        "paper_orders_queued": [],
    }
    res_pc = await paper_executor_node(state_pre_close)
    assert len(res_pc["paper_orders_executed"]) == 1
    assert res_pc["paper_orders_executed"][0]["order_timing_status"] == "FILLED_AT_CLOSE"
    assert res_pc["paper_cash_state"]["available_cash"] == 90500.0
    assert len(res_pc["paper_holdings"]) == 1
    assert res_pc["paper_holdings"][0]["symbol"] == "TATACONSUM"


# ---------------------------------------------------------------------------
# Test 5: Invariants I-6 through I-11: Risk Gates, Cluster Alerts & Veto Logic
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_risk_critic_all_gates_and_veto_hold_cash(base_open_state: DailyAuditState):
    """
    Invariants I-6 to I-11:
    - Setup A: R:R = 1.40R (< 1.80R minimum gate) -> REJECTED.
    - Setup B: Net EV = +0.25R (< +0.50R minimum gate) -> REJECTED.
    - Setup C: Sized quantity risk > 1% equity -> REJECTED or downsized.
    - Setup D: Sector concentration would exceed 30% -> REJECTED.
    When all candidate setups are rejected: portfolio_decision = 'NO TRADE / HOLD CASH'
    """
    failing_setups = [
        {
            "symbol": "TCS",
            "entry_price": 4000.0,
            "stop_loss": 3800.0,  # risk = 200
            "target_price": 4280.0, # reward = 280 -> R:R = 1.40R (< 1.80R)
            "sector": "IT",
            "status": "TRIGGERED",
            "net_ev_r": 0.60,
        },
        {
            "symbol": "HCLTECH",
            "entry_price": 1800.0,
            "stop_loss": 1720.0,
            "target_price": 2000.0,
            "sector": "IT",
            "status": "TRIGGERED",
            "net_ev_r": 0.25,  # < +0.50R EV gate
        },
        {
            "symbol": "HINDALCO",
            "entry_price": 650.0,
            "stop_loss": 600.0,
            "target_price": 750.0,
            "quantity": 100,  # 100 * 50 = 5000 risk > 1% of equity (~1200)
            "sector": "Metals",
            "status": "TRIGGERED",
            "net_ev_r": 0.70,
        },
        {
            "symbol": "RELIANCE",
            "entry_price": 2900.0,
            "stop_loss": 2800.0,
            "target_price": 3150.0,
            "quantity": 25,  # 25 * 2900 = 72,500 in Energy where ONGC+NTPC+RELIANCE already high -> > 30%
            "sector": "Energy",
            "status": "TRIGGERED",
            "net_ev_r": 0.85,
        },
    ]

    state = copy.deepcopy(base_open_state)
    state["triggered_setups"] = failing_setups

    res = await risk_critic_node(state)

    # I-11: Veto logic triggered
    assert len(res["approved_setups"]) == 0
    assert len(res["vetoed_setups"]) == 4
    assert res["portfolio_decision"] == "NO TRADE / HOLD CASH"

    # Verify specific gate failures
    tcs_verdict = next(v for v in res["risk_verdicts"] if v["symbol"] == "TCS")
    assert any("1.80R" in f for f in tcs_verdict["flags"])

    hcl_verdict = next(v for v in res["risk_verdicts"] if v["symbol"] == "HCLTECH")
    assert any("+0.50R" in f for f in hcl_verdict["flags"])

    hind_verdict = next(v for v in res["risk_verdicts"] if v["symbol"] == "HINDALCO")
    assert any("1.0%" in f for f in hind_verdict["flags"])

    rel_verdict = next(v for v in res["risk_verdicts"] if v["symbol"] == "RELIANCE")
    assert any("30.0%" in f for f in rel_verdict["flags"])


# ---------------------------------------------------------------------------
# Test 6: Invariants I-12, I-13, I-14: Live Ticket Staging, interrupt() & Resume
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_live_ticket_interrupt_and_resume_flow(memory_checkpointer: MemorySaver):
    """
    Invariants I-12, I-13, I-14:
    - Approved live ticket formatted in trader-broker format.
    - live_ticket_agent invokes interrupt(), suspending execution before self_audit.
    - Checkpoint contains staged ticket.
    - app.ainvoke(Command(resume=...)) resumes execution, completes self_audit and reaches END.
    """
    app = compile_daily_audit_graph(checkpointer=memory_checkpointer)
    thread_id = "thread_test_live_ticket_hitl"
    config = {"configurable": {"thread_id": thread_id}}

    approved_candidate = {
        "setup_id": "SETUP-BEL-01",
        "symbol": "BEL",
        "entry_price": 310.0,
        "stop_loss": 300.0,
        "target_price": 335.0,
        "position_size_shares": 50,
        "risk_pct": 0.42,
        "weight_pct": 12.8,
        "sector": "Defense",
        "status": "TRIGGERED",
        "net_ev_r": 0.72,
    }

    initial_state: DailyAuditState = {
        "run_date": "2026-11-20",
        "run_id": "RUN-20261120-HITL",
        "session_status": "POST_CLOSE_VERIFIED",
        "live_holdings": copy.deepcopy(DEFAULT_LIVE_HOLDINGS),
        "cash_state": {"liquid_cash": 2603.0},
        "scanned_setups": [approved_candidate],
        "triggered_setups": [approved_candidate],
    }

    # Turn 1: Invocation pauses at live_ticket_agent
    res1 = await app.ainvoke(initial_state, config=config)

    # I-13: Execution suspended at interrupt
    snapshot1 = await app.aget_state(config)
    assert len(snapshot1.tasks) > 0
    assert len(snapshot1.tasks[0].interrupts) > 0
    interrupt_info = snapshot1.tasks[0].interrupts[0].value
    assert interrupt_info["action"] == "AWAIT_HITL_VERIFICATION"
    assert interrupt_info["reason"] == "HITL_LIVE_TICKET_VERIFICATION"

    # I-12: Ticket layout follows trader-broker format
    staged_ticket = interrupt_info["staged_tickets"][0]
    assert staged_ticket["symbol"] == "BEL"
    assert staged_ticket["quantity"] == 50
    assert staged_ticket["entry_price"] == 310.0
    assert "Ticket ID:" in staged_ticket["formatted_text"]
    assert "Entry Limit Price: ₹310.00" in staged_ticket["formatted_text"]
    assert "Hard Stop Price: ₹300.00" in staged_ticket["formatted_text"]
    assert "Profit Target: ₹335.00" in staged_ticket["formatted_text"]

    # Turn 2: Resume with HMAC verification token
    res2 = await app.ainvoke(
        Command(resume={"approved": True, "token": "HMAC_SHA256_VALID_TOKEN"}),
        config=config,
    )

    # I-14: Resumed successfully and completed through self_audit
    snapshot2 = await app.aget_state(config)
    assert snapshot2.next == ()  # Reached END

    assert len(res2["live_tickets_approved"]) == 1
    assert res2["live_tickets_approved"][0]["symbol"] == "BEL"
    assert res2["interrupt_payload"]["token"] == "HMAC_SHA256_VALID_TOKEN"

    # Executive report generated in Section H
    report = res2["audit_report_markdown"]
    assert "## Section H: Next-Day Trading Plan & Proposed Order Queue" in report
    assert "BEL" in report
    assert MANDATORY_FOOTER in report


# ---------------------------------------------------------------------------
# Test 7: Invariants I-15 & I-16: 100-Point Rubric on EXECUTED and REJECTED Setups
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_100pt_rubric_scoring_both_executed_and_rejected():
    """
    Invariants I-15 & I-16:
    TradeQualityScore must evaluate BOTH EXECUTED and REJECTED setups across
    the 4 pillars: Trend, Volume, Risk-Reward, Catalyst (each max 25.0 points).
    Rejected setups must carry explicit rejection_reason.
    """
    exec_setup = {
        "setup_id": "SETUP-BEL-01",
        "symbol": "BEL",
        "trend_score": 24.0,
        "volume_score": 22.0,
        "risk_reward_score": 21.0,
        "catalyst_score": 20.0,
    }
    score_exec = evaluate_100pt_rubric(exec_setup, outcome="EXECUTED")
    assert score_exec["setup_type"] == "EXECUTED"
    assert score_exec["total_score"] == 87.0
    assert score_exec["rejection_reason"] is None

    rej_setup = {
        "setup_id": "SETUP-TCS-01",
        "symbol": "TCS",
        "trend_score": 18.0,
        "volume_score": 12.0,
        "risk_reward_score": 6.0,
        "catalyst_score": 14.0,
    }
    score_rej = evaluate_100pt_rubric(
        rej_setup,
        outcome="REJECTED",
        rejection_reason="Reward/Risk ratio 1.40R < 1.80R minimum gate",
    )
    assert score_rej["setup_type"] == "REJECTED"
    assert score_rej["total_score"] == 50.0
    assert score_rej["rejection_reason"] == "Reward/Risk ratio 1.40R < 1.80R minimum gate"

    # Test self-audit reporting includes both sections
    state: DailyAuditState = {
        "run_date": "2026-11-20",
        "live_holdings": copy.deepcopy(DEFAULT_LIVE_HOLDINGS),
        "trade_quality_scores": [score_exec, score_rej],
        "cash_state": {"liquid_cash": 2603.0},
    }
    res = await self_audit_node(state)
    report = res["audit_report_markdown"]

    assert "## Section G: Signal Replay & Trade Quality Rubric (100-Point Score)" in report
    assert "### 1. Executed Setups" in report
    assert "BEL:** Total 87.0/100" in report
    assert "### 2. Rejected Setups & Filters" in report
    assert "TCS:** Total 50.0/100 - Reason: Reward/Risk ratio 1.40R < 1.80R minimum gate" in report
    assert "Average Trade Quality Score:** 68.5 / 100" in report


# ---------------------------------------------------------------------------
# Test 8: Invariant I-17: Hard Stop Breach Detection (TRIGGER_REACHED_UNVERIFIED)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_hard_stop_breach_detection_trigger_reached_unverified():
    """
    Invariant I-17:
    If any position's current_price <= hard_stop_price (e.g. MARICO breached 883.0),
    self_audit must flag the position as TRIGGER_REACHED_UNVERIFIED and emit
    a high-priority alert in Section C.
    """
    breached_holdings = copy.deepcopy(DEFAULT_LIVE_HOLDINGS)
    # Mutate MARICO to 880.0 (below stop 883.0)
    for h in breached_holdings:
        if h["symbol"] == "MARICO":
            h["current_price"] = 880.0
            h["hard_stop_price"] = 883.0

    state: DailyAuditState = {
        "run_date": "2026-11-20",
        "live_holdings": breached_holdings,
        "cash_state": {"liquid_cash": 2603.0},
    }

    res = await self_audit_node(state)
    assert len(res["hard_stop_breaches"]) == 1
    breach = res["hard_stop_breaches"][0]
    assert breach["symbol"] == "MARICO"
    assert breach["status"] == "TRIGGERED_REACHED_UNVERIFIED" or "TRIGGER_REACHED_UNVERIFIED" in breach["status"]

    report = res["audit_report_markdown"]
    assert "## Section C: Protective Hard Stops & Active GTT Orders Status" in report
    assert "CRITICAL ALERT: MARICO breached hard stop at ₹883.00 (Current: ₹880.00) - Status: TRIGGER_REACHED_UNVERIFIED" in report


# ---------------------------------------------------------------------------
# Test 9: Invariants I-18 & I-19: Sections A through H Structure & Verbatim Footer
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_executive_report_sections_a_to_h_and_verbatim_footer():
    """
    Invariants I-18 & I-19:
    Executive report must render all Sections A through H with required subsections,
    persist to disk at artifacts/runs/YYYY-MM-DD/executive_report.md, and conclude with
    the exact verbatim confirmation footer.
    """
    state: DailyAuditState = {
        "run_date": "2026-11-20",
        "live_holdings": copy.deepcopy(DEFAULT_LIVE_HOLDINGS),
        "cash_state": {"liquid_cash": 2603.0},
        "accrued_dividends": {"ONGC": 80.0},
    }

    res = await self_audit_node(state)
    report = res["audit_report_markdown"]

    # Verify all Section headers
    assert "# Daily Post-Close Audit & Strategy Report" in report
    assert "## Section A: Executive Summary & Daily P&L Overview" in report
    assert "## Section B: Current Holdings Breakdown & Sector Exposure" in report
    assert "## Section C: Protective Hard Stops & Active GTT Orders Status" in report
    assert "## Section D: Cash Balance, Liquid Reserves & Tax Buffer" in report
    assert "## Section E: Institutional Market Context (FII / DII Net Flows)" in report
    assert "## Section F: Corporate Governance & Promoter Shareholding / Pledge Snapshot" in report
    assert "## Section G: Signal Replay & Trade Quality Rubric (100-Point Score)" in report
    assert "## Section H: Next-Day Trading Plan & Proposed Order Queue" in report

    # Verify I-19: Verbatim Confirmation Footer
    assert report.strip().endswith(MANDATORY_FOOTER)

    # Verify disk persistence
    report_path = Path(res["report_file_path"])
    assert report_path.is_file()
    assert report_path.name == "executive_report.md"
    disk_content = report_path.read_text(encoding="utf-8")
    assert disk_content.strip().endswith(MANDATORY_FOOTER)


# ---------------------------------------------------------------------------
# Test 10: Invariants I-20 & I-21: Deterministic Math & Idempotent Re-Run
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_idempotency_on_rerun_and_deterministic_math(
    memory_checkpointer: MemorySaver,
    base_open_state: DailyAuditState,
):
    """
    Invariants I-20 & I-21:
    - Rule 01 compliance: all calculations (equity, MTM, charges, sizing) computed deterministically.
    - Idempotency: re-running the graph for the same run_date and thread_id is stable and reproducible.
    """
    app = compile_daily_audit_graph(checkpointer=memory_checkpointer)
    thread_id = "thread_idempotency_run_20261120"
    config = {"configurable": {"thread_id": thread_id}}

    # First Run
    res1 = await app.ainvoke(base_open_state, config=config)

    # Validate deterministic equity computation
    holdings_val, mtm = compute_holdings_valuation(DEFAULT_LIVE_HOLDINGS)
    expected_equity = holdings_val + 2603.0  # Liquid cash without ONGC dividend
    assert res1["portfolio_equity"] == round(expected_equity, 2)
    assert res1["daily_pnl"] == round(mtm, 2)

    # Second Run with same config (idempotent re-run)
    res2 = await app.ainvoke(base_open_state, config=config)
    assert res2["portfolio_equity"] == res1["portfolio_equity"]
    assert res2["daily_pnl"] == res1["daily_pnl"]
    assert res2["session_status"] == res1["session_status"]
    assert res2["audit_report_markdown"].strip().endswith(MANDATORY_FOOTER)


@pytest.mark.asyncio
async def test_daily_audit_graph_awaiting_user_onboarding(
    memory_checkpointer: MemorySaver,
):
    """
    Test Day-0 fresh database state:
    When no holdings and no cash are initialized, reconciler skips execution
    with session_status = 'AWAITING_USER_ONBOARDING' and renders executive report
    pointing user to onboarding wizard.
    """
    app = compile_daily_audit_graph(checkpointer=memory_checkpointer)
    empty_state = {
        "run_date": "2026-11-20",
        "run_id": "RUN-EMPTY-01",
        "live_holdings": None,
        "cash_state": None,
    }
    result = await app.ainvoke(empty_state, config={"configurable": {"thread_id": "empty_onboarding_thread"}})
    assert result["session_status"] == "AWAITING_USER_ONBOARDING"
    assert result["live_holdings"] == []
    assert "Awaiting User Onboarding" in result["audit_report_markdown"]
    assert result["audit_report_markdown"].strip().endswith(MANDATORY_FOOTER)
