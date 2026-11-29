"""
SQLAlchemy 2.0 Declarative Postgres Schema Models.
Implements the single source of truth for the quantitative trading agent platform.
Enforces append-only ledger immutability and complete audit history.
"""
from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy 2.0 declarative models."""
    type_annotation_map = {
        dict: JSONB,
        Dict[str, Any]: JSONB,
        list: JSONB,
        List[Dict[str, Any]]: JSONB,
    }


# --- Enums ---

class OrderTimingStatus(str, Enum):
    FILLED_AT_CLOSE = "FILLED_AT_CLOSE"
    QUEUED_NEXT_OPEN = "QUEUED_NEXT_OPEN"


class GttOrderStatus(str, Enum):
    ACTIVE = "ACTIVE"
    TRIGGERED = "TRIGGERED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class TradeActionType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class SetupOutcomeType(str, Enum):
    EXECUTED = "EXECUTED"
    REJECTED = "REJECTED"


class BatchStatus(str, Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    COMMITTED = "COMMITTED"
    REJECTED = "REJECTED"


# --- 1. Current Live Holdings (Mutable view of active portfolio) ---
class CurrentHolding(Base):
    __tablename__ = "current_holdings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    average_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    current_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    hard_stop_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    sector: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_price: Mapped[Optional[float]] = mapped_column(Numeric(12, 4), nullable=True)
    unrealized_pnl: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    unrealized_pnl_pct: Mapped[Optional[float]] = mapped_column(Numeric(8, 4), nullable=True)
    entry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )


# --- 2. Watchlist Symbols ---
class WatchlistSymbol(Base):
    __tablename__ = "watchlist_symbols"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    sector: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    added_date: Mapped[date] = mapped_column(Date, default=lambda: datetime.now(timezone.utc).date())
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# --- 3. Active GTT Orders ---
class ActiveGttOrder(Base):
    __tablename__ = "active_gtt_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    trigger_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    limit_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    order_type: Mapped[str] = mapped_column(String(16), default="SELL", nullable=False)
    status: Mapped[GttOrderStatus] = mapped_column(
        SAEnum(GttOrderStatus, name="gtt_order_status"), default=GttOrderStatus.ACTIVE, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# --- 4. Cash and Tax State ---
class CashAndTaxState(Base):
    __tablename__ = "cash_and_tax_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    portfolio_id: Mapped[str] = mapped_column(String(64), default="default", unique=True, nullable=False)
    liquid_cash: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    reserved_cash: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0, nullable=False)
    stcg_tax_reserve: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0, nullable=False)
    total_equity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )


# --- 5. Real Trade Log (Append-Only Historical Ledger) ---
class RealTradeLog(Base):
    """
    Append-only ledger for all confirmed real executions.
    STRICTLY FORBIDDEN: UPDATE or DELETE on historical rows.
    """
    __tablename__ = "real_trade_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trade_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    batch_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    side: Mapped[TradeActionType] = mapped_column(SAEnum(TradeActionType, name="trade_action_type"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    execution_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    gross_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    stt_charges: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    brokerage_charges: Mapped[float] = mapped_column(Numeric(10, 2), default=0.0, nullable=False)
    net_amount: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    audit_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


# --- 6. Paper Holdings ---
class PaperHolding(Base):
    __tablename__ = "paper_holdings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    average_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    current_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    hard_stop_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    sector: Mapped[str] = mapped_column(String(64), nullable=False)
    unrealized_pnl: Mapped[Optional[float]] = mapped_column(Numeric(14, 2), nullable=True)
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )


# --- 7. Paper Cash State ---
class PaperCashState(Base):
    __tablename__ = "paper_cash_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    portfolio_id: Mapped[str] = mapped_column(String(64), default="paper_default", unique=True, nullable=False)
    available_cash: Mapped[float] = mapped_column(Numeric(14, 2), default=1000000.0, nullable=False)
    reserved_cash: Mapped[float] = mapped_column(Numeric(14, 2), default=0.0, nullable=False)
    total_paper_equity: Mapped[float] = mapped_column(Numeric(14, 2), default=1000000.0, nullable=False)
    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )


# --- 8. Paper Order Journal (Append-Only with order_timing_status) ---
class PaperOrderJournal(Base):
    """
    Append-only journal for simulated / paper orders.
    STRICTLY FORBIDDEN: UPDATE or DELETE on historical rows.
    """
    __tablename__ = "paper_order_journal"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    paper_order_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    side: Mapped[TradeActionType] = mapped_column(SAEnum(TradeActionType, name="paper_trade_action_type"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    stop_loss: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    target_price: Mapped[Optional[float]] = mapped_column(Numeric(12, 4), nullable=True)
    order_timing_status: Mapped[OrderTimingStatus] = mapped_column(
        SAEnum(OrderTimingStatus, name="order_timing_status"), nullable=False
    )
    slippage_bps: Mapped[float] = mapped_column(Numeric(8, 2), default=0.0, nullable=False)
    slippage_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    risk_pct_at_entry: Mapped[float] = mapped_column(Numeric(6, 4), nullable=False)
    post_trade_weight_pct: Mapped[float] = mapped_column(Numeric(6, 4), nullable=False)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# --- 9. Monthly Performance ---
class MonthlyPerformance(Base):
    __tablename__ = "monthly_performance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    starting_equity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    ending_equity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    net_pnl: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    return_pct: Mapped[float] = mapped_column(Numeric(8, 4), nullable=False)
    benchmark_return_pct: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0, nullable=False)
    max_drawdown_pct: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0, nullable=False)
    win_rate_pct: Mapped[float] = mapped_column(Numeric(8, 4), default=0.0, nullable=False)
    closed_trades_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    __table_args__ = (
        Index("ix_monthly_perf_year_month", "year", "month", unique=True),
    )


# --- 10. Daily Strategy Feedback ---
class DailyStrategyFeedback(Base):
    __tablename__ = "daily_strategy_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    market_regime: Mapped[str] = mapped_column(String(64), nullable=False)
    feedback_text: Mapped[str] = mapped_column(Text, nullable=False)
    strengths: Mapped[str] = mapped_column(Text, nullable=False)
    weaknesses: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_adjustments: Mapped[str] = mapped_column(Text, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# --- 11. Trade Quality Audit (Stores 100-pt scores for both EXECUTED and REJECTED setups) ---
class TradeQualityAudit(Base):
    __tablename__ = "trade_quality_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    setup_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    setup_type: Mapped[SetupOutcomeType] = mapped_column(
        SAEnum(SetupOutcomeType, name="setup_outcome_type"), nullable=False
    )
    trend_score: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)  # Max 25.0
    volume_score: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)  # Max 25.0
    risk_reward_score: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)  # Max 25.0
    catalyst_score: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)  # Max 25.0
    total_score: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)  # Max 100.0
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# --- 12. Missed Opportunity Register ---
class MissedOpportunityRegister(Base):
    __tablename__ = "missed_opportunity_register"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    signal_date: Mapped[date] = mapped_column(Date, nullable=False)
    trigger_price: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    potential_gain_pct: Mapped[float] = mapped_column(Numeric(8, 4), nullable=False)
    rejection_filter: Mapped[str] = mapped_column(String(128), nullable=False)
    post_analysis_notes: Mapped[str] = mapped_column(Text, nullable=False)
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# --- 13. Strategy Rules (Versioned v1.0+) ---
class StrategyRule(Base):
    __tablename__ = "strategy_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(16), nullable=False, default="v1.0")
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    rule_description: Mapped[str] = mapped_column(Text, nullable=False)
    parameters: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_strategy_rule_code_version", "rule_code", "version", unique=True),
    )


# --- 14. Rolling 60-Day Performance ---
class Rolling60dPerformance(Base):
    __tablename__ = "rolling_60d_performance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    as_of_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    win_rate_pct: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    profit_factor: Mapped[float] = mapped_column(Numeric(6, 3), nullable=False)
    max_drawdown_pct: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False)
    sharpe_ratio: Mapped[float] = mapped_column(Numeric(6, 3), nullable=False)
    total_trades_count: Mapped[int] = mapped_column(Integer, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# --- 15. HITL Pending Batches ---
class HitlPendingBatch(Base):
    __tablename__ = "hitl_pending_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_actions: Mapped[List[Dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    diff_preview: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[BatchStatus] = mapped_column(
        SAEnum(BatchStatus, name="batch_status"), default=BatchStatus.PENDING, nullable=False
    )
    hitl_token: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# --- 16. Audit Runs ---
class AuditRun(Base):
    __tablename__ = "audit_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    audit_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    session_status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    report_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    total_holdings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    portfolio_equity: Mapped[float] = mapped_column(Numeric(14, 2), nullable=False)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_audit_run_date_unique", "audit_date", unique=True),
    )


# --- 17. Tool Audit Logs ---
class ToolAuditLog(Base):
    """
    Append-only audit trail of every tool execution.
    """
    __tablename__ = "tool_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    tool_args: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# --- 18. Exchange Holidays ---
class ExchangeHoliday(Base):
    """
    Exchange calendar closures and special trading sessions.
    Auto-synced from official exchange APIs and editable via user overrides.
    """
    __tablename__ = "exchange_holidays"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    exchange: Mapped[str] = mapped_column(String(20), default="NSE", nullable=False, index=True)
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    session_type: Mapped[str] = mapped_column(String(32), default="FULL_CLOSURE", nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_user_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("exchange", "holiday_date", name="uq_exchange_holiday_date"),
        Index("ix_exchange_holidays_lookup", "exchange", "holiday_date"),
    )
