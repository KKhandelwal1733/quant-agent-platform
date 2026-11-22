"""
Postgres DDL for append-only triggers on immutable ledger tables.

The triggers prevent UPDATE and DELETE on historical rows, enforcing the
append-only contract for real_trade_log and paper_order_journal.
"""

from __future__ import annotations

from typing import List
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


def get_real_trade_log_trigger_statements() -> List[str]:
    """Return individual DDL statements for real_trade_log immutability."""
    return [
        """CREATE OR REPLACE FUNCTION fn_prevent_real_trade_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'real_trade_log is append-only: UPDATE and DELETE are forbidden';
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;""",
        "DROP TRIGGER IF EXISTS trg_real_trade_log_immutable ON real_trade_log;",
        """CREATE TRIGGER trg_real_trade_log_immutable
    BEFORE UPDATE OR DELETE ON real_trade_log
    FOR EACH ROW
    EXECUTE FUNCTION fn_prevent_real_trade_log_mutation();""",
    ]


def get_paper_order_journal_trigger_statements() -> List[str]:
    """Return individual DDL statements for paper_order_journal immutability."""
    return [
        """CREATE OR REPLACE FUNCTION fn_prevent_paper_order_journal_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'paper_order_journal is append-only: UPDATE and DELETE are forbidden';
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;""",
        "DROP TRIGGER IF EXISTS trg_paper_order_journal_immutable ON paper_order_journal;",
        """CREATE TRIGGER trg_paper_order_journal_immutable
    BEFORE UPDATE OR DELETE ON paper_order_journal
    FOR EACH ROW
    EXECUTE FUNCTION fn_prevent_paper_order_journal_mutation();""",
    ]


def get_real_trade_log_trigger_ddl() -> str:
    """Return CREATE FUNCTION + CREATE TRIGGER DDL for real_trade_log as combined string."""
    return "\n\n".join(get_real_trade_log_trigger_statements())


def get_paper_order_journal_trigger_ddl() -> str:
    """Return CREATE FUNCTION + CREATE TRIGGER DDL for paper_order_journal as combined string."""
    return "\n\n".join(get_paper_order_journal_trigger_statements())


async def install_triggers(engine: AsyncEngine) -> None:
    """Execute the append-only trigger DDL against *engine*, statement by statement."""
    async with engine.begin() as conn:
        for stmt in get_real_trade_log_trigger_statements():
            await conn.execute(text(stmt))
        for stmt in get_paper_order_journal_trigger_statements():
            await conn.execute(text(stmt))
