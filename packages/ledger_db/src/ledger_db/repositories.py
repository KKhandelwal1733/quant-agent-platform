"""
ACID repository functions for the quant-agent-platform ledger.

Every mutating public function uses ``async with session.begin():`` to
guarantee atomicity.  Read-only helpers run inside the caller's session.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Sequence

from sqlalchemy import select, delete, extract, func
from sqlalchemy.ext.asyncio import AsyncSession

from contracts.models.db_models import (
    ActiveGttOrder,
    AuditRun,
    BatchStatus,
    CashAndTaxState,
    CurrentHolding,
    ExchangeHoliday,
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


async def get_paper_cash_state(
    session: AsyncSession, portfolio_id: str = "paper_default"
) -> PaperCashState | None:
    """Return the ``PaperCashState`` row for *portfolio_id*, or *None*."""
    stmt = select(PaperCashState).where(
        PaperCashState.portfolio_id == portfolio_id
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def upsert_cash_state(
    session: AsyncSession, data: dict
) -> CashAndTaxState:
    """Upsert the ``CashAndTaxState`` row for a portfolio."""
    pid = data.get("portfolio_id", "default")
    async with session.begin_nested():
        row = await get_cash_state(session, pid)
        now = datetime.now(timezone.utc)
        if row is None:
            row = CashAndTaxState(
                portfolio_id=pid,
                liquid_cash=float(data.get("liquid_cash", 0.0)),
                reserved_cash=float(data.get("reserved_cash", 0.0)),
                stcg_tax_reserve=float(data.get("stcg_tax_reserve", 0.0)),
                total_equity=float(data.get("total_equity", data.get("liquid_cash", 0.0))),
                last_synced_at=now,
            )
            session.add(row)
        else:
            row.liquid_cash = float(data.get("liquid_cash", row.liquid_cash))
            row.reserved_cash = float(data.get("reserved_cash", row.reserved_cash))
            row.stcg_tax_reserve = float(data.get("stcg_tax_reserve", row.stcg_tax_reserve))
            row.total_equity = float(data.get("total_equity", row.total_equity))
            row.last_synced_at = now
        await session.flush()
    return row


async def upsert_paper_cash_state(
    session: AsyncSession, data: dict
) -> PaperCashState:
    """Upsert the ``PaperCashState`` row for a paper portfolio."""
    pid = data.get("portfolio_id", "paper_default")
    async with session.begin_nested():
        row = await get_paper_cash_state(session, pid)
        now = datetime.now(timezone.utc)
        if row is None:
            row = PaperCashState(
                portfolio_id=pid,
                available_cash=float(data.get("available_cash", 100000.0)),
                reserved_cash=float(data.get("reserved_cash", 0.0)),
                total_paper_equity=float(data.get("total_paper_equity", data.get("available_cash", 100000.0))),
                last_synced_at=now,
            )
            session.add(row)
        else:
            row.available_cash = float(data.get("available_cash", row.available_cash))
            row.reserved_cash = float(data.get("reserved_cash", row.reserved_cash))
            row.total_paper_equity = float(data.get("total_paper_equity", row.total_paper_equity))
            row.last_synced_at = now
        await session.flush()
    return row


# ---------------------------------------------------------------------------
# 2. Update cash balance (SELECT … FOR UPDATE)
# ---------------------------------------------------------------------------


async def reserve_paper_cash(
    session: AsyncSession, portfolio_id: str, amount: float
) -> PaperCashState | None:
    """Reserve cash for a queued paper BUY order without deducting total equity."""
    async with session.begin_nested():
        stmt = (
            select(PaperCashState)
            .where(PaperCashState.portfolio_id == portfolio_id)
            .with_for_update()
        )
        res = await session.execute(stmt)
        row = res.scalar_one_or_none()
        if row is None:
            return None
        row.reserved_cash = max(0.0, float(row.reserved_cash) + float(amount))
        row.last_synced_at = datetime.now(timezone.utc)
        await session.flush()
    return row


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

            fill_price = float(open_prices[symbol])
            slip_bps = float(getattr(order, "slippage_bps", 0.0) or 0.0)
            qty = int(order.quantity)
            raw_cost = fill_price * qty
            slip_inr = round(raw_cost * (slip_bps / 10000.0), 2)
            order.price = fill_price
            order.slippage_inr = slip_inr
            order.order_timing_status = OrderTimingStatus.FILLED_AT_CLOSE

            # --- update paper holding ---
            stmt = select(PaperHolding).where(PaperHolding.symbol == symbol)
            res = await session.execute(stmt)
            holding = res.scalar_one_or_none()

            cost = raw_cost + slip_inr
            side = order.side.value if hasattr(order.side, "value") else str(order.side)

            if side == "BUY":
                effective_fill = fill_price + (slip_inr / qty) if qty > 0 else fill_price
                if holding is None:
                    holding = PaperHolding(
                        symbol=symbol,
                        quantity=qty,
                        average_price=effective_fill,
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

                # debit paper cash & release reserved_cash
                cash_stmt = select(PaperCashState).with_for_update()
                cash_res = await session.execute(cash_stmt)
                pcash = cash_res.scalar_one_or_none()
                if pcash is not None:
                    new_cash = float(pcash.available_cash) - cost
                    if new_cash < 0:
                        raise ValueError("Insufficient paper cash for BUY settle")
                    pcash.available_cash = new_cash
                    if hasattr(pcash, "reserved_cash"):
                        pcash.reserved_cash = max(0.0, float(pcash.reserved_cash) - cost)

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


async def upsert_strategy_rule(
    session: AsyncSession, data: dict
) -> StrategyRule:
    """Insert or update a strategy rule."""
    async with session.begin_nested():
        stmt = select(StrategyRule).where(
            StrategyRule.rule_code == data["rule_code"]
        )
        row = (await session.execute(stmt)).scalar_one_or_none()
        if row is None:
            row = StrategyRule(**data)
            session.add(row)
        else:
            for k, v in data.items():
                if k not in {"id"}:
                    setattr(row, k, v)
        await session.flush()
    return row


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
        "reserved_cash": float(getattr(row, "reserved_cash", 0.0)),
        "stcg_tax_reserve": float(row.stcg_tax_reserve),
        "total_equity": float(row.total_equity),
        "last_synced_at": row.last_synced_at,
    }


# ---------------------------------------------------------------------------
# 18. Exchange Holidays & Trading Calendar
# ---------------------------------------------------------------------------


async def is_market_closed(
    session: AsyncSession, exchange: str, target_date: date
) -> tuple[bool, str | None]:
    """
    Determine if the market is closed on *target_date*.
    Returns (is_closed: bool, reason: str | None).
    Special sessions (e.g. Muhurat) return (False, description) even if falling on weekends.
    Full closures return (True, description).
    Weekends (Sat/Sun) automatically return (True, 'Weekend Closure').
    """
    stmt = select(ExchangeHoliday).where(
        ExchangeHoliday.exchange == exchange.upper(),
        ExchangeHoliday.holiday_date == target_date,
    )
    result = await session.execute(stmt)
    holiday = result.scalar_one_or_none()

    if holiday is not None:
        session_type = holiday.session_type.value if hasattr(holiday.session_type, "value") else str(holiday.session_type)
        session_type = session_type.split(".")[-1].upper()
        if session_type == "SPECIAL_SESSION":
            return (False, f"Special Trading Session: {holiday.description}")
        return (True, holiday.description)

    if target_date.weekday() in (5, 6):
        return (True, "Weekend Closure (Saturday/Sunday)")

    return (False, None)


async def upsert_exchange_holidays(
    session: AsyncSession, records: list[dict]
) -> int:
    """
    Insert or update exchange holidays.
    If an existing record has is_user_override=True, auto-synced records
    will not overwrite it unless the new record also specifies is_user_override=True.
    """
    count = 0
    async with session.begin_nested():
        for r in records:
            ex = str(r.get("exchange", "NSE")).strip().upper()
            h_date = r["holiday_date"]
            if isinstance(h_date, str):
                h_date = datetime.strptime(h_date, "%Y-%m-%d").date()

            stmt = select(ExchangeHoliday).where(
                ExchangeHoliday.exchange == ex,
                ExchangeHoliday.holiday_date == h_date,
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()

            is_override = bool(r.get("is_user_override", False))
            s_val = r.get("session_type", "FULL_CLOSURE")
            if hasattr(s_val, "value"):
                session_type = str(s_val.value).upper()
            elif hasattr(s_val, "name"):
                session_type = str(s_val.name).upper()
            else:
                session_type = str(s_val).split(".")[-1].upper()
            description = str(r.get("description", "Exchange Holiday"))
            source_url = r.get("source_url")
            content_sha256 = r.get("content_sha256")
            now = datetime.now(timezone.utc)

            if existing is None:
                new_row = ExchangeHoliday(
                    exchange=ex,
                    holiday_date=h_date,
                    session_type=session_type,
                    description=description,
                    source_url=source_url,
                    content_sha256=content_sha256,
                    is_user_override=is_override,
                    updated_at=now,
                )
                session.add(new_row)
                count += 1
            else:
                # If existing is user override and incoming is auto-sync, preserve user override
                if existing.is_user_override and not is_override:
                    continue
                existing.session_type = session_type
                existing.description = description
                if source_url:
                    existing.source_url = source_url
                if content_sha256:
                    existing.content_sha256 = content_sha256
                existing.is_user_override = is_override
                existing.updated_at = now
                count += 1

        await session.flush()
    return count


async def list_exchange_holidays(
    session: AsyncSession, exchange: str = "NSE", year: int | None = None
) -> Sequence[ExchangeHoliday]:
    """List exchange holidays ordered chronologically, optionally filtered by year."""
    stmt = select(ExchangeHoliday).where(ExchangeHoliday.exchange == exchange.upper())
    if year is not None:
        stmt = stmt.where(extract("year", ExchangeHoliday.holiday_date) == year)
    stmt = stmt.order_by(ExchangeHoliday.holiday_date.asc())
    result = await session.execute(stmt)
    return result.scalars().all()


async def count_exchange_holidays(
    session: AsyncSession, exchange: str = "NSE", year: int | None = None
) -> int:
    """Return count of exchange holidays."""
    stmt = select(func.count(ExchangeHoliday.id)).where(ExchangeHoliday.exchange == exchange.upper())
    if year is not None:
        stmt = stmt.where(extract("year", ExchangeHoliday.holiday_date) == year)
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


# ---------------------------------------------------------------------------
# 19. Onboarding & Day-0 State Ingestion
# ---------------------------------------------------------------------------


async def get_portfolio_onboarding_status(session: AsyncSession) -> dict:
    """
    Check whether the platform has completed onboarding.
    Returns onboarding_complete: bool and relevant counts.
    """
    cash_row = await get_cash_state(session, "default")
    paper_cash_row = await get_paper_cash_state(session, "paper_default")
    holdings = await get_holdings(session)

    has_cash = cash_row is not None and float(cash_row.liquid_cash) > 0
    has_holdings = len(holdings) > 0
    has_paper_cash = paper_cash_row is not None

    is_complete = bool(has_cash or has_holdings or has_paper_cash)
    status = "INITIALIZED" if is_complete else "ONBOARDING_REQUIRED"

    return {
        "onboarding_complete": is_complete,
        "status": status,
        "holdings_count": len(holdings),
        "liquid_cash": float(cash_row.liquid_cash) if cash_row else 0.0,
        "paper_cash": float(paper_cash_row.available_cash) if paper_cash_row else 0.0,
    }


async def atomic_import_onboarding(
    session: AsyncSession, data: dict
) -> dict:
    """
    Atomically import and initialize a complete user-defined Day-0 portfolio.
    Persists holdings, GTTs, live cash, paper cash, watchlist, and strategy rules.
    """
    holdings_imported = 0
    gtts_imported = 0
    watchlist_imported = 0
    rules_imported = 0

    async with session.begin_nested():
        # 1. Live Holdings
        for h in data.get("holdings", []):
            sym = str(h.get("symbol", "")).strip().upper()
            if not sym:
                continue
            await upsert_holding(session, {
                "symbol": sym,
                "quantity": int(h.get("quantity", 0)),
                "average_price": float(h.get("average_price", 0.0)),
                "current_price": float(h.get("current_price", h.get("average_price", 0.0))),
                "hard_stop_price": float(h.get("hard_stop_price", 0.0)),
                "sector": str(h.get("sector", "GENERAL")),
                "target_price": float(h["target_price"]) if h.get("target_price") else None,
            })
            holdings_imported += 1

        # 2. GTT Orders
        for g in data.get("gtts", []):
            order_id = str(g.get("order_id", f"GTT-{g.get('symbol', 'GEN')}-01"))
            await upsert_gtt(session, {
                "order_id": order_id,
                "symbol": str(g.get("symbol", "")).strip().upper(),
                "trigger_price": float(g.get("trigger_price", 0.0)),
                "limit_price": float(g.get("limit_price", g.get("trigger_price", 0.0))),
                "quantity": int(g.get("quantity", 1)),
                "order_type": str(g.get("order_type", g.get("side", "SELL"))).upper(),
                "status": str(g.get("status", "ACTIVE")).upper(),
                "notes": g.get("notes", "User imported GTT"),
            })
            gtts_imported += 1

        # 3. Cash & Tax State
        cash_info = data.get("cash", {})
        liquid_cash = float(cash_info.get("liquid_cash", 0.0))
        stcg_tax_reserve = float(cash_info.get("stcg_tax_reserve", 0.0))
        total_equity = float(cash_info.get("total_equity", liquid_cash))
        await upsert_cash_state(session, {
            "portfolio_id": "default",
            "liquid_cash": liquid_cash,
            "stcg_tax_reserve": stcg_tax_reserve,
            "total_equity": total_equity,
        })

        # 4. Paper Cash State
        paper_info = data.get("paper_cash", {})
        paper_cash_val = float(paper_info.get("available_cash", data.get("starting_paper_capital", 100000.0)))
        await upsert_paper_cash_state(session, {
            "portfolio_id": "paper_default",
            "available_cash": paper_cash_val,
            "total_paper_equity": paper_cash_val,
        })

        # 5. Watchlist
        for sym in data.get("watchlist", []):
            clean_sym = str(sym).strip().upper()
            if clean_sym:
                await add_to_watchlist(session, {
                    "symbol": clean_sym,
                    "sector": "GENERAL",
                    "is_active": True,
                })
                watchlist_imported += 1

        # 6. Strategy Rules
        for r in data.get("strategy_rules", data.get("rules", [])):
            code = str(r.get("rule_code", "v1.0"))
            await upsert_strategy_rule(session, {
                "rule_code": code,
                "version": str(r.get("version", code)),
                "rule_name": str(r.get("rule_name", "Strategy Rule")),
                "rule_description": str(r.get("rule_description", "")),
                "parameters": r.get("parameters", {}),
                "is_active": bool(r.get("is_active", True)),
            })
            rules_imported += 1

        await session.flush()

    return {
        "status": "INITIALIZED",
        "onboarding_complete": True,
        "holdings_imported": holdings_imported,
        "gtts_imported": gtts_imported,
        "watchlist_imported": watchlist_imported,
        "rules_imported": rules_imported,
        "liquid_cash": liquid_cash,
        "paper_cash": paper_cash_val,
    }
