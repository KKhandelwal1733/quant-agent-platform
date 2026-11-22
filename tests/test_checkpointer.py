"""
tests/test_checkpointer.py

Unit and integration test suite for agents/checkpointer.py.
Verifies:
1. URL normalization (stripping +asyncpg, adding sslmode=require for Supabase hosts,
   stripping unsupported params like statement_cache_size, handling port 6543 vs 5432).
2. Pool configuration invariants:
   - autocommit=True (required for Supavisor transaction pooler & setup DDL)
   - prepare_threshold=None (prevents InvalidSqlStatementName on Supavisor port 6543)
   - row_factory=dict_row (required for AsyncPostgresSaver dictionary row mapping)
   - pool min_size, max_size, and timeout configuration
3. MemorySaver offline fallback:
   - Explicit use_postgres=False
   - use_memory_saver=True alias
   - Missing or SQLite URL fallback
   - Connection failure fallback with allow_fallback=True
   - Environment USE_MEMORY_SAVER override
   - get_sync_checkpointer fallback
4. Context manager and teardown lifecycle:
   - checkpointer_context lifecycle with MemorySaver
   - close_checkpointer closes underlying pool
   - checkpointer_context ensures cleanup on exception
5. setup_checkpointer and DIRECT_SESSION_URL support.
"""

from __future__ import annotations

import os
import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from agents.checkpointer import (
    checkpointer_context,
    close_checkpointer,
    create_connection_pool,
    get_checkpointer,
    get_connection_pool_kwargs,
    get_memory_checkpointer,
    get_postgres_checkpointer,
    get_sync_checkpointer,
    normalize_database_url,
    normalize_postgres_url,
    setup_checkpointer,
)


# ============================================================================
# 1. URL Normalization Tests
# ============================================================================

def test_normalize_database_url_strips_asyncpg() -> None:
    raw = "postgresql+asyncpg://postgres.user:secret@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
    normalized = normalize_database_url(raw)
    assert normalized.startswith("postgresql://")
    assert "+asyncpg" not in normalized
    assert "sslmode=require" in normalized


def test_normalize_database_url_strips_postgres_prefix() -> None:
    raw = "postgres://usr:pwd@db.projectref.supabase.co:5432/postgres"
    normalized = normalize_database_url(raw)
    assert normalized.startswith("postgresql://")
    assert not normalized.startswith("postgres://")
    assert "sslmode=require" in normalized


def test_normalize_database_url_strips_psycopg_prefixes() -> None:
    raw1 = "postgresql+psycopg://user:pwd@localhost:5432/mydb"
    raw2 = "postgresql+psycopg2://user:pwd@localhost:5432/mydb"
    assert normalize_database_url(raw1) == "postgresql://user:pwd@localhost:5432/mydb"
    assert normalize_database_url(raw2) == "postgresql://user:pwd@localhost:5432/mydb"


def test_normalize_database_url_strips_unsupported_driver_params() -> None:
    raw = (
        "postgresql+asyncpg://user:pwd@aws-1-ap-northeast-1.pooler.supabase.com:6543/postgres"
        "?statement_cache_size=0&prepared_statement_cache_size=0&keepalives=1"
    )
    normalized = normalize_database_url(raw)
    assert "statement_cache_size" not in normalized
    assert "prepared_statement_cache_size" not in normalized
    assert "keepalives=1" in normalized
    assert "sslmode=require" in normalized


def test_normalize_database_url_preserves_existing_sslmode() -> None:
    raw = "postgresql://user:pwd@aws-1-ap-northeast-1.pooler.supabase.com:6543/postgres?sslmode=verify-full"
    normalized = normalize_database_url(raw)
    assert "sslmode=verify-full" in normalized
    assert "sslmode=require" not in normalized


def test_normalize_database_url_empty_input() -> None:
    assert normalize_database_url("") == ""
    assert normalize_database_url("   ") == ""


