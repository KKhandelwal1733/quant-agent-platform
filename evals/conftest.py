"""
evals/conftest.py
Shared pytest fixtures and test-database isolation for the 4-pillar evaluation suite.
Ensures pytest evals/ strictly operates on TEST_DATABASE_URL and never touches live production data.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import AsyncGenerator
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

# Setup import paths
ROOT = Path(__file__).resolve().parents[1]
CONTRACTS_SRC = ROOT / "packages" / "contracts" / "src"
LEDGER_DB_SRC = ROOT / "packages" / "ledger_db" / "src"

for p in (ROOT, CONTRACTS_SRC, LEDGER_DB_SRC):
    p_str = str(p)
    if p_str not in sys.path:
        sys.path.insert(0, p_str)

from contracts.models.db_models import Base
from ledger_db.engine import load_env_files

# Force load env files
load_env_files()

# Enforce test database isolation:
# If TEST_DATABASE_URL is provided, use it. Otherwise, default to isolated SQLite.
# Under NO circumstance should pytest evals mutate the live production DATABASE_URL.
_test_db_url = os.environ.get("TEST_DATABASE_URL")
if not _test_db_url:
    _artifacts_dir = ROOT / "artifacts"
    _artifacts_dir.mkdir(parents=True, exist_ok=True)
    _test_db_url = f"sqlite+aiosqlite:///{(_artifacts_dir / 'test_isolated_ledger.db').as_posix()}"

os.environ["DATABASE_URL"] = _test_db_url
os.environ["TEST_DATABASE_URL"] = _test_db_url
os.environ["PYTEST_CURRENT_TEST"] = "evals_suite"
os.environ["HITL_HMAC_SECRET"] = os.environ.get("HITL_HMAC_SECRET", "quant-agent-platform-eval-secret-32ch")
os.environ["HITL_SECRET_KEY"] = os.environ.get("HITL_SECRET_KEY", "quant-agent-platform-eval-secret-32ch")


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
def test_db_url() -> str:
    return _test_db_url


@pytest.fixture
async def isolated_engine():
    """Yields an isolated engine initialized with full contracts Base DDL."""
    if "sqlite" in _test_db_url:
        eng = create_async_engine(
            _test_db_url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=False,
        )
    else:
        eng = create_async_engine(_test_db_url, echo=False)

    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield eng
    await eng.dispose()


@pytest.fixture
async def isolated_session(isolated_engine) -> AsyncGenerator[AsyncSession, None]:
    maker = async_sessionmaker(isolated_engine, expire_on_commit=False)
    async with maker() as session:
        yield session
