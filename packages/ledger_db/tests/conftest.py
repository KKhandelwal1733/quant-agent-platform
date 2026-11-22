"""
Shared pytest fixtures for ledger_db tests.

Uses an in-memory SQLite database via aiosqlite for fast, isolated tests.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

# Ensure contracts package is importable.
_contracts_src = Path(__file__).resolve().parents[2] / "contracts" / "src"
if str(_contracts_src) not in sys.path:
    sys.path.insert(0, str(_contracts_src))

# Ensure ledger_db package is importable.
_ledger_db_src = Path(__file__).resolve().parents[1] / "src"
if str(_ledger_db_src) not in sys.path:
    sys.path.insert(0, str(_ledger_db_src))

from contracts.models.db_models import Base  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line("markers", "asyncio: mark test to run in asyncio event loop")


@pytest.fixture
async def engine():
    """Create an isolated in-memory SQLite database for unit tests."""
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest.fixture
def session_factory(engine):
    """Sessionmaker factory bound to the in-memory engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def session(session_factory):
    """AsyncSession yielding an active transaction/session for the test."""
    async with session_factory() as sess:
        yield sess
