"""State schema and constants for the Daily Post-Close Audit StateGraph."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict

DEFAULT_RECURSION_LIMIT = 25

MANDATORY_FOOTER = (
    "Did you execute today's recommended trade(s), modify any quantities/prices, or keep all holdings the same? "
    "Reply with 'Accepted', 'Kept Same', or your exact trade details so I can sync Live_Portfolio_Master_Tracker on your next run."
)

DEFAULT_STRATEGY_RULES: List[Dict[str, Any]] = [
    {"rule_code": "v1.0", "version": "v1.0", "rule_name": "Trend Filter", "rule_description": "Price must be above 200-DMA regime and aligned with moving averages", "is_active": True},
    {"rule_code": "v1.1", "version": "v1.1", "rule_name": "Volume Threshold", "rule_description": "Breakout day volume must exceed 1.5x 20-DMA volume average", "is_active": True},
    {"rule_code": "v1.2", "version": "v1.2", "rule_name": "Risk Gate", "rule_description": "Max 1% equity risk, max 25% single-stock weight, min 1.8R, min +0.50R net EV", "is_active": True},
    {"rule_code": "v1.3", "version": "v1.3", "rule_name": "Trailing Stop", "rule_description": "Dynamic 2.0x ATR14 trailing stop dynamics", "is_active": True},
]


class DailyAuditState(TypedDict, total=False):
    """TypedDict state contract for the Daily Post-Close Audit StateGraph."""

    # Session & Identity
    run_date: str
    run_id: str
    session_status: str
    created_at: str
    is_market_holiday: bool
    is_pre_close: bool
    session_open_prices: Dict[str, float]

    # Reconciled Balances & Holdings
    live_holdings: List[Dict[str, Any]]
    paper_holdings: List[Dict[str, Any]]
    cash_state: Dict[str, Any]
    paper_cash_state: Dict[str, Any]
    accrued_dividends: Dict[str, float]
    active_gtts: List[Dict[str, Any]]
    watchlist: List[str]
    strategy_rules: List[Dict[str, Any]]
    queued_settlements: List[Dict[str, Any]]

    # Scanner Findings
    market_regime: Dict[str, Any]
    fii_dii_flows: List[Dict[str, Any]]
    promoter_snapshots: List[Dict[str, Any]]
    corporate_actions: List[Dict[str, Any]]
    governance_flags: List[Dict[str, Any]]
    candidate_scores: List[Dict[str, Any]]
    opportunity_radar: Dict[str, Any]
    scanned_setups: List[Dict[str, Any]]
    triggered_setups: List[Dict[str, Any]]
    waiting_setups: List[Dict[str, Any]]
    web_search_findings: List[Dict[str, Any]]

    # Risk Critic Analysis & Simulations
    monte_carlo_results: Dict[str, Any]
    historical_replays: List[Dict[str, Any]]
    correlation_alerts: List[Dict[str, Any]]
    risk_verdicts: List[Dict[str, Any]]
    approved_setups: List[Dict[str, Any]]
    vetoed_setups: List[Dict[str, Any]]
    portfolio_decision: str

    # Execution & Staging
    paper_orders_executed: List[Dict[str, Any]]
    paper_orders_queued: List[Dict[str, Any]]
    live_tickets_staged: List[Dict[str, Any]]
    live_tickets_approved: List[Dict[str, Any]]
    interrupt_payload: Optional[Dict[str, Any]]

    # Audit & Scoring Artifacts
    trade_quality_scores: List[Dict[str, Any]]
    hard_stop_breaches: List[Dict[str, Any]]
    missed_opportunities: List[Dict[str, Any]]
    portfolio_equity: float
    daily_pnl: float
    daily_pnl_pct: float
    paper_equity: float
    paper_daily_pnl: float
    paper_daily_pnl_pct: float
    benchmark_return_pct: float
    audit_report_markdown: str
    skill_execution_status: Dict[str, str]
    report_file_path: Optional[str]
    db_persistence_status: Optional[str]
    error_messages: List[str]
