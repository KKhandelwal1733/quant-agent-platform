import pytest
from sqlalchemy import create_engine, inspect
from contracts.models.db_models import (
    ActiveGttOrder,
    AuditRun,
    Base,
    CashAndTaxState,
    CurrentHolding,
    DailyStrategyFeedback,
    GttOrderStatus,
    HitlPendingBatch,
    MissedOpportunityRegister,
    MonthlyPerformance,
    OrderTimingStatus,
    PaperCashState,
    PaperHolding,
    PaperOrderJournal,
    RealTradeLog,
    Rolling60dPerformance,
    SetupOutcomeType,
    StrategyRule,
    ToolAuditLog,
    TradeActionType,
    TradeQualityAudit,
    WatchlistSymbol,
)


def test_all_eighteen_tables_present_in_metadata():
    expected_tables = {
        "current_holdings",
        "watchlist_symbols",
        "active_gtt_orders",
        "cash_and_tax_state",
        "real_trade_log",
        "paper_holdings",
        "paper_cash_state",
        "paper_order_journal",
        "monthly_performance",
        "daily_strategy_feedback",
        "trade_quality_audit",
        "missed_opportunity_register",
        "strategy_rules",
        "rolling_60d_performance",
        "hitl_pending_batches",
        "audit_runs",
        "tool_audit_logs",
        "exchange_holidays",
    }

    metadata_tables = set(Base.metadata.tables.keys())
    assert expected_tables.issubset(metadata_tables), f"Missing tables: {expected_tables - metadata_tables}"
    assert len(expected_tables) == 18


def test_current_holdings_columns():
    table = Base.metadata.tables["current_holdings"]
    cols = {c.name for c in table.columns}
    assert "hard_stop_price" in cols, "current_holdings must contain hard_stop_price"
    assert "sector" in cols, "current_holdings must contain sector"
    assert "average_price" in cols
    assert "quantity" in cols
    assert "current_price" in cols


def test_paper_order_journal_timing_status_enum():
    table = Base.metadata.tables["paper_order_journal"]
    cols = {c.name for c in table.columns}
    assert "order_timing_status" in cols, "paper_order_journal must contain order_timing_status"
    assert "risk_pct_at_entry" in cols
    assert "post_trade_weight_pct" in cols

    timing_col = table.columns["order_timing_status"]
    # Check enum values
    enum_vals = set(timing_col.type.enums)
    assert "FILLED_AT_CLOSE" in enum_vals
    assert "QUEUED_NEXT_OPEN" in enum_vals


def test_trade_quality_audit_scores():
    table = Base.metadata.tables["trade_quality_audit"]
    cols = {c.name for c in table.columns}
    assert "setup_type" in cols
    assert "trend_score" in cols
    assert "volume_score" in cols
    assert "risk_reward_score" in cols
    assert "catalyst_score" in cols
    assert "total_score" in cols
    assert "rejection_reason" in cols

    outcome_col = table.columns["setup_type"]
    enum_vals = set(outcome_col.type.enums)
    assert "EXECUTED" in enum_vals
    assert "REJECTED" in enum_vals


def test_strategy_rules_versioning():
    table = Base.metadata.tables["strategy_rules"]
    cols = {c.name for c in table.columns}
    assert "version" in cols, "strategy_rules must contain version column"
    assert "rule_code" in cols
    assert "parameters" in cols


def test_sqlite_schema_compilation_and_table_creation():
    """Verify all 18 tables can compile and create cleanly in an in-memory SQLite engine."""
    # SQLite doesn't natively support postgresql.JSONB, so we create with JSON-mapped dialect
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    inspector = inspect(engine)
    created_tables = set(inspector.get_table_names())
    assert len(created_tables) == 18
    assert "exchange_holidays" in created_tables



def test_reserved_cash_and_slippage_columns():
    cash_cols = {c.name for c in Base.metadata.tables["cash_and_tax_state"].columns}
    paper_cash_cols = {c.name for c in Base.metadata.tables["paper_cash_state"].columns}
    paper_order_cols = {c.name for c in Base.metadata.tables["paper_order_journal"].columns}

    assert "reserved_cash" in cash_cols
    assert "reserved_cash" in paper_cash_cols
    assert "slippage_bps" in paper_order_cols
    assert "slippage_inr" in paper_order_cols