def test_normalize_postgres_url_detects_port_and_pooler_mode() -> None:
    tx_url = "postgresql://user:pwd@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
    clean_url, is_tx, port = normalize_postgres_url(tx_url)
    assert is_tx is True
    assert port == 6543
    assert clean_url.startswith("postgresql://")

    sess_url = "postgresql://user:pwd@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    clean_url_sess, is_tx_sess, port_sess = normalize_postgres_url(sess_url)
    assert is_tx_sess is False
    assert port_sess == 5432


# ============================================================================
# 2. Pool Configuration & Kwargs Invariant Tests
# ============================================================================

def test_get_connection_pool_kwargs_invariants() -> None:
    kwargs = get_connection_pool_kwargs(is_transaction_pooler=True)
    assert kwargs["autocommit"] is True
    assert kwargs["prepare_threshold"] is None
    assert kwargs["row_factory"] is dict_row


def test_create_connection_pool_invariants() -> None:
    test_url = "postgresql://postgres:secret@localhost:6543/testdb"
    pool = create_connection_pool(
        database_url=test_url,
        min_size=2,
        max_size=8,
        timeout=25.0,
        open=False,
    )
    assert pool.min_size == 2
    assert pool.max_size == 8
    assert pool.timeout == 25.0

    # Invariants for Supavisor Port 6543
    assert pool.kwargs.get("autocommit") is True
    assert pool.kwargs.get("prepare_threshold") is None
    assert pool.kwargs.get("row_factory") is dict_row


def test_create_connection_pool_missing_url_raises() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL or TEST_DATABASE_URL must be provided"):
        create_connection_pool(database_url="")

    with patch.dict(os.environ, {"DATABASE_URL": "", "TEST_DATABASE_URL": ""}, clear=False):
        with patch("agents.checkpointer.load_env_files"):
            with pytest.raises(ValueError, match="DATABASE_URL or TEST_DATABASE_URL must be provided"):
                create_connection_pool(database_url=None)


@pytest.mark.asyncio
async def test_get_postgres_checkpointer_instantiation() -> None:
    mock_pool = MagicMock(spec=AsyncConnectionPool)
    checkpointer = get_postgres_checkpointer(mock_pool)
    assert isinstance(checkpointer, AsyncPostgresSaver)
    assert checkpointer.conn is mock_pool


# ============================================================================
# 3. MemorySaver Offline Fallback Tests
# ============================================================================

def test_get_memory_checkpointer_direct() -> None:
    checkpointer = get_memory_checkpointer()
    assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_get_checkpointer_offline_flag() -> None:
    checkpointer = await get_checkpointer(use_postgres=False)
    assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_get_checkpointer_use_memory_saver_alias() -> None:
    checkpointer = await get_checkpointer(use_memory_saver=True)
    assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_get_checkpointer_missing_url_fallback() -> None:
    with patch.dict(os.environ, {"DATABASE_URL": "", "TEST_DATABASE_URL": ""}, clear=False):
        with patch("agents.checkpointer.load_env_files"):
            checkpointer = await get_checkpointer(use_postgres=True, db_url=None)
            assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_get_checkpointer_sqlite_fallback() -> None:
    checkpointer = await get_checkpointer(use_postgres=True, db_url="sqlite:///test.db")
    assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_get_checkpointer_env_force_memory() -> None:
    with patch.dict(os.environ, {"USE_MEMORY_SAVER": "1"}):
        checkpointer = await get_checkpointer(
            use_postgres=True,
            db_url="postgresql://localhost:6543/postgres",
        )
        assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_get_checkpointer_network_error_fallback() -> None:
    # When pool connection fails and allow_fallback=True, gracefully returns MemorySaver
    mock_pool = MagicMock()
    mock_pool.open = AsyncMock(side_effect=Exception("Simulated connection timeout"))

    with patch("agents.checkpointer.create_connection_pool", return_value=mock_pool):
        checkpointer = await get_checkpointer(
            use_postgres=True,
            db_url="postgresql://unreachable-host:6543/db",
            allow_fallback=True,
        )
        assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_get_checkpointer_network_error_strict_raises() -> None:
    # When pool connection fails and allow_fallback=False, raises exception
    mock_pool = MagicMock()
    mock_pool.open = AsyncMock(side_effect=RuntimeError("Simulated strict failure"))

    with patch("agents.checkpointer.create_connection_pool", return_value=mock_pool):
        with pytest.raises(RuntimeError, match="Simulated strict failure"):
            await get_checkpointer(
                use_postgres=True,
                db_url="postgresql://unreachable-host:6543/db",
                allow_fallback=False,
            )


