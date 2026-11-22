"""
ledger_db — Shared async ACID repository layer for the quant-agent-platform.

Wraps SQLAlchemy 2.0 models from contracts.models.db_models and exposes
repository functions consumed by apps/api and mcp_servers/ledger_mcp.
"""

from ledger_db.engine import create_engine, get_session, AsyncSessionFactory
from ledger_db.repositories import (
    get_cash_state,
    update_cash_balance,
    get_holdings,
    upsert_holding,
    remove_holding,
    append_real_trade,
    append_paper_order,
    get_queued_paper_orders,
    settle_queued_orders,
    get_active_gtts,
    upsert_gtt,
    cancel_gtt,
    create_pending_batch,
    get_pending_batch,
    commit_batch,
    get_portfolio_snapshot,
    get_watchlist,
    add_to_watchlist,
    get_strategy_rules,
    record_audit_run,
    record_quality_scores,
    record_missed_opportunities,
    get_recent_trades,
    get_cash_and_tax_state,
)
from ledger_db.triggers import (
    get_real_trade_log_trigger_ddl,
    get_paper_order_journal_trigger_ddl,
    install_triggers,
)
from ledger_db.constraints import (
    get_check_constraints_ddl,
    install_constraints,
)

__all__ = [
    "create_engine",
    "get_session",
    "AsyncSessionFactory",
    "get_cash_state",
    "update_cash_balance",
    "get_holdings",
    "upsert_holding",
    "remove_holding",
    "append_real_trade",
    "append_paper_order",
    "get_queued_paper_orders",
    "settle_queued_orders",
    "get_active_gtts",
    "upsert_gtt",
    "cancel_gtt",
    "create_pending_batch",
    "get_pending_batch",
    "commit_batch",
    "get_portfolio_snapshot",
    "get_watchlist",
    "add_to_watchlist",
    "get_strategy_rules",
    "record_audit_run",
    "record_quality_scores",
    "record_missed_opportunities",
    "get_recent_trades",
    "get_cash_and_tax_state",
    "get_real_trade_log_trigger_ddl",
    "get_paper_order_journal_trigger_ddl",
    "install_triggers",
    "get_check_constraints_ddl",
    "install_constraints",
]
