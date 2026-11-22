"""
Postgres DDL for CHECK constraints ensuring non-negative balances and quantities.
"""

from __future__ import annotations

from typing import List, Tuple
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

# (table_name, constraint_name, check_expression)
CONSTRAINTS: List[Tuple[str, str, str]] = [
    ("current_holdings", "chk_current_holdings_quantity_non_negative", "quantity >= 0"),
    ("current_holdings", "chk_current_holdings_average_price_non_negative", "average_price >= 0"),
    ("paper_holdings", "chk_paper_holdings_quantity_non_negative", "quantity >= 0"),
    ("paper_holdings", "chk_paper_holdings_average_price_non_negative", "average_price >= 0"),
    ("cash_and_tax_state", "chk_cash_liquid_cash_non_negative", "liquid_cash >= 0"),
    ("cash_and_tax_state", "chk_cash_stcg_tax_reserve_non_negative", "stcg_tax_reserve >= 0"),
    ("paper_cash_state", "chk_paper_cash_available_non_negative", "available_cash >= 0"),
    ("real_trade_log", "chk_real_trade_quantity_non_negative", "quantity >= 0"),
    ("real_trade_log", "chk_real_trade_execution_price_non_negative", "execution_price >= 0"),
    ("paper_order_journal", "chk_paper_order_quantity_non_negative", "quantity >= 0"),
    ("paper_order_journal", "chk_paper_order_price_non_negative", "price >= 0"),
    ("active_gtt_orders", "chk_gtt_quantity_non_negative", "quantity >= 0"),
    ("active_gtt_orders", "chk_gtt_trigger_price_non_negative", "trigger_price >= 0"),
]


def get_check_constraints_ddl() -> list[str]:
    """
    Return a list of idempotent ALTER TABLE … ADD CONSTRAINT strings.
    """
    ddl_list = []
    for table, conname, expr in CONSTRAINTS:
        ddl = f"""DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = '{conname}'
    ) THEN
        ALTER TABLE {table} ADD CONSTRAINT {conname} CHECK ({expr});
    END IF;
END $$;"""
        ddl_list.append(ddl)
    return ddl_list


async def install_constraints(engine: AsyncEngine) -> None:
    """Execute all CHECK constraint DDL against *engine* idempotently."""
    async with engine.begin() as conn:
        for ddl in get_check_constraints_ddl():
            await conn.execute(text(ddl))
