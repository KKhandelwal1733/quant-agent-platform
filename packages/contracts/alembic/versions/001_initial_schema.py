"""Initial Postgres single source of truth schema

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-11-22 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. current_holdings
    op.create_table(
        'current_holdings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('average_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('current_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('hard_stop_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('sector', sa.String(length=64), nullable=False),
        sa.Column('target_price', sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column('unrealized_pnl', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('unrealized_pnl_pct', sa.Numeric(precision=8, scale=4), nullable=True),
        sa.Column('entry_date', sa.Date(), nullable=True),
        sa.Column('last_updated', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('symbol')
    )
    op.create_index('ix_current_holdings_sector', 'current_holdings', ['sector'])
    op.create_index('ix_current_holdings_symbol', 'current_holdings', ['symbol'])

    # 2. watchlist_symbols
    op.create_table(
        'watchlist_symbols',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('sector', sa.String(length=64), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('added_date', sa.Date(), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('symbol')
    )
    op.create_index('ix_watchlist_symbols_symbol', 'watchlist_symbols', ['symbol'])

    # 3. active_gtt_orders
    op.create_table(
        'active_gtt_orders',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('order_id', sa.String(length=64), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('trigger_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('limit_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('order_type', sa.String(length=16), nullable=False),
        sa.Column('status', sa.Enum('ACTIVE', 'TRIGGERED', 'CANCELLED', 'EXPIRED', name='gtt_order_status'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('triggered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_id')
    )
    op.create_index('ix_active_gtt_orders_symbol', 'active_gtt_orders', ['symbol'])

    # 4. cash_and_tax_state
    op.create_table(
        'cash_and_tax_state',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('portfolio_id', sa.String(length=64), nullable=False),
        sa.Column('liquid_cash', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('stcg_tax_reserve', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('total_equity', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('portfolio_id')
    )

    # 5. real_trade_log (append-only)
    op.create_table(
        'real_trade_log',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('trade_id', sa.String(length=64), nullable=False),
        sa.Column('batch_id', sa.String(length=64), nullable=True),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('side', sa.Enum('BUY', 'SELL', name='trade_action_type'), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('execution_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('gross_amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('stt_charges', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('brokerage_charges', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('net_amount', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('audit_notes', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('trade_id')
    )
    op.create_index('ix_real_trade_log_symbol', 'real_trade_log', ['symbol'])
    op.create_index('ix_real_trade_log_batch_id', 'real_trade_log', ['batch_id'])

    # 6. paper_holdings
    op.create_table(
        'paper_holdings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('average_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('current_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('hard_stop_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('sector', sa.String(length=64), nullable=False),
        sa.Column('unrealized_pnl', sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column('last_updated', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('symbol')
    )
    op.create_index('ix_paper_holdings_symbol', 'paper_holdings', ['symbol'])

    # 7. paper_cash_state
    op.create_table(
        'paper_cash_state',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('portfolio_id', sa.String(length=64), nullable=False),
        sa.Column('available_cash', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('total_paper_equity', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('portfolio_id')
    )

    # 8. paper_order_journal (append-only)
    op.create_table(
        'paper_order_journal',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('paper_order_id', sa.String(length=64), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('side', sa.Enum('BUY', 'SELL', name='paper_trade_action_type'), nullable=False),
        sa.Column('quantity', sa.Integer(), nullable=False),
        sa.Column('price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('stop_loss', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('target_price', sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column('order_timing_status', sa.Enum('FILLED_AT_CLOSE', 'QUEUED_NEXT_OPEN', name='order_timing_status'), nullable=False),
        sa.Column('risk_pct_at_entry', sa.Numeric(precision=6, scale=4), nullable=False),
        sa.Column('post_trade_weight_pct', sa.Numeric(precision=6, scale=4), nullable=False),
        sa.Column('logged_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('paper_order_id')
    )
    op.create_index('ix_paper_order_journal_symbol', 'paper_order_journal', ['symbol'])

    # 9. monthly_performance
    op.create_table(
        'monthly_performance',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('month', sa.Integer(), nullable=False),
        sa.Column('starting_equity', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('ending_equity', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('net_pnl', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('return_pct', sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column('benchmark_return_pct', sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column('max_drawdown_pct', sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column('win_rate_pct', sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column('closed_trades_count', sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_monthly_perf_year_month', 'monthly_performance', ['year', 'month'], unique=True)

    # 10. daily_strategy_feedback
    op.create_table(
        'daily_strategy_feedback',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('market_regime', sa.String(length=64), nullable=False),
        sa.Column('feedback_text', sa.Text(), nullable=False),
        sa.Column('strengths', sa.Text(), nullable=False),
        sa.Column('weaknesses', sa.Text(), nullable=False),
        sa.Column('recommended_adjustments', sa.Text(), nullable=False),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('date')
    )

    # 11. trade_quality_audit
    op.create_table(
        'trade_quality_audit',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('setup_id', sa.String(length=64), nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('setup_type', sa.Enum('EXECUTED', 'REJECTED', name='setup_outcome_type'), nullable=False),
        sa.Column('trend_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('volume_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('risk_reward_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('catalyst_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('total_score', sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('evaluated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('setup_id')
    )
    op.create_index('ix_trade_quality_audit_symbol', 'trade_quality_audit', ['symbol'])

    # 12. missed_opportunity_register
    op.create_table(
        'missed_opportunity_register',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('symbol', sa.String(length=32), nullable=False),
        sa.Column('signal_date', sa.Date(), nullable=False),
        sa.Column('trigger_price', sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column('potential_gain_pct', sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column('rejection_filter', sa.String(length=128), nullable=False),
        sa.Column('post_analysis_notes', sa.Text(), nullable=False),
        sa.Column('logged_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_missed_opportunity_register_symbol', 'missed_opportunity_register', ['symbol'])

    # 13. strategy_rules
    op.create_table(
        'strategy_rules',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('rule_code', sa.String(length=64), nullable=False),
        sa.Column('version', sa.String(length=16), nullable=False),
        sa.Column('rule_name', sa.String(length=128), nullable=False),
        sa.Column('rule_description', sa.Text(), nullable=False),
        sa.Column('parameters', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_strategy_rule_code_version', 'strategy_rules', ['rule_code', 'version'], unique=True)

    # 14. rolling_60d_performance
    op.create_table(
        'rolling_60d_performance',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('as_of_date', sa.Date(), nullable=False),
        sa.Column('win_rate_pct', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('profit_factor', sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column('max_drawdown_pct', sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column('sharpe_ratio', sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column('total_trades_count', sa.Integer(), nullable=False),
        sa.Column('computed_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('as_of_date')
    )

    # 15. hitl_pending_batches
    op.create_table(
        'hitl_pending_batches',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('batch_id', sa.String(length=64), nullable=False),
        sa.Column('user_prompt', sa.Text(), nullable=False),
        sa.Column('parsed_actions', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('diff_preview', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('status', sa.Enum('PENDING', 'VERIFIED', 'COMMITTED', 'REJECTED', name='batch_status'), nullable=False),
        sa.Column('hitl_token', sa.String(length=128), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('batch_id')
    )

    # 16. audit_runs
    op.create_table(
        'audit_runs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('run_id', sa.String(length=64), nullable=False),
        sa.Column('audit_date', sa.Date(), nullable=False),
        sa.Column('session_status', sa.String(length=32), nullable=False),
        sa.Column('report_markdown', sa.Text(), nullable=False),
        sa.Column('total_holdings_count', sa.Integer(), nullable=False),
        sa.Column('portfolio_equity', sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('run_id')
    )
    op.create_index('ix_audit_runs_audit_date', 'audit_runs', ['audit_date'])

    # 17. tool_audit_logs
    op.create_table(
        'tool_audit_logs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('tool_name', sa.String(length=128), nullable=False),
        sa.Column('tool_args', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('result_sha256', sa.String(length=64), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_tool_audit_logs_timestamp', 'tool_audit_logs', ['timestamp'])
    op.create_index('ix_tool_audit_logs_tool_name', 'tool_audit_logs', ['tool_name'])
    op.create_index('ix_tool_audit_logs_result_sha256', 'tool_audit_logs', ['result_sha256'])


def downgrade() -> None:
    op.drop_table('tool_audit_logs')
    op.drop_table('audit_runs')
    op.drop_table('hitl_pending_batches')
    op.drop_table('rolling_60d_performance')
    op.drop_table('strategy_rules')
    op.drop_table('missed_opportunity_register')
    op.drop_table('trade_quality_audit')
    op.drop_table('daily_strategy_feedback')
    op.drop_table('monthly_performance')
    op.drop_table('paper_order_journal')
    op.drop_table('paper_cash_state')
    op.drop_table('paper_holdings')
    op.drop_table('real_trade_log')
    op.drop_table('cash_and_tax_state')
    op.drop_table('active_gtt_orders')
    op.drop_table('watchlist_symbols')
    op.drop_table('current_holdings')
