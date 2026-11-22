"""
agents/checkpointer.py

Supabase Connection & AsyncPostgresSaver Checkpointing for LangGraph.

Configures psycopg3 AsyncConnectionPool for Supavisor transaction pooler on port 6543
with kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row}
to prevent prepared statement collisions (InvalidSqlStatementName).

Provides:
- normalize_database_url: URL normalization for Supabase Supavisor transaction pooler
  (port 6543) and direct session pooler (port 5432).
- create_connection_pool: AsyncConnectionPool factory configured with autocommit=True,
  prepare_threshold=None, and row_factory=dict_row.
- setup_checkpointer: Asynchronously executes checkpointer.setup() with autocommit=True.
- get_postgres_checkpointer: Instantiates AsyncPostgresSaver over an AsyncConnectionPool.
- get_checkpointer: Checkpointer factory providing MemorySaver for offline tests/missing credentials
  or AsyncPostgresSaver when Supabase is available.
- checkpointer_context: Async context manager managing checkpointer lifecycle.
- close_checkpointer: Safely closes underlying connection pool.
- DIRECT_SESSION_URL support for DDL/migrations.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, Optional, Tuple, Union
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from dotenv import load_dotenv

logger = logging.getLogger("agents.checkpointer")

# Attempt conditional imports for PostgreSQL checkpointer & psycopg_pool
try:
    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    HAS_POSTGRES = True
except ImportError:
    AsyncConnectionPool = Any  # type: ignore[assignment,misc]
    AsyncPostgresSaver = Any  # type: ignore[assignment,misc]
    dict_row = None  # type: ignore[assignment,misc]
    HAS_POSTGRES = False

try:
    from langgraph.checkpoint.base import BaseCheckpointSaver
    from langgraph.checkpoint.memory import MemorySaver
    HAS_MEMORY = True
except ImportError:
    BaseCheckpointSaver = Any  # type: ignore[assignment,misc]
    MemorySaver = Any  # type: ignore[assignment,misc]
    HAS_MEMORY = False


def load_env_files() -> None:
    """
    Search for and load .env.local and .env files into os.environ.
    .env.local overrides existing variables.
    """
    search_dirs = [
        Path.cwd(),
        Path(__file__).resolve().parents[1],  # repository root
        Path(__file__).resolve().parents[2],
    ]
    seen: set[Path] = set()
    for d in search_dirs:
        if d in seen:
            continue
        seen.add(d)
        env_local = d / ".env.local"
        if env_local.is_file():
            load_dotenv(dotenv_path=env_local, override=True)
        env_std = d / ".env"
        if env_std.is_file():
            load_dotenv(dotenv_path=env_std, override=False)


def normalize_database_url(raw_url: str) -> str:
    """
    Normalize raw database URL to a clean libpq postgresql:// URI for psycopg3.

    Transformations:
    1. Normalizes scheme: converts postgresql+asyncpg://, postgresql+psycopg://,
       postgresql+psycopg2://, and postgres:// to standard postgresql://.
    2. Strips driver-specific or asyncpg-specific query params (statement_cache_size,
       prepared_statement_cache_size).
    3. Retains or injects sslmode=require for Supabase hosts (*.supabase.co, *.supabase.com,
       *.pooler.supabase.com) or when port is 6543.
    4. Preserves port (handles port 6543 vs 5432).

    Parameters
    ----------
    raw_url : str
        The raw connection string.

    Returns
    -------
    str
        The normalized PostgreSQL connection string.
    """
    if not raw_url:
        return ""

    url = raw_url.strip()
    prefixes = [
        "postgresql+asyncpg://",
        "postgresql+psycopg://",
        "postgresql+psycopg2://",
        "postgres://",
    ]
    for p in prefixes:
        if url.startswith(p):
            url = "postgresql://" + url[len(p) :]
            break

    parsed = urlparse(url)
    qs = parse_qs(parsed.query)

    # Strip asyncpg / sqlalchemy specific query params that psycopg/libpq does not recognize
    for unsupported in ("statement_cache_size", "prepared_statement_cache_size"):
        qs.pop(unsupported, None)

    hostname = (parsed.hostname or "").lower()
    port = parsed.port

    is_supabase = (
        "supabase.co" in hostname
        or "supabase.com" in hostname
        or "pooler.supabase.com" in hostname
        or port == 6543
    )

    # Enforce sslmode=require for Supabase if not explicitly set
    if is_supabase and "sslmode" not in qs:
        qs["sslmode"] = ["require"]

    new_query = urlencode(qs, doseq=True)
    return urlunparse(parsed._replace(query=new_query))


def normalize_postgres_url(raw_url: str) -> Tuple[str, bool, int]:
    """
    Normalize raw database URL and identify transaction pooler mode and port.

    Returns
    -------
    Tuple[str, bool, int]
        (clean_url, is_transaction_pooler, port)
    """
    clean_url = normalize_database_url(raw_url)
    if not clean_url:
        return "", False, 5432

    parsed = urlparse(clean_url)
    port = parsed.port or 5432
    is_transaction_pooler = (port == 6543)
    return clean_url, is_transaction_pooler, port


def get_connection_pool_kwargs(is_transaction_pooler: bool = True) -> Dict[str, Any]:
    """
    Generate connection keyword arguments for psycopg_pool.AsyncConnectionPool.

    For Supavisor transaction pooler on port 6543:
    - autocommit=True: prevents long-running transaction blocks and allows DDL setup.
    - prepare_threshold=None: disables prepared statement preparation to prevent
      InvalidSqlStatementName errors when queries route across different pooled connections.
    - row_factory=dict_row: required by AsyncPostgresSaver to access row columns as dicts.
    """
    if dict_row is None:
        raise ImportError("psycopg.rows.dict_row is required but psycopg is not installed.")

    return {
        "autocommit": True,
        "prepare_threshold": None,
        "row_factory": dict_row,
    }


def create_connection_pool(
    database_url: Optional[str] = None,
    min_size: int = 2,
    max_size: int = 10,
    timeout: float = 30.0,
    open: bool = False,
) -> AsyncConnectionPool:
    """
    Creates an AsyncConnectionPool configured for Supavisor Port 6543.
    Explicitly sets autocommit=True, prepare_threshold=None, and row_factory=dict_row
    to avoid InvalidSqlStatementName errors on transaction pooling.

    Parameters
    ----------
    database_url : Optional[str]
        PostgreSQL database connection URL. If omitted, falls back to TEST_DATABASE_URL
        or DATABASE_URL from environment / .env.local.
    min_size : int
        Minimum number of connections in the pool (default: 2).
    max_size : int
        Maximum number of connections in the pool (default: 10).
    timeout : float
        Connection acquisition timeout in seconds (default: 30.0).
    open : bool
        Whether to open the pool immediately on creation (default: False).
    """
    if not HAS_POSTGRES:
        raise ImportError(
            "psycopg_pool and psycopg are required to create a connection pool. "
            "Install with: pip install 'psycopg[binary]>=3.1.0' 'psycopg-pool>=3.2.0'"
        )

    if database_url is not None:
        raw_url = database_url
    else:
        load_env_files()
        raw_url = (
            os.environ.get("TEST_DATABASE_URL")
            or os.environ.get("DATABASE_URL", "")
        )

    if not raw_url or not raw_url.strip():
        raise ValueError("DATABASE_URL or TEST_DATABASE_URL must be provided.")

    clean_url, is_tx, _ = normalize_postgres_url(raw_url)
    kwargs = get_connection_pool_kwargs(is_transaction_pooler=is_tx)

    return AsyncConnectionPool(
        conninfo=clean_url,
        min_size=min_size,
        max_size=max_size,
        timeout=timeout,
        open=open,
        kwargs=kwargs,
    )


def get_postgres_checkpointer(pool: AsyncConnectionPool) -> AsyncPostgresSaver:
    """
    Returns an AsyncPostgresSaver initialized with the given AsyncConnectionPool.
    Must be called within a running asyncio event loop.
    """
    if not HAS_POSTGRES:
        raise ImportError(
            "langgraph-checkpoint-postgres is required. "
            "Install with: pip install 'langgraph-checkpoint-postgres>=2.0.0'"
        )
    return AsyncPostgresSaver(pool)


def get_memory_checkpointer() -> MemorySaver:
    """
    Return an in-memory MemorySaver checkpointer for offline testing or fallback.
    """
    if not HAS_MEMORY:
        raise ImportError(
            "langgraph-checkpoint is required. "
            "Install with: pip install 'langgraph>=0.2.0'"
        )
    return MemorySaver()


async def setup_checkpointer(
    checkpointer: Optional[AsyncPostgresSaver] = None,
    direct_session_url: Optional[str] = None,
) -> None:
    """
    Asynchronously run checkpointer.setup() ensuring autocommit=True DDL execution.

    If direct_session_url is explicitly provided, runs setup migrations against
    that direct session connection (port 5432).
    Otherwise, if checkpointer is provided, executes await checkpointer.setup().
    If checkpointer is None, inspects DIRECT_SESSION_URL or DATABASE_URL in environment.
    """
    if direct_session_url:
        pool = create_connection_pool(database_url=direct_session_url, min_size=1, max_size=2)
        async with pool:
            direct_checkpointer = get_postgres_checkpointer(pool)
            await direct_checkpointer.setup()
        return

    if checkpointer is not None:
        await checkpointer.setup()
        return

    direct_url = os.environ.get("DIRECT_SESSION_URL")
    if direct_url:
        pool = create_connection_pool(database_url=direct_url, min_size=1, max_size=2)
        async with pool:
            direct_checkpointer = get_postgres_checkpointer(pool)
            await direct_checkpointer.setup()
        return

    raise ValueError("Either checkpointer or direct_session_url must be provided.")


def get_sync_checkpointer(
    use_postgres: bool = False,
    db_url: Optional[str] = None,
    *,
    use_memory_saver: Optional[bool] = None,
    database_url: Optional[str] = None,
    min_size: int = 2,
    max_size: int = 10,
    timeout: float = 30.0,
) -> Union[AsyncPostgresSaver, MemorySaver]:
    """
    Synchronous checkpointer factory.
    Returns MemorySaver when use_postgres is False, or AsyncPostgresSaver(pool)
    without awaiting setup.
    """
    if use_memory_saver is True:
        use_postgres = False

    if not use_postgres or not HAS_POSTGRES:
        return get_memory_checkpointer()

    target_url = db_url if db_url is not None else database_url
    if target_url is None:
        load_env_files()
        target_url = (
            os.environ.get("TEST_DATABASE_URL")
            or os.environ.get("DATABASE_URL", "")
        )

    if not target_url or "sqlite" in target_url:
        return get_memory_checkpointer()

    pool = create_connection_pool(
        database_url=target_url,
        min_size=min_size,
        max_size=max_size,
        timeout=timeout,
        open=False,
    )
    return get_postgres_checkpointer(pool)


async def get_checkpointer(
    use_postgres: bool = True,
    db_url: Optional[str] = None,
    *,
    use_memory_saver: Optional[bool] = None,
    database_url: Optional[str] = None,
    run_setup: bool = True,
    allow_fallback: bool = True,
    prefer_direct_session: bool = False,
    min_size: int = 2,
    max_size: int = 10,
    timeout: float = 30.0,
) -> Union[AsyncPostgresSaver, MemorySaver]:
    """
    Checkpointer factory providing MemorySaver for offline tests/missing credentials
    or AsyncPostgresSaver when Supabase PostgreSQL is available.

    Parameters
    ----------
    use_postgres : bool
        If False, forces in-memory MemorySaver (default: True).
    db_url : Optional[str]
        Explicit database URL. Defaults to TEST_DATABASE_URL or DATABASE_URL.
    use_memory_saver : Optional[bool]
        Alias for not use_postgres.
    database_url : Optional[str]
        Alias for db_url.
    run_setup : bool
        Whether to await checkpointer.setup() for PostgreSQL tables (default: True).
    allow_fallback : bool
        If True, falls back to MemorySaver if connecting to PostgreSQL fails (default: True).
    prefer_direct_session : bool
        If True and DIRECT_SESSION_URL is available, prioritizes it for connection.
    min_size : int
        Minimum connection pool size (default: 2).
    max_size : int
        Maximum connection pool size (default: 10).
    timeout : float
        Connection timeout in seconds (default: 30.0).

    Returns
    -------
    Union[AsyncPostgresSaver, MemorySaver]
        Fully configured checkpointer instance.
    """
    # Resolve memory saver flags
    if use_memory_saver is True:
        use_postgres = False

    env_force_memory = os.environ.get("USE_MEMORY_SAVER", "").lower() in ("1", "true", "yes")
    if not use_postgres or env_force_memory or not HAS_POSTGRES:
        logger.info("Using in-memory MemorySaver checkpointer.")
        return get_memory_checkpointer()

    target_url = db_url if db_url is not None else database_url

    if target_url is None:
        load_env_files()
        if prefer_direct_session and os.environ.get("DIRECT_SESSION_URL"):
            target_url = os.environ.get("DIRECT_SESSION_URL")
        else:
            target_url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL", "")

    if not target_url or "sqlite" in target_url:
        logger.warning("No PostgreSQL database URL configured; falling back to MemorySaver.")
        return get_memory_checkpointer()

    try:
        pool = create_connection_pool(
            database_url=target_url,
            min_size=min_size,
            max_size=max_size,
            timeout=timeout,
            open=False,
        )
        await pool.open()
        checkpointer = get_postgres_checkpointer(pool)
        if run_setup:
            await setup_checkpointer(checkpointer)
        logger.info("Initialized AsyncPostgresSaver over connection pool.")
        return checkpointer
    except Exception as exc:
        if allow_fallback:
            logger.warning(
                "Failed to initialize AsyncPostgresSaver (%s). Falling back to MemorySaver.",
                exc,
            )
            return get_memory_checkpointer()
        raise


async def close_checkpointer(checkpointer: Any) -> None:
    """
    Safely closes checkpointer connection pool if applicable.
    """
    if hasattr(checkpointer, "conn") and checkpointer.conn is not None:
        conn = checkpointer.conn
        if getattr(conn, "closed", None) is True:
            return
        if hasattr(conn, "close"):
            await conn.close()


@asynccontextmanager
async def checkpointer_context(
    use_postgres: bool = True,
    db_url: Optional[str] = None,
    **kwargs: Any,
) -> AsyncIterator[Union[AsyncPostgresSaver, MemorySaver]]:
    """
    Async context manager managing checkpointer initialization and teardown.
    """
    checkpointer = await get_checkpointer(use_postgres=use_postgres, db_url=db_url, **kwargs)
    try:
        yield checkpointer
    finally:
        await close_checkpointer(checkpointer)


__all__ = [
    "load_env_files",
    "normalize_database_url",
    "normalize_postgres_url",
    "get_connection_pool_kwargs",
    "create_connection_pool",
    "get_postgres_checkpointer",
    "get_memory_checkpointer",
    "get_sync_checkpointer",
    "setup_checkpointer",
    "get_checkpointer",
    "close_checkpointer",
    "checkpointer_context",
    "HAS_POSTGRES",
    "HAS_MEMORY",
]
