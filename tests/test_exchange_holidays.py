"""
Tests for Exchange Holidays Repository, API Endpoints, and Onboarding Status.
"""

from __future__ import annotations

from datetime import date, datetime
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from contracts.models import Base, ExchangeHoliday, HolidaySessionType
from ledger_db import repositories as repo


@pytest.fixture
async def in_memory_session() -> AsyncSession:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_weekend_market_closed(in_memory_session: AsyncSession):
    # 2026-11-21 is Saturday, 2026-11-22 is Sunday
    is_closed, reason = await repo.is_market_closed(in_memory_session, "NSE", date(2026, 11, 21))
    assert is_closed is True
    assert "Saturday" in reason or "Weekend" in reason

    is_closed, reason = await repo.is_market_closed(in_memory_session, "NSE", date(2026, 11, 22))
    assert is_closed is True
    assert "Sunday" in reason or "Weekend" in reason


@pytest.mark.asyncio
async def test_upsert_and_query_exchange_holidays(in_memory_session: AsyncSession):
    records = [
        {
            "exchange": "NSE",
            "holiday_date": date(2026, 1, 26),
            "session_type": HolidaySessionType.FULL_CLOSURE,
            "description": "Republic Day",
            "source_url": "https://www.nseindia.com",
            "content_sha256": "dummyhash",
            "is_user_override": False,
        },
        {
            "exchange": "NSE",
            "holiday_date": date(2026, 11, 1),
            "session_type": HolidaySessionType.SPECIAL_SESSION,
            "description": "Diwali Laxmi Pujan (Muhurat Trading)",
            "source_url": "https://www.nseindia.com",
            "content_sha256": "dummyhash",
            "is_user_override": False,
        },
    ]

    count = await repo.upsert_exchange_holidays(in_memory_session, records)
    assert count == 2

    # Query 2026-01-26 (Monday Republic Day)
    is_closed, reason = await repo.is_market_closed(in_memory_session, "NSE", date(2026, 1, 26))
    assert is_closed is True
    assert reason == "Republic Day"

    # Query 2026-11-01 (Special Session Muhurat)
    is_closed, reason = await repo.is_market_closed(in_memory_session, "NSE", date(2026, 11, 1))
    assert is_closed is False
    assert "Muhurat" in reason

    # Normal trading day (e.g. 2026-11-20 Friday)
    is_closed, reason = await repo.is_market_closed(in_memory_session, "NSE", date(2026, 11, 20))
    assert is_closed is False
    assert reason is None

    # List and count
    total = await repo.count_exchange_holidays(in_memory_session, "NSE", year=2026)
    assert total == 2
    listed = await repo.list_exchange_holidays(in_memory_session, "NSE", year=2026)
    assert len(listed) == 2


@pytest.mark.asyncio
async def test_user_override_preservation(in_memory_session: AsyncSession):
    # User manually adds an override holiday
    user_rec = [{
        "exchange": "NSE",
        "holiday_date": date(2026, 5, 1),
        "session_type": HolidaySessionType.FULL_CLOSURE,
        "description": "Custom User Holiday Override",
        "is_user_override": True,
    }]
    await repo.upsert_exchange_holidays(in_memory_session, user_rec)

    # Automated sync attempts to overwrite with standard entry
    auto_rec = [{
        "exchange": "NSE",
        "holiday_date": date(2026, 5, 1),
        "session_type": HolidaySessionType.FULL_CLOSURE,
        "description": "Maharashtra Day",
        "is_user_override": False,
    }]
    await repo.upsert_exchange_holidays(in_memory_session, auto_rec)

    # User override description must be preserved
    is_closed, reason = await repo.is_market_closed(in_memory_session, "NSE", date(2026, 5, 1))
    assert is_closed is True
    assert reason == "Custom User Holiday Override"


@pytest.mark.asyncio
async def test_onboarding_status_and_atomic_import(in_memory_session: AsyncSession):
    # Initially fresh DB
    status = await repo.get_portfolio_onboarding_status(in_memory_session)
    assert status["onboarding_complete"] is False
    assert status["status"] == "ONBOARDING_REQUIRED"

    # Atomic import Day-0 state
    day0 = {
        "holdings": [
            {
                "symbol": "TCS",
                "quantity": 10,
                "average_price": 3800.0,
                "current_price": 3850.0,
                "hard_stop_price": 3650.0,
                "sector": "IT",
            }
        ],
        "cash": {"liquid_cash": 50000.0, "stcg_tax_reserve": 0.0},
        "paper_cash": {"available_cash": 100000.0},
        "gtts": [
            {
                "order_id": "GTT-TCS-01",
                "symbol": "TCS",
                "trigger_price": 3650.0,
                "limit_price": 3640.0,
                "quantity": 10,
            }
        ],
        "watchlist": ["INFY", "WIPRO"],
        "strategy_rules": [
            {
                "rule_code": "v1.0",
                "rule_name": "Momentum Breakout",
                "rule_description": "VCP breakout",
            }
        ],
    }
    result = await repo.atomic_import_onboarding(in_memory_session, day0)
    assert result["onboarding_complete"] is True
    assert result["holdings_imported"] == 1
    assert result["gtts_imported"] == 1
    assert result["watchlist_imported"] == 2

    # Check status again
    status = await repo.get_portfolio_onboarding_status(in_memory_session)
    assert status["onboarding_complete"] is True
    assert status["status"] == "INITIALIZED"
    assert status["holdings_count"] == 1
    assert status["liquid_cash"] == 50000.0


@pytest.mark.asyncio
async def test_fastapi_portfolio_and_calendar_endpoints():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from httpx import ASGITransport, AsyncClient
    from apps.api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Portfolio status
        res = await client.get("/api/portfolio/status")
        assert res.status_code == 200
        assert "onboarding_complete" in res.json()

        # Latest run
        res = await client.get("/api/runs/latest")
        assert res.status_code == 200
        data = res.json()
        assert "onboarding_complete" in data