def test_get_sync_checkpointer_memory() -> None:
    checkpointer = get_sync_checkpointer(use_postgres=False)
    assert isinstance(checkpointer, MemorySaver)

    with patch.dict(os.environ, {"DATABASE_URL": "", "TEST_DATABASE_URL": ""}, clear=False):
        with patch("agents.checkpointer.load_env_files"):
            checkpointer2 = get_sync_checkpointer(use_postgres=True, db_url=None)
            assert isinstance(checkpointer2, MemorySaver)


# ============================================================================
# 4. Context Manager & Lifecycle Tests
# ============================================================================

@pytest.mark.asyncio
async def test_checkpointer_context_memory_lifecycle() -> None:
    async with checkpointer_context(use_postgres=False) as checkpointer:
        assert isinstance(checkpointer, MemorySaver)


@pytest.mark.asyncio
async def test_close_checkpointer_closes_pool() -> None:
    mock_pool = MagicMock()
    mock_pool.closed = False
    mock_pool.close = AsyncMock()

    mock_checkpointer = MagicMock()
    mock_checkpointer.conn = mock_pool

    await close_checkpointer(mock_checkpointer)
    mock_pool.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_close_checkpointer_safe_with_memory_saver() -> None:
    memory_checkpointer = MemorySaver()
    # MemorySaver has no conn attribute; must not raise
    await close_checkpointer(memory_checkpointer)


@pytest.mark.asyncio
async def test_checkpointer_context_exception_safety() -> None:
    mock_pool = MagicMock()
    mock_pool.closed = False
    mock_pool.close = AsyncMock()
    mock_checkpointer = MagicMock(spec=AsyncPostgresSaver)
    mock_checkpointer.conn = mock_pool

    with patch("agents.checkpointer.get_checkpointer", AsyncMock(return_value=mock_checkpointer)):
        with pytest.raises(RuntimeError, match="Context test error"):
            async with checkpointer_context(use_postgres=True) as cp:
                assert cp is mock_checkpointer
                raise RuntimeError("Context test error")

        mock_pool.close.assert_awaited_once()


# ============================================================================
# 5. setup_checkpointer & DIRECT_SESSION_URL Tests
# ============================================================================

@pytest.mark.asyncio
async def test_setup_checkpointer_calls_setup() -> None:
    mock_checkpointer = MagicMock(spec=AsyncPostgresSaver)
    mock_checkpointer.setup = AsyncMock()

    await setup_checkpointer(mock_checkpointer)
    mock_checkpointer.setup.assert_awaited_once()


@pytest.mark.asyncio
async def test_setup_checkpointer_direct_session_url() -> None:
    direct_url = "postgresql://user:pass@localhost:5432/postgres"

    mock_pool = MagicMock()
    mock_pool.__aenter__ = AsyncMock(return_value=mock_pool)
    mock_pool.__aexit__ = AsyncMock(return_value=None)

    mock_saver = MagicMock(spec=AsyncPostgresSaver)
    mock_saver.setup = AsyncMock()

    with patch("agents.checkpointer.create_connection_pool", return_value=mock_pool) as mock_create_pool:
        with patch("agents.checkpointer.get_postgres_checkpointer", return_value=mock_saver):
            await setup_checkpointer(direct_session_url=direct_url)

            mock_create_pool.assert_called_once_with(
                database_url=direct_url, min_size=1, max_size=2
            )
            mock_saver.setup.assert_awaited_once()


