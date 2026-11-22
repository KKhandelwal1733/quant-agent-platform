"""
ACID repository functions for the quant-agent-platform ledger.

Every mutating public function uses ``async with session.begin():`` to
guarantee atomicity.  Read-only helpers run inside the caller's session.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.models.db_models import (
    ActiveGttOrder,
    AuditRun,
    BatchStatus,
    CashAndTaxState,
    CurrentHolding,
    GttOrderStatus,
    HitlPendingBatch,
    MissedOpportunityRegister,
    OrderTimingStatus,
    PaperCashState,
    PaperHolding,
    PaperOrderJournal,
    RealTradeLog,
    StrategyRule,
    TradeQualityAudit,
    WatchlistSymbol,
)

# ---------------------------------------------------------------------------
# 1. Cash state
# ---------------------------------------------------------------------------


async def get_cash_state(
    session: AsyncSession, portfolio_id: str = "default"
) -> CashAndTaxState | None:
    """Return the ``CashAndTaxState`` row for *portfolio_id*, or *None*."""
    stmt = select(CashAndTaxState).where(
        CashAndTaxState.portfolio_id == portfolio_id
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


# ---------------------------------------------------------------------------
# 2. Update cash balance (SELECT … FOR UPDATE)
# ---------------------------------------------------------------------------


async def update_cash_balance(
    session: AsyncSession, portfolio_id: str, delta: float
) -> CashAndTaxState:
    """
    Atomically adjust ``liquid_cash`` by *delta*.

    Uses ``SELECT … FOR UPDATE`` to serialise concurrent callers.
    Raises ``ValueError`` if the resulting balance would be negative.
    """
    async with session.begin_nested():
        stmt = (
            select(CashAndTaxState)
            .where(CashAndTaxState.portfolio_id == portfolio_id)
            .with_for_update()
        )
        result = await session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            raise ValueError(f"No cash state found for portfolio '{portfolio_id}'")

        new_balance = float(row.liquid_cash) + float(delta)
        if new_balance < 0:
            raise ValueError(
                f"Insufficient cash: current={row.liquid_cash}, delta={delta}, "
                f"would result in {new_balance}"
            )
        row.liquid_cash = new_balance
        row.last_synced_at = datetime.now(timezone.utc)
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 3. Holdings
# ---------------------------------------------------------------------------

_HOLDING_MODEL = {
    "real": CurrentHolding,
    "paper": PaperHolding,
}


def _holding_cls(account_type: str):
    try:
        return _HOLDING_MODEL[account_type]
    except KeyError:
        raise ValueError(f"account_type must be 'real' or 'paper', got '{account_type}'")


async def get_holdings(
    session: AsyncSession, account_type: str = "real"
) -> Sequence[CurrentHolding | PaperHolding]:
    """Return all holdings for *account_type* ('real' or 'paper')."""
    cls = _holding_cls(account_type)
    result = await session.execute(select(cls))
    return result.scalars().all()


# ---------------------------------------------------------------------------
# 4. Upsert holding (merge by symbol)
# ---------------------------------------------------------------------------


async def upsert_holding(
    session: AsyncSession, data: dict, account_type: str = "real"
) -> CurrentHolding | PaperHolding:
    """Insert or update a holding row, merging by ``symbol``."""
    cls = _holding_cls(account_type)
    symbol = data["symbol"]

    async with session.begin_nested():
        stmt = select(cls).where(cls.symbol == symbol)
        result = await session.execute(stmt)
        row = result.scalar_one_or_none()

        if row is None:
            row = cls(**data)
            session.add(row)
        else:
            for key, value in data.items():
                if key != "id":
                    setattr(row, key, value)
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 5. Remove holding
# ---------------------------------------------------------------------------


async def remove_holding(
    session: AsyncSession, symbol: str, account_type: str = "real"
) -> None:
    """Delete the holding row for *symbol*."""
    cls = _holding_cls(account_type)
    async with session.begin_nested():
        stmt = delete(cls).where(cls.symbol == symbol)
        await session.execute(stmt)


# ---------------------------------------------------------------------------
# 6. Append real trade (INSERT only)
# ---------------------------------------------------------------------------


async def append_real_trade(session: AsyncSession, trade_data: dict) -> RealTradeLog:
    """Append a row to ``real_trade_log``.  INSERT only — never update."""
    async with session.begin_nested():
        row = RealTradeLog(**trade_data)
        session.add(row)
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 7. Append paper order (INSERT only)
# ---------------------------------------------------------------------------


async def append_paper_order(
    session: AsyncSession, order_data: dict
) -> PaperOrderJournal:
    """Append a row to ``paper_order_journal``.  INSERT only."""
    async with session.begin_nested():
        row = PaperOrderJournal(**order_data)
        session.add(row)
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 8. Queued paper orders
# ---------------------------------------------------------------------------


async def get_queued_paper_orders(
    session: AsyncSession,
) -> Sequence[PaperOrderJournal]:
    """Return all paper orders with ``order_timing_status = QUEUED_NEXT_OPEN``."""
    stmt = select(PaperOrderJournal).where(
        PaperOrderJournal.order_timing_status == OrderTimingStatus.QUEUED_NEXT_OPEN
    )
    result = await session.execute(stmt)
    return result.scalars().all()


# ---------------------------------------------------------------------------
# 9. Settle queued orders
# ---------------------------------------------------------------------------


async def settle_queued_orders(
    session: AsyncSession, open_prices: dict[str, float]
) -> list[PaperOrderJournal]:
    """
    Settle every QUEUED_NEXT_OPEN paper order at the market open price.

    For each order:
      1. Set ``price`` to the open price and status to FILLED_AT_CLOSE.
      2. Update (or create) the matching ``PaperHolding``.
      3. Deduct/credit the ``PaperCashState``.

    Returns the list of settled order rows.
    """
    settled: list[PaperOrderJournal] = []

    async with session.begin_nested():
        queued = await get_queued_paper_orders(session)
        for order in queued:
            symbol = order.symbol
            if symbol not in open_prices:
                continue  # skip if no price available

            fill_price = open_prices[symbol]
            order.price = fill_price
            order.order_timing_status = OrderTimingStatus.FILLED_AT_CLOSE

            # --- update paper holding ---
            stmt = select(PaperHolding).where(PaperHolding.symbol == symbol)
            res = await session.execute(stmt)
            holding = res.scalar_one_or_none()

            qty = int(order.quantity)
            cost = float(fill_price) * qty
            side = order.side.value if hasattr(order.side, "value") else str(order.side)

            if side == "BUY":
                if holding is None:
                    holding = PaperHolding(
                        symbol=symbol,
                        quantity=qty,
                        average_price=fill_price,
                        current_price=fill_price,
                        hard_stop_price=float(order.stop_loss),
                        sector="UNKNOWN",
                    )
                    session.add(holding)
                else:
                    old_cost = float(holding.average_price) * int(holding.quantity)
                    new_qty = int(holding.quantity) + qty
                    new_avg = (old_cost + cost) / new_qty
                    holding.quantity = new_qty
                    holding.average_price = new_avg
                    holding.current_price = fill_price

                # debit paper cash
                cash_stmt = select(PaperCashState).with_for_update()
                cash_res = await session.execute(cash_stmt)
                pcash = cash_res.scalar_one_or_none()
                if pcash is not None:
                    new_cash = float(pcash.available_cash) - cost
                    if new_cash < 0:
                        raise ValueError("Insufficient paper cash for BUY settle")
                    pcash.available_cash = new_cash

            elif side == "SELL":
                if holding is None or int(holding.quantity) < qty:
                    raise ValueError(
                        f"Cannot sell {qty} of {symbol}: insufficient paper holding"
                    )
                holding.quantity = int(holding.quantity) - qty
                holding.current_price = fill_price
                if int(holding.quantity) == 0:
                    await session.delete(holding)

                # credit paper cash
                cash_stmt = select(PaperCashState).with_for_update()
                cash_res = await session.execute(cash_stmt)
                pcash = cash_res.scalar_one_or_none()
                if pcash is not None:
                    pcash.available_cash = float(pcash.available_cash) + cost

            settled.append(order)

        await session.flush()
    return settled


# ---------------------------------------------------------------------------
# 10. GTT orders
# ---------------------------------------------------------------------------


async def get_active_gtts(session: AsyncSession) -> Sequence[ActiveGttOrder]:
    """Return all GTT orders with status = ACTIVE."""
    stmt = select(ActiveGttOrder).where(
        ActiveGttOrder.status == GttOrderStatus.ACTIVE
    )
    result = await session.execute(stmt)
    return result.scalars().all()


async def upsert_gtt(session: AsyncSession, data: dict) -> ActiveGttOrder:
    """Insert or update a GTT order, keyed by ``order_id``."""
    async with session.begin_nested():
        order_id = data["order_id"]
        stmt = select(ActiveGttOrder).where(ActiveGttOrder.order_id == order_id)
        result = await session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is None:
            row = ActiveGttOrder(**data)
            session.add(row)
        else:
            for k, v in data.items():
                if k != "id":
                    setattr(row, k, v)
        await session.flush()
    return row


async def cancel_gtt(session: AsyncSession, order_id: str) -> ActiveGttOrder:
    """Mark a GTT order as CANCELLED."""
    async with session.begin_nested():
        stmt = select(ActiveGttOrder).where(ActiveGttOrder.order_id == order_id)
        result = await session.execute(stmt)
        row = result.scalar_one()
        row.status = GttOrderStatus.CANCELLED
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 11. HITL pending batches (15-min TTL, idempotent commit)
# ---------------------------------------------------------------------------

_BATCH_TTL = timedelta(minutes=15)


async def create_pending_batch(
    session: AsyncSession, batch_data: dict
) -> HitlPendingBatch:
    """Create a new HITL pending batch."""
    async with session.begin_nested():
        row = HitlPendingBatch(**batch_data)
        session.add(row)
        await session.flush()
    return row


async def get_pending_batch(
    session: AsyncSession, batch_id: str
) -> HitlPendingBatch | None:
    """Return the batch with *batch_id*, or *None*."""
    stmt = select(HitlPendingBatch).where(HitlPendingBatch.batch_id == batch_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def commit_batch(
    session: AsyncSession, batch_id: str, hitl_token: str
) -> HitlPendingBatch:
    """
    Commit a pending batch.

    * Raises ``ValueError`` if the batch has expired (> 15 min old).
    * Idempotent: a second call with the same *batch_id* that is already
      COMMITTED is a no-op.
    """
    async with session.begin_nested():
        stmt = select(HitlPendingBatch).where(HitlPendingBatch.batch_id == batch_id)
        result = await session.execute(stmt)
        row = result.scalar_one()

        # Idempotent: already committed → no-op
        if row.status == BatchStatus.COMMITTED:
            return row

        # TTL check
        now = datetime.now(timezone.utc)
        created = row.created_at
        # Ensure created is tz-aware for comparison
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        elapsed = now - created
        if elapsed > _BATCH_TTL:
            row.status = BatchStatus.REJECTED
            row.resolved_at = now
            await session.flush()
            raise ValueError(
                f"Batch {batch_id} expired: created {elapsed} ago (TTL={_BATCH_TTL})"
            )

        row.status = BatchStatus.COMMITTED
        row.hitl_token = hitl_token
        row.resolved_at = now
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 12. Portfolio snapshot
# ---------------------------------------------------------------------------


async def get_portfolio_snapshot(
    session: AsyncSession, account_type: str = "real"
) -> dict:
    """
    Return a combined snapshot: holdings + cash + active GTTs.

    Parameters
    ----------
    account_type : 'real' | 'paper'
    """
    holdings = await get_holdings(session, account_type)

    if account_type == "real":
        cash_row = await get_cash_state(session)
    else:
        stmt = select(PaperCashState)
        result = await session.execute(stmt)
        cash_row = result.scalar_one_or_none()

    gtts = await get_active_gtts(session)

    return {
        "holdings": holdings,
        "cash": cash_row,
        "active_gtts": gtts,
    }


# ---------------------------------------------------------------------------
# 13. Watchlist
# ---------------------------------------------------------------------------


async def get_watchlist(session: AsyncSession) -> Sequence[WatchlistSymbol]:
    """Return all watchlist symbols."""
    result = await session.execute(select(WatchlistSymbol))
    return result.scalars().all()


async def add_to_watchlist(
    session: AsyncSession, data: dict
) -> WatchlistSymbol:
    """Add a symbol to the watchlist."""
    async with session.begin_nested():
        row = WatchlistSymbol(**data)
        session.add(row)
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 14. Strategy rules
# ---------------------------------------------------------------------------


async def get_strategy_rules(session: AsyncSession) -> Sequence[StrategyRule]:
    """Return all active strategy rules."""
    stmt = select(StrategyRule).where(StrategyRule.is_active.is_(True))
    result = await session.execute(stmt)
    return result.scalars().all()


# ---------------------------------------------------------------------------
# 15. Audit & quality scoring
# ---------------------------------------------------------------------------


async def record_audit_run(session: AsyncSession, data: dict) -> AuditRun:
    """Insert or update the audit run for a given run_date (idempotent)."""
    async with session.begin_nested():
        stmt = select(AuditRun).where(AuditRun.audit_date == data["audit_date"])
        row = (await session.execute(stmt)).scalar_one_or_none()
        if row is None:
            row = AuditRun(**data)
            session.add(row)
        else:
            for key, value in data.items():
                if key not in {"id"}:
                    setattr(row, key, value)
        await session.flush()
    return row


async def record_quality_scores(
    session: AsyncSession, scores: list[dict]
) -> list[TradeQualityAudit]:
    """Bulk-insert trade quality audit rows."""
    rows: list[TradeQualityAudit] = []
    async with session.begin_nested():
        for s in scores:
            row = TradeQualityAudit(**s)
            session.add(row)
            rows.append(row)
        await session.flush()
    return rows


async def record_missed_opportunities(
    session: AsyncSession, opps: list[dict]
) -> list[MissedOpportunityRegister]:
    """Bulk-insert missed opportunity records."""
    rows: list[MissedOpportunityRegister] = []
    async with session.begin_nested():
        for o in opps:
            row = MissedOpportunityRegister(**o)
            session.add(row)
            rows.append(row)
        await session.flush()
    return rows


# ---------------------------------------------------------------------------
# 16. Recent trades
# ---------------------------------------------------------------------------


async def get_recent_trades(
    session: AsyncSession, account_type: str = "real", limit: int = 20
) -> Sequence[RealTradeLog | PaperOrderJournal]:
    """
    Return the most recent trades for *account_type*.
    """
    if account_type == "real":
        stmt = (
            select(RealTradeLog)
            .order_by(RealTradeLog.executed_at.desc())
            .limit(limit)
        )
    elif account_type == "paper":
        stmt = (
            select(PaperOrderJournal)
            .order_by(PaperOrderJournal.logged_at.desc())
            .limit(limit)
        )
    else:
        raise ValueError(f"account_type must be 'real' or 'paper', got '{account_type}'")

    result = await session.execute(stmt)
    return result.scalars().all()


# ---------------------------------------------------------------------------
# 17. Cash and tax state (combined)
# ---------------------------------------------------------------------------


async def get_cash_and_tax_state(
    session: AsyncSession, portfolio_id: str = "default"
) -> dict | None:
    """Return cash + tax reserve as a dict, or *None*."""
    row = await get_cash_state(session, portfolio_id)
    if row is None:
        return None
    return {
        "portfolio_id": row.portfolio_id,
        "liquid_cash": float(row.liquid_cash),
        "stcg_tax_reserve": float(row.stcg_tax_reserve),
        "total_equity": float(row.total_equity),
        "last_synced_at": row.last_synced_at,
    }
