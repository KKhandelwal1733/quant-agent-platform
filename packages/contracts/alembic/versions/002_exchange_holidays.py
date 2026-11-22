"""Add exchange_holidays table for dynamic market calendars

Revision ID: 002_exchange_holidays
Revises: 001_initial_schema
Create Date: 2026-11-22 19:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = '002_exchange_holidays'
down_revision: Union[str, None] = '001_initial_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'exchange_holidays',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('exchange', sa.String(length=20), server_default='NSE', nullable=False),
        sa.Column('holiday_date', sa.Date(), nullable=False),
        sa.Column('session_type', sa.String(length=32), server_default='FULL_CLOSURE', nullable=False),
        sa.Column('description', sa.String(length=255), nullable=False),
        sa.Column('source_url', sa.Text(), nullable=True),
        sa.Column('content_sha256', sa.String(length=64), nullable=True),
        sa.Column('is_user_override', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('exchange', 'holiday_date', name='uq_exchange_holiday_date'),
    )
    op.create_index('ix_exchange_holidays_exchange', 'exchange_holidays', ['exchange'])
    op.create_index('ix_exchange_holidays_holiday_date', 'exchange_holidays', ['holiday_date'])
    op.create_index('ix_exchange_holidays_lookup', 'exchange_holidays', ['exchange', 'holiday_date'])


def downgrade() -> None:
    op.drop_index('ix_exchange_holidays_lookup', table_name='exchange_holidays')
    op.drop_index('ix_exchange_holidays_holiday_date', table_name='exchange_holidays')
    op.drop_index('ix_exchange_holidays_exchange', table_name='exchange_holidays')
    op.drop_table('exchange_holidays')