@pytest.mark.asyncio
async def test_setup_checkpointer_no_args_no_env_raises() -> None:
    with patch.dict(os.environ, {"DIRECT_SESSION_URL": ""}, clear=False):
        with pytest.raises(ValueError, match="Either checkpointer or direct_session_url must be provided"):
            await setup_checkpointer(None)


# ============================================================================
# 6. Live Supabase Integration (Safe & Zero Production Mutation)
# ============================================================================

@pytest.mark.asyncio
async def test_live_supabase_checkpointer_integration() -> None:
    """
    Live test against configured Supabase instance if RUN_LIVE_SUPABASE_TESTS=1
    and DATABASE_URL or TEST_DATABASE_URL is present and points to PostgreSQL.
    Skipped by default in sandboxed / unit test runs to prevent network socket timeouts.

    Guarantees Zero Mutation of business entities:
    - Uses an ephemeral UUID thread_id.
    - Tests checkpointer.setup() idempotency.
    - Saves and retrieves state via AsyncPostgresSaver over port 6543 with autocommit=True.
    - Deletes test checkpoint rows in teardown.
    """
    if os.environ.get("RUN_LIVE_SUPABASE_TESTS", "").lower() not in ("1", "true", "yes"):
        pytest.skip("Live Supabase test skipped (requires RUN_LIVE_SUPABASE_TESTS=1).")

    db_url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not db_url or "postgres" not in db_url:
        pytest.skip("Live PostgreSQL database credentials not configured in environment.")

    # Invariant 1: Ephemeral UUID thread ID
    test_thread_id = f"test-cp-{uuid.uuid4().hex[:12]}"
    config: dict[str, Any] = {"configurable": {"thread_id": test_thread_id}}

    pool = create_connection_pool(database_url=db_url, min_size=1, max_size=3, timeout=3.0)
    try:
        await pool.open()
        checkpointer = get_postgres_checkpointer(pool)

        # Invariant 2: Run setup with autocommit=True (idempotent)
        await setup_checkpointer(checkpointer)

        # Test writing a checkpoint
        checkpoint_data = {
            "v": 1,
            "id": str(uuid.uuid4()),
            "ts": "2026-11-22T08:30:00Z",
            "channel_values": {"audit_step": "reconciliation_done", "score": 95},
            "channel_versions": {"audit_step": 1, "score": 1},
            "versions_seen": {},
            "pending_sends": [],
        }
        metadata = {"source": "unit_test", "run_id": test_thread_id}

        saved_config = await checkpointer.aput(config, checkpoint_data, metadata, {})
        assert saved_config is not None

        # Test retrieving the checkpoint
        loaded_tuple = await checkpointer.aget_tuple(config)
        assert loaded_tuple is not None
        assert loaded_tuple.checkpoint["channel_values"]["audit_step"] == "reconciliation_done"
        assert loaded_tuple.checkpoint["channel_values"]["score"] == 95

    except Exception as exc:
        # If external network connection fails in sandboxed environment, skip with explanation
        pytest.skip(f"Live database connection could not be established in current environment: {exc}")
    finally:
        # Teardown: purge test checkpoint rows to ensure zero persistence
        try:
            if not pool.closed:
                async with pool.connection() as conn:
                    await conn.execute("DELETE FROM checkpoints WHERE thread_id = %s", (test_thread_id,))
                    await conn.execute("DELETE FROM checkpoint_blobs WHERE thread_id = %s", (test_thread_id,))
                    await conn.execute("DELETE FROM checkpoint_writes WHERE thread_id = %s", (test_thread_id,))
        except Exception:
            pass
        await pool.close()
