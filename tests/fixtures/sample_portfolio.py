"""
Synthetic sample portfolio fixtures for unit and integration testing.
Used STRICTLY by pytest against TEST_DATABASE_URL or in-memory tests.
Production systems boot against empty databases into ONBOARDING_REQUIRED mode.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List
from sqlalchemy import select

from contracts.models.db_models import (
    Base,
    CashAndTaxState,
    PaperCashState,
    StrategyRule,
    WatchlistSymbol,
)
from ledger_db.engine import create_engine
from ledger_db import repositories as repo

SAMPLE_LIVE_HOLDINGS: List[Dict[str, Any]] = [
    {"symbol": "SBIN", "quantity": 16, "average_price": 1065.0, "current_price": 1065.0, "hard_stop_price": 1038.0, "sector": "Financial Services / PSU Banks", "target_price": 1110.0},
    {"symbol": "ADANIENT", "quantity": 9, "average_price": 2750.0, "current_price": 2750.0, "hard_stop_price": 2625.0, "sector": "Metals & Mining / Diversified", "target_price": 3000.0},
    {"symbol": "KFINTECH", "quantity": 13, "average_price": 950.0, "current_price": 950.0, "hard_stop_price": 895.0, "sector": "Financial Services / Capital Markets", "target_price": 1050.0},
    {"symbol": "SILVERBEES", "quantity": 49, "average_price": 162.50, "current_price": 162.50, "hard_stop_price": 154.0, "sector": "Commodities / Silver ETF", "target_price": 180.0},
    {"symbol": "NSDL", "quantity": 9, "average_price": 777.70, "current_price": 820.0, "hard_stop_price": 780.0, "sector": "Financial Services / Market Intermediary", "target_price": 900.0},
    {"symbol": "EVINDIA", "quantity": 171, "average_price": 21.0, "current_price": 21.0, "hard_stop_price": 19.50, "sector": "Thematic / Electric Vehicles ETF", "target_price": 25.0},
    {"symbol": "GOLDBEES", "quantity": 45, "average_price": 109.10, "current_price": 109.10, "hard_stop_price": 103.0, "sector": "Commodities / Gold ETF", "target_price": 125.0},
    {"symbol": "ITC", "quantity": 12, "average_price": 281.50, "current_price": 281.50, "hard_stop_price": 267.0, "sector": "FMCG / Cigarettes & Tobacco", "target_price": 292.0},
    {"symbol": "INFY", "quantity": 3, "average_price": 1850.0, "current_price": 1850.0, "hard_stop_price": 1108.0, "sector": "IT / Software Services", "target_price": 2000.0},
    {"symbol": "ONGC", "quantity": 10, "average_price": 230.0, "current_price": 230.0, "hard_stop_price": 218.0, "sector": "Oil & Gas / Exploration & Production", "target_price": 260.0},
    {"symbol": "NTPC", "quantity": 6, "average_price": 380.0, "current_price": 380.0, "hard_stop_price": 308.0, "sector": "Power / Generation & Utilities", "target_price": 420.0},
    {"symbol": "RELIANCE", "quantity": 1, "average_price": 2900.0, "current_price": 2900.0, "hard_stop_price": 1318.0, "sector": "Oil & Gas / Petrochemicals & Telecom", "target_price": 3200.0},
    {"symbol": "MARICO", "quantity": 5, "average_price": 917.0, "current_price": 917.0, "hard_stop_price": 883.0, "sector": "FMCG / Personal Products", "target_price": 1000.0},
]

SAMPLE_ACTIVE_GTTS: List[Dict[str, Any]] = [
    {"order_id": "GTT-ADANIENT-01", "symbol": "ADANIENT", "trigger_price": 2823.0, "limit_price": 2820.0, "quantity": 1, "order_type": "SELL", "status": "ACTIVE", "notes": "Target profit book 1 share"},
    {"order_id": "GTT-MARICO-01", "symbol": "MARICO", "trigger_price": 883.0, "limit_price": 880.0, "quantity": 5, "order_type": "SELL", "status": "ACTIVE", "notes": "Protective stop-loss 5 shares"},
    {"order_id": "GTT-RELIANCE-01", "symbol": "RELIANCE", "trigger_price": 1300.0, "limit_price": 1300.0, "quantity": 1, "order_type": "BUY", "status": "CANCELLED", "notes": "Old cancelled limit"},
]

SAMPLE_WATCHLIST: List[str] = ["HCLTECH", "BEL", "HINDALCO", "TATACONSUM"]

SAMPLE_STRATEGY_RULES: List[Dict[str, Any]] = [
    {"rule_code": "v1.0", "version": "v1.0", "rule_name": "Trend Filter", "rule_description": "Price must be above 200-DMA regime and aligned with moving averages", "parameters": {}, "is_active": True},
    {"rule_code": "v1.1", "version": "v1.1", "rule_name": "Volume Threshold", "rule_description": "Breakout day volume must exceed 1.5x 20-DMA volume average", "parameters": {}, "is_active": True},
    {"rule_code": "v1.2", "version": "v1.2", "rule_name": "Risk Gate", "rule_description": "Max 1% equity risk, max 25% single-stock weight, min 1.8R, min +0.50R net EV", "parameters": {}, "is_active": True},
    {"rule_code": "v1.3", "version": "v1.3", "rule_name": "Trailing Stop", "rule_description": "Dynamic 2.0x ATR14 trailing stop dynamics", "parameters": {}, "is_active": True},
]

SAMPLE_CASH_STATE: Dict[str, Any] = {"liquid_cash": 2603.0, "stcg_tax_reserve": 0.0, "total_equity": 2603.0}
SAMPLE_PAPER_CASH: Dict[str, Any] = {"available_cash": 100000.0, "total_paper_equity": 100000.0}
SAMPLE_ACCRUED_DIVIDENDS: Dict[str, float] = {"ONGC": 80.0}


async def seed_sample_portfolio(url: str | None = None) -> dict[str, int]:
    """Seed test database with sample portfolio for integration test execution only."""
    engine, factory = create_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with factory() as session:
        for h in SAMPLE_LIVE_HOLDINGS:
            await repo.upsert_holding(session, copy.deepcopy(h))
        for g in SAMPLE_ACTIVE_GTTS:
            await repo.upsert_gtt(session, copy.deepcopy(g))
        for sym in SAMPLE_WATCHLIST:
            row = (await session.execute(select(WatchlistSymbol).where(WatchlistSymbol.symbol == sym))).scalar_one_or_none()
            if row is None:
                session.add(WatchlistSymbol(symbol=sym, sector="GENERAL", is_active=True))
        cash = (await session.execute(select(CashAndTaxState).where(CashAndTaxState.portfolio_id == "default"))).scalar_one_or_none()
        if cash is None:
            session.add(CashAndTaxState(portfolio_id="default", liquid_cash=2603.00, stcg_tax_reserve=0.0, total_equity=2603.00))
        else:
            cash.liquid_cash = 2603.00
            cash.stcg_tax_reserve = 0.0
        paper_cash = (await session.execute(select(PaperCashState).where(PaperCashState.portfolio_id == "paper_default"))).scalar_one_or_none()
        if paper_cash is None:
            session.add(PaperCashState(portfolio_id="paper_default", available_cash=100000.00, total_paper_equity=100000.00))
        else:
            paper_cash.available_cash = 100000.00
            paper_cash.total_paper_equity = 100000.00
        for r in SAMPLE_STRATEGY_RULES:
            rule = (await session.execute(select(StrategyRule).where(
                StrategyRule.rule_code == r["rule_code"], StrategyRule.version == r["version"]
            ))).scalar_one_or_none()
            if rule is None:
                session.add(StrategyRule(
                    rule_code=r["rule_code"], version=r["version"], rule_name=r["rule_name"],
                    rule_description=r["rule_description"], parameters={}, is_active=True,
                ))
        await session.commit()
    await engine.dispose()
    return {"holdings": len(SAMPLE_LIVE_HOLDINGS), "gtts": len(SAMPLE_ACTIVE_GTTS), "rules": len(SAMPLE_STRATEGY_RULES)}
