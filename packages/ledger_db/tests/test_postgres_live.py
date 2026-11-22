"""
Live PostgreSQL / Supabase Integration and ACID Verification Tests.

Exercises real Supabase Postgres transactions, SELECT ... FOR UPDATE row-locking,
append-only triggers on real_trade_log and paper_order_journal, and CHECK constraints.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from contracts.models.db_models import (
    Base,
    CashAndTaxState,
    CurrentHolding,
    OrderTimingStatus,
    PaperCashState,
    PaperOrderJournal,
    RealTradeLog,
    TradeActionType,
)
from ledger_db.constraints import install_constraints
from ledger_db.engine import create_engine, load_env_files, normalize_database_url
from ledger_db.repositories import (
    append_paper_order,
    append_real_trade,
    get_cash_state,
    get_holdings,
    remove_holding,
    update_cash_balance,
    upsert_holding,
)
from ledger_db.triggers import install_triggers

load_env_files()
_db_url = os.environ.get("DATABASE_URL", "")
IS_POSTGRES = bool(_db_url and ("postgres" in _db_url.lower()))

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        not IS_POSTGRES,
        reason="Real PostgreSQL/Supabase DATABASE_URL not configured in environment or .env.local",
    ),
]


@pytest.fixture
async def pg_engine():
    """Create function-scoped async engine for Supabase Postgres."""
    eng, _ = create_engine(_db_url)
    yield eng
    await eng.dispose()


async def test_supabase_acid_cash_locking_and_rollback(pg_engine):
    """Verify SELECT ... FOR UPDATE row-locking and ACID rollback on insufficient cash in real Postgres."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sm = async_sessionmaker(pg_engine, expire_on_commit=False)
    p_id = f"test_acid_{uuid.uuid4().hex[:8]}"

    async with sm() as session:
        # Seed cash
        cash_row = CashAndTaxState(
            portfolio_id=p_id,
            liquid_cash=10_000.0,
            stcg_tax_reserve=0.0,
            total_equity=10_000.0,
        )
        session.add(cash_row)
        await session.commit()

        # Update cash with FOR UPDATE
        await update_cash_balance(session, p_id, -3_000.0)
        await session.commit()

        row = await get_cash_state(session, p_id)
        assert row is not None
        assert float(row.liquid_cash) == 7_000.0

        # Attempt to overdraw -> must raise ValueError and roll back
        with pytest.raises(ValueError, match="Insufficient cash"):
            await update_cash_balance(session, p_id, -15_000.0)
        await session.rollback()

        # Balance remains 7,000
        row_after = await get_cash_state(session, p_id)
        assert row_after is not None
        assert float(row_after.liquid_cash) == 7_000.0


async def test_supabase_append_only_trigger_real_trade_log(pg_engine):
    """Verify BEFORE UPDATE OR DELETE -> RAISE EXCEPTION on real_trade_log in Supabase."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sm = async_sessionmaker(pg_engine, expire_on_commit=False)
    trade_id = f"RLT-{uuid.uuid4().hex[:8]}"

    async with sm() as session:
        trade = await append_real_trade(session, {
            "trade_id": trade_id,
            "batch_id": f"BATCH-{uuid.uuid4().hex[:6]}",
            "symbol": "INFY",
            "side": TradeActionType.BUY,
            "quantity": 25,
            "execution_price": 1500.0,
            "gross_amount": 37500.0,
            "stt_charges": 0.0,
            "brokerage_charges": 20.0,
            "net_amount": 37520.0,
            "executed_at": datetime.now(timezone.utc),
        })
        await session.commit()

    # Attempt UPDATE -> Trigger MUST raise exception
    async with sm() as session:
        with pytest.raises((DBAPIError, Exception)) as exc_info:
            await session.execute(
                text(f"UPDATE real_trade_log SET quantity = 100 WHERE trade_id = '{trade_id}'")
            )
            await session.commit()
        assert "append-only" in str(exc_info.value).lower()
        await session.rollback()

    # Attempt DELETE -> Trigger MUST raise exception
    async with sm() as session:
        with pytest.raises((DBAPIError, Exception)) as exc_info:
            await session.execute(
                text(f"DELETE FROM real_trade_log WHERE trade_id = '{trade_id}'")
            )
            await session.commit()
        assert "append-only" in str(exc_info.value).lower()
        await session.rollback()


async def test_supabase_append_only_trigger_paper_order_journal(pg_engine):
    """Verify BEFORE UPDATE OR DELETE -> RAISE EXCEPTION on paper_order_journal in Supabase."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sm = async_sessionmaker(pg_engine, expire_on_commit=False)
    order_id = f"POJ-{uuid.uuid4().hex[:8]}"

    async with sm() as session:
        order = await append_paper_order(session, {
            "paper_order_id": order_id,
            "symbol": "TCS",
            "side": TradeActionType.BUY,
            "quantity": 10,
            "price": 3500.0,
            "stop_loss": 3400.0,
            "order_timing_status": OrderTimingStatus.FILLED_AT_CLOSE,
            "risk_pct_at_entry": 0.008,
            "post_trade_weight_pct": 0.15,
        })
        await session.commit()

    # Attempt UPDATE -> Trigger MUST raise exception
    async with sm() as session:
        with pytest.raises((DBAPIError, Exception)) as exc_info:
            await session.execute(
                text(f"UPDATE paper_order_journal SET quantity = 50 WHERE paper_order_id = '{order_id}'")
            )
            await session.commit()
        assert "append-only" in str(exc_info.value).lower()
        await session.rollback()

    # Attempt DELETE -> Trigger MUST raise exception
    async with sm() as session:
        with pytest.raises((DBAPIError, Exception)) as exc_info:
            await session.execute(
                text(f"DELETE FROM paper_order_journal WHERE paper_order_id = '{order_id}'")
            )
            await session.commit()
        assert "append-only" in str(exc_info.value).lower()
        await session.rollback()


async def test_supabase_check_constraint_rejects_negative_cash(pg_engine):
    """Verify CHECK (liquid_cash >= 0) constraint in Supabase rejects negative cash."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sm = async_sessionmaker(pg_engine, expire_on_commit=False)
    p_id = f"test_neg_cash_{uuid.uuid4().hex[:8]}"

    async with sm() as session:
        with pytest.raises((IntegrityError, DBAPIError)) as exc_info:
            await session.execute(
                text(
                    f"INSERT INTO cash_and_tax_state (portfolio_id, liquid_cash, stcg_tax_reserve, total_equity, last_synced_at) "
                    f"VALUES ('{p_id}', -500.0, 0.0, -500.0, NOW())"
                )
            )
            await session.commit()
        assert "chk_cash_liquid_cash_non_negative" in str(exc_info.value).lower() or "check" in str(exc_info.value).lower()
        await session.rollback()


async def test_supabase_check_constraint_rejects_negative_quantity(pg_engine):
    """Verify CHECK (quantity >= 0) constraint in Supabase rejects negative holdings."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    sm = async_sessionmaker(pg_engine, expire_on_commit=False)
    sym = f"NEG_{uuid.uuid4().hex[:4].upper()}"

    async with sm() as session:
        with pytest.raises((IntegrityError, DBAPIError)) as exc_info:
            await session.execute(
                text(
                    f"INSERT INTO current_holdings (symbol, quantity, average_price, current_price, hard_stop_price, sector, last_updated) "
                    f"VALUES ('{sym}', -15, 100.0, 100.0, 90.0, 'IT', NOW())"
                )
            )
            await session.commit()
        assert "chk_current_holdings_quantity_non_negative" in str(exc_info.value).lower() or "check" in str(exc_info.value).lower()
        await session.rollback()
