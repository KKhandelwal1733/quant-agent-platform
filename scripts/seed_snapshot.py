"""Idempotent Day-0 baseline seed for Supabase Postgres."""

from __future__ import annotations

import asyncio
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "packages" / "contracts" / "src"), str(ROOT / "packages" / "ledger_db" / "src")]

from contracts.models.db_models import (
    Base,
    CashAndTaxState,
    PaperCashState,
    StrategyRule,
    WatchlistSymbol,
)
from ledger_db.engine import create_engine
from ledger_db import repositories as repo
from sqlalchemy import select


LIVE_HOLDINGS = [
    ("SBIN", 16, 1065.0, 1065.0, 1038.0, "Financial Services / PSU Banks", 1110.0),
    ("ADANIENT", 9, 2750.0, 2750.0, 2625.0, "Metals & Mining / Diversified", 3000.0),
    ("KFINTECH", 13, 950.0, 950.0, 895.0, "Financial Services / Capital Markets", 1050.0),
    ("SILVERBEES", 49, 162.50, 162.50, 162.50, "Commodities / Silver ETF", 180.0),
    ("NSDL", 9, 777.70, 820.0, 780.0, "Financial Services / Market Intermediary", 900.0),
    ("EVINDIA", 171, 21.0, 21.0, 19.50, "Thematic / Electric Vehicles ETF", 25.0),
    ("GOLDBEES", 45, 109.10, 109.10, 109.10, "Commodities / Gold ETF", 125.0),
    ("ITC", 12, 281.50, 281.50, 281.50, "FMCG / Cigarettes & Tobacco", 292.0),
    ("INFY", 3, 1850.0, 1850.0, 1108.0, "IT / Software Services", 2000.0),
    ("ONGC", 10, 230.0, 230.0, 218.0, "Oil & Gas / Exploration & Production", 260.0),
    ("NTPC", 6, 380.0, 380.0, 308.0, "Power / Generation & Utilities", 420.0),
    ("RELIANCE", 1, 2900.0, 2900.0, 1318.0, "Oil & Gas / Petrochemicals & Telecom", 3200.0),
    ("MARICO", 5, 917.0, 917.0, 883.0, "FMCG / Personal Products", 1000.0),
]

GTTS = [
    ("GTT-ADANIENT-01", "ADANIENT", 2823.0, 2820.0, 1, "SELL", "ACTIVE", "Target profit book 1 share"),
    ("GTT-MARICO-01", "MARICO", 883.0, 880.0, 5, "SELL", "ACTIVE", "Protective stop-loss 5 shares"),
    ("GTT-RELIANCE-01", "RELIANCE", 1300.0, 1300.0, 1, "BUY", "CANCELLED", "Old cancelled limit"),
]

RULES = [
    ("v1.0", "Trend Filter", "Price must be above 200-DMA and aligned with moving averages"),
    ("v1.1", "Volume Threshold", "Breakout volume must exceed 1.5x 20-DMA volume average"),
    ("v1.2", "Risk Gate", "Max 1% risk, 25% weight, 1.8R, and +0.50R EV"),
    ("v1.3", "Trailing Stop", "Dynamic 2.0x ATR14 trailing stop"),
]


async def seed(url: str | None = None) -> dict[str, int]:
    engine, factory = create_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with factory() as session:
        for symbol, qty, avg, current, stop, sector, target in LIVE_HOLDINGS:
            await repo.upsert_holding(session, {
                "symbol": symbol, "quantity": qty, "average_price": avg,
                "current_price": current, "hard_stop_price": stop,
                "sector": sector, "target_price": target,
            })
        for order_id, symbol, trigger, limit, qty, side, status, notes in GTTS:
            await repo.upsert_gtt(session, {
                "order_id": order_id, "symbol": symbol, "trigger_price": trigger,
                "limit_price": limit, "quantity": qty, "order_type": side,
                "status": status, "notes": notes,
            })
        for symbol in ("HCLTECH", "BEL", "HINDALCO", "TATACONSUM"):
            row = (await session.execute(select(WatchlistSymbol).where(WatchlistSymbol.symbol == symbol))).scalar_one_or_none()
            if row is None:
                session.add(WatchlistSymbol(symbol=symbol, sector="GENERAL", is_active=True))
        cash = (await session.execute(select(CashAndTaxState).where(CashAndTaxState.portfolio_id == "default"))).scalar_one_or_none()
        if cash is None:
            cash = CashAndTaxState(portfolio_id="default", liquid_cash=2603.00, stcg_tax_reserve=0.0, total_equity=2603.00)
            session.add(cash)
        else:
            cash.liquid_cash = 2603.00
            cash.stcg_tax_reserve = 0.0
        paper_cash = (await session.execute(select(PaperCashState).where(PaperCashState.portfolio_id == "paper_default"))).scalar_one_or_none()
        if paper_cash is None:
            session.add(PaperCashState(portfolio_id="paper_default", available_cash=100000.00, total_paper_equity=100000.00))
        else:
            paper_cash.available_cash = 100000.00
            paper_cash.total_paper_equity = 100000.00
        for code, name, description in RULES:
            rule = (await session.execute(select(StrategyRule).where(
                StrategyRule.rule_code == code, StrategyRule.version == code
            ))).scalar_one_or_none()
            if rule is None:
                session.add(StrategyRule(
                    rule_code=code, version=code, rule_name=name,
                    rule_description=description, parameters={}, is_active=True,
                ))
        await session.commit()
    await engine.dispose()
    return {"holdings": len(LIVE_HOLDINGS), "gtts": len(GTTS), "rules": len(RULES)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        print({
            "holdings": len(LIVE_HOLDINGS),
            "gtts": len(GTTS),
            "watchlist": 4,
            "rules": len(RULES),
        })
        return
    try:
        result = asyncio.run(seed(
            os.environ.get("DIRECT_SESSION_URL")
            or os.environ.get("TEST_DATABASE_URL")
            or os.environ.get("DATABASE_URL")
        ))
        print(result)
    except Exception as exc:
        print(f"Seed failed: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
