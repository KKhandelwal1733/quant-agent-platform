"""Add reserved_cash to cash_and_tax_state/paper_cash_state and slippage fields to paper_order_journal

Revision ID: 003_master_spec_gaps
Revises: 002_exchange_holidays
Create Date: 2026-11-29 15:10:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '003_master_spec_gaps'
down_revision: Union[str, None] = '002_exchange_holidays'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'cash_and_tax_state',
        sa.Column('reserved_cash', sa.Numeric(precision=14, scale=2), server_default='0.0', nullable=False),
    )
    op.add_column(
        'paper_cash_state',
        sa.Column('reserved_cash', sa.Numeric(precision=14, scale=2), server_default='0.0', nullable=False),
    )
    op.add_column(
        'paper_order_journal',
        sa.Column('slippage_bps', sa.Numeric(precision=8, scale=2), server_default='0.0', nullable=False),
    )
    op.add_column(
        'paper_order_journal',
        sa.Column('slippage_inr', sa.Numeric(precision=12, scale=2), server_default='0.0', nullable=False),
    )


def downgrade() -> None:
    op.drop_column('paper_order_journal', 'slippage_inr')
    op.drop_column('paper_order_journal', 'slippage_bps')
    op.drop_column('paper_cash_state', 'reserved_cash')
    op.drop_column('cash_and_tax_state', 'reserved_cash')
