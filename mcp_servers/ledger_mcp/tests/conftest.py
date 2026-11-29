"""
Pytest fixtures and in-memory mock repositories for ledger_mcp tests.
"""

from __future__ import annotations

import inspect
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import pytest

# Ensure packages are importable
_test_dir = os.path.dirname(os.path.abspath(__file__))
_pkg_root = os.path.abspath(os.path.join(_test_dir, ".."))
_repo_root = os.path.abspath(os.path.join(_pkg_root, "..", ".."))
_contracts_src = os.path.join(_repo_root, "packages", "contracts", "src")
_ledger_db_src = os.path.join(_repo_root, "packages", "ledger_db", "src")
_mcp_servers = os.path.join(_repo_root, "mcp_servers")

for p in (_mcp_servers, _pkg_root, _repo_root, _contracts_src, _ledger_db_src):
    if p not in sys.path:
        sys.path.insert(0, p)

from contracts.models.db_models import (
    BatchStatus,
    OrderTimingStatus,
    GttOrderStatus,
    TradeActionType,
)


def pytest_configure(config):
    config.addinivalue_line("markers", "asyncio: mark test to run in asyncio event loop")


class SimpleHolding:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class InMemoryLedgerStore:
    """Complete in-memory store simulating ledger_db tables."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.real_holdings: Dict[str, dict] = {
            "TCS": {
                "symbol": "TCS",
                "quantity": 50,
                "average_price": 3500.0,
                "current_price": 3600.0,
                "hard_stop_price": 3300.0,
                "sector": "IT",
            },
            "INFY": {
                "symbol": "INFY",
                "quantity": 100,
                "average_price": 1500.0,
                "current_price": 1550.0,
                "hard_stop_price": 1400.0,
                "sector": "IT",
            },
        }
        self.paper_holdings: Dict[str, dict] = {}
        self.real_cash = {
            "portfolio_id": "default",
            "liquid_cash": 100000.0,
            "stcg_tax_reserve": 5000.0,
            "total_equity": 500000.0,
            "last_synced_at": datetime.now(timezone.utc),
        }
        self.paper_cash = {
            "portfolio_id": "paper_default",
            "available_cash": 1000000.0,
            "total_paper_equity": 1000000.0,
            "last_synced_at": datetime.now(timezone.utc),
        }
        self.active_gtts: Dict[str, dict] = {
            "GTT-1": {
                "order_id": "GTT-1",
                "symbol": "TCS",
                "trigger_price": 3300.0,
                "limit_price": 3280.0,
                "quantity": 50,
                "order_type": "SELL",
                "status": GttOrderStatus.ACTIVE,
                "created_at": datetime.now(timezone.utc),
            }
        }
        self.real_trades: List[dict] = []
        self.paper_orders: List[dict] = []
        self.pending_batches: Dict[str, dict] = {}
        self.watchlist: List[dict] = [
            {"symbol": "RELIANCE", "sector": "ENERGY", "is_active": True},
            {"symbol": "HDFCBANK", "sector": "FINANCE", "is_active": True},
        ]
        self.strategy_rules: List[dict] = [
            {"rule_code": "MAX_RISK_PER_TRADE", "version": "v1.0", "parameters": {"max_pct": 0.01}, "is_active": True},
            {"rule_code": "MAX_SECTOR_EXPOSURE", "version": "v1.0", "parameters": {"max_pct": 0.30}, "is_active": True},
        ]
        self.audit_runs: List[dict] = []
        self.quality_scores: List[dict] = []
        self.missed_opps: List[dict] = []


class MockRepositories:
    """Mock implementations matching ledger_db.repositories functions."""

    def __init__(self, store: InMemoryLedgerStore):
        self._store = store

    async def get_cash_state(self, session, portfolio_id="default"):
        if portfolio_id == "default":
            c = self._store.real_cash
        else:
            c = self._store.paper_cash
        return SimpleHolding(**c) if c else None

    async def update_cash_balance(self, session, portfolio_id, delta):
        if portfolio_id == "default":
            target = self._store.real_cash
            key = "liquid_cash"
        else:
            target = self._store.paper_cash
            key = "available_cash"

        new_bal = target[key] + float(delta)
        if new_bal < 0:
            raise ValueError(f"Insufficient cash: balance={target[key]}, delta={delta}")
        target[key] = new_bal
        target["last_synced_at"] = datetime.now(timezone.utc)
        return SimpleHolding(**target)

    async def get_holdings(self, session, account_type="real"):
        target = self._store.real_holdings if account_type == "real" else self._store.paper_holdings
        return [SimpleHolding(**h) for h in target.values()]

    async def upsert_holding(self, session, data, account_type="real"):
        target = self._store.real_holdings if account_type == "real" else self._store.paper_holdings
        sym = data["symbol"]
        target[sym] = dict(data)
        return SimpleHolding(**data)

    async def remove_holding(self, session, symbol, account_type="real"):
        target = self._store.real_holdings if account_type == "real" else self._store.paper_holdings
        if symbol in target:
            del target[symbol]

    async def append_real_trade(self, session, trade_data):
        self._store.real_trades.append(trade_data)
        return SimpleHolding(**trade_data)

    async def append_paper_order(self, session, order_data):
        self._store.paper_orders.append(order_data)
        return SimpleHolding(**order_data)

    async def get_queued_paper_orders(self, session):
        queued = []
        for o in self._store.paper_orders:
            st = o.get("order_timing_status")
            if st == "QUEUED_NEXT_OPEN" or st == OrderTimingStatus.QUEUED_NEXT_OPEN:
                queued.append(SimpleHolding(**o))
        return queued

    async def settle_queued_orders(self, session, open_prices):
        settled = []
        for o in self._store.paper_orders:
            st = o.get("order_timing_status")
            if st == "QUEUED_NEXT_OPEN" or st == OrderTimingStatus.QUEUED_NEXT_OPEN:
                sym = o["symbol"]
                if sym in open_prices:
                    fill_p = open_prices[sym]
                    o["price"] = fill_p
                    o["order_timing_status"] = OrderTimingStatus.FILLED_AT_CLOSE
                    # Update paper holdings and cash
                    qty = int(o["quantity"])
                    cost = fill_p * qty
                    side = o["side"]
                    side_str = side.value if hasattr(side, "value") else str(side)
                    if side_str == "BUY":
                        existing = self._store.paper_holdings.get(sym)
                        if existing:
                            new_qty = existing["quantity"] + qty
                            new_avg = ((existing["quantity"] * existing["average_price"]) + cost) / new_qty
                            self._store.paper_holdings[sym] = {
                                "symbol": sym,
                                "quantity": new_qty,
                                "average_price": new_avg,
                                "current_price": fill_p,
                                "hard_stop_price": o["stop_loss"],
                                "sector": "GENERAL",
                            }
                        else:
                            self._store.paper_holdings[sym] = {
                                "symbol": sym,
                                "quantity": qty,
                                "average_price": fill_p,
                                "current_price": fill_p,
                                "hard_stop_price": o["stop_loss"],
                                "sector": "GENERAL",
                            }
                        self._store.paper_cash["available_cash"] -= cost
                    settled.append(SimpleHolding(**o))
        return settled

    async def get_active_gtts(self, session):
        return [
            SimpleHolding(**g)
            for g in self._store.active_gtts.values()
            if g.get("status") in (GttOrderStatus.ACTIVE, "ACTIVE")
        ]

    async def upsert_gtt(self, session, data):
        oid = data["order_id"]
        self._store.active_gtts[oid] = dict(data)
        return SimpleHolding(**data)

    async def cancel_gtt(self, session, order_id):
        if order_id in self._store.active_gtts:
            self._store.active_gtts[order_id]["status"] = GttOrderStatus.CANCELLED
            return SimpleHolding(**self._store.active_gtts[order_id])
        raise ValueError(f"GTT {order_id} not found")

    async def create_pending_batch(self, session, batch_data):
        bid = batch_data["batch_id"]
        self._store.pending_batches[bid] = dict(batch_data)
        return SimpleHolding(**batch_data)

    async def get_pending_batch(self, session, batch_id):
        b = self._store.pending_batches.get(batch_id)
        return SimpleHolding(**b) if b else None

    async def commit_batch(self, session, batch_id, hitl_token):
        b = self._store.pending_batches.get(batch_id)
        if not b:
            raise ValueError(f"Batch {batch_id} not found")

        curr_st = b.get("status")
        if curr_st == "COMMITTED" or curr_st == BatchStatus.COMMITTED:
            return SimpleHolding(**b)

        created_at = b["created_at"]
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if now - created_at > timedelta(minutes=15):
            b["status"] = BatchStatus.REJECTED
            raise ValueError(f"Batch {batch_id} expired")

        b["status"] = BatchStatus.COMMITTED
        b["hitl_token"] = hitl_token
        b["resolved_at"] = now
        return SimpleHolding(**b)

    async def get_portfolio_snapshot(self, session, account_type="real"):
        holdings = await self.get_holdings(session, account_type=account_type)
        cash = await self.get_cash_and_tax_state(session)
        gtts = await self.get_active_gtts(session)
        return {
            "holdings": holdings,
            "cash": cash,
            "active_gtts": gtts,
        }

    async def get_watchlist(self, session):
        return [SimpleHolding(**w) for w in self._store.watchlist]

    async def add_to_watchlist(self, session, data):
        self._store.watchlist.append(data)
        return SimpleHolding(**data)

    async def get_strategy_rules(self, session):
        return [SimpleHolding(**r) for r in self._store.strategy_rules if r.get("is_active", True)]

    async def record_audit_run(self, session, data):
        self._store.audit_runs.append(data)
        return SimpleHolding(**data)

    async def record_quality_scores(self, session, scores):
        rows = [SimpleHolding(**s) for s in scores]
        self._store.quality_scores.extend(scores)
        return rows

    async def record_missed_opportunities(self, session, opps):
        rows = [SimpleHolding(**o) for o in opps]
        self._store.missed_opps.extend(opps)
        return rows

    async def get_recent_trades(self, session, account_type="real", limit=20):
        src = self._store.real_trades if account_type == "real" else self._store.paper_orders
        return [SimpleHolding(**t) for t in reversed(src[-limit:])]

    async def get_cash_and_tax_state(self, session, portfolio_id="default"):
        return dict(self._store.real_cash)


@pytest.fixture(autouse=True)
def mock_ledger(request, monkeypatch):
    """Fixture that initializes the in-memory store and mocks ledger_db.repositories."""
    if "ledger_mcp" not in str(request.node.fspath):
        yield None
        return

    store = InMemoryLedgerStore()
    mock_repos = MockRepositories(store)

    from ledger_mcp import server
    monkeypatch.setattr(server, "repo", mock_repos)
    monkeypatch.setattr(server, "_session_override", object())

    yield store
