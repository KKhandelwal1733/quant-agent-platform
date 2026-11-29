"""
Async engine and session factory for the ledger database.

Supports standard PostgreSQL, Supabase Supavisor session pooler (port 5432),
and Supabase Supavisor transaction pooler (port 6543) with automatic URL
normalization, SSL negotiation, and NullPool selection.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Type
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine as _create_async_engine,
)
from sqlalchemy.pool import NullPool, Pool

# Module-level singletons, initialised by create_engine().
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None

# Re-export the type for external use.
AsyncSessionFactory = async_sessionmaker[AsyncSession]


def load_env_files() -> None:
    """
    Search for and load `.env.local` and `.env` files into os.environ.
    `.env.local` overrides existing environment variables (e.g. dummy localhost URLs).
    Preserves test database isolation if PYTEST_CURRENT_TEST is active.
    """
    try:
        from dotenv import load_dotenv

        saved_test_url = os.environ.get("TEST_DATABASE_URL")
        saved_db_url = os.environ.get("DATABASE_URL")
        is_test = bool(os.environ.get("PYTEST_CURRENT_TEST"))
        saved_test_env = {
            key: os.environ.get(key)
            for key in ("GEMINI_API_KEY", "INTAKE_LLM_MODEL", "AUDIT_LLM_MODEL")
        } if is_test else {}

        search_dirs = [
            Path.cwd(),
            Path(__file__).resolve().parents[3],  # repository root
            Path(__file__).resolve().parents[2],  # packages/ledger_db root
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

        if is_test:
            if saved_test_url:
                os.environ["TEST_DATABASE_URL"] = saved_test_url
                os.environ["DATABASE_URL"] = saved_test_url
            elif saved_db_url:
                os.environ["DATABASE_URL"] = saved_db_url
            for key, val in saved_test_env.items():
                if val is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = val
    except ImportError:
        pass


def normalize_database_url(
    raw_url: str,
) -> tuple[str, dict[str, Any], Type[Pool] | None]:
    """
    Normalize raw database URL for asyncpg and Supabase Supavisor compatibility.

    Transformations:
    1. Normalizes scheme: `postgres://`, `postgresql://`, `postgresql+psycopg2://` -> `postgresql+asyncpg://`.
    2. Strips unsupported `sslmode` query parameter from the URL, mapping `require`/`verify-ca`/`verify-full`
       to ``connect_args["ssl"] = "require"``.
    3. Auto-enables SSL for Supabase hostnames (`*.supabase.co`, `*.pooler.supabase.com`).
    4. For Supabase transaction pooler (port 6543):
       - Sets ``statement_cache_size = 0`` and ``prepared_statement_cache_size = 0``
         to prevent prepared statement collisions.
       - Selects ``NullPool`` to prevent stale connections across pooled sessions.

    Returns
    -------
    tuple[str, dict[str, Any], Type[Pool] | None]
        Clean URL, connect_args dictionary, and optional Pool class.
    """
    url = raw_url.strip()
    connect_args: dict[str, Any] = {}
    pool_class: Type[Pool] | None = None

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]
    elif url.startswith("postgresql+psycopg2://"):
        url = "postgresql+asyncpg://" + url[len("postgresql+psycopg2://") :]

    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    ssl_required = False

    if "sslmode" in qs:
        sslmode_vals = qs.pop("sslmode")
        if sslmode_vals and sslmode_vals[0].lower() in (
            "require",
            "verify-ca",
            "verify-full",
            "prefer",
        ):
            ssl_required = True

    if "options" in qs:
        options_vals = qs.pop("options")
        if options_vals:
            connect_args.setdefault("server_settings", {})["options"] = options_vals[0]

    hostname = (parsed.hostname or "").lower()
    if "supabase.co" in hostname or "supabase.com" in hostname:
        ssl_required = True

    if ssl_required:
        connect_args["ssl"] = "require"

    # Transaction pooler port 6543 requires statement caching disabled and NullPool
    if parsed.port == 6543:
        connect_args["statement_cache_size"] = 0
        connect_args["prepared_statement_cache_size"] = 0
        pool_class = NullPool

    if "timeout" not in connect_args:
        connect_args["timeout"] = 15

    new_query = urlencode(qs, doseq=True)
    clean_url = urlunparse(parsed._replace(query=new_query))

    return clean_url, connect_args, pool_class


def create_engine(
    url: str | None = None,
    **kwargs: Any,
) -> tuple[AsyncEngine, AsyncSessionFactory]:
    """
    Create (or return cached) async engine + session factory.

    Parameters
    ----------
    url : str | None
        Database URL. Falls back to `.env.local` / `.env` or the ``DATABASE_URL`` env var.

    Returns
    -------
    tuple[AsyncEngine, AsyncSessionFactory]
    """
    global _engine, _session_factory  # noqa: PLW0603

    if _engine is not None and _session_factory is not None:
        return _engine, _session_factory

    load_env_files()
    test_db = os.environ.get("TEST_DATABASE_URL")
    if os.environ.get("PYTEST_CURRENT_TEST") and test_db:
        resolved_url = url or test_db
    else:
        resolved_url = url or test_db or os.environ.get("DATABASE_URL", "")

    if not resolved_url:
        raise ValueError(
            "No database URL supplied and DATABASE_URL env var is not set. "
            "Please configure .env.local or set DATABASE_URL."
        )

    clean_url, connect_args, pool_class = normalize_database_url(resolved_url)

    engine_kwargs: dict[str, Any] = {"echo": False}
    if connect_args:
        engine_kwargs["connect_args"] = connect_args
    if pool_class is not None:
        engine_kwargs["poolclass"] = pool_class
    engine_kwargs.update(kwargs)

    _engine = _create_async_engine(clean_url, **engine_kwargs)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine, _session_factory


@asynccontextmanager
async def get_session(
    factory: AsyncSessionFactory | None = None,
) -> AsyncIterator[AsyncSession]:
    """
    Async context manager that yields an ``AsyncSession``.

    Parameters
    ----------
    factory : AsyncSessionFactory | None
        If *None*, automatically initializes the module-level factory using
        environment variables or `.env.local`.
    """
    sf = factory or _session_factory
    if sf is None:
        _, sf = create_engine()
    async with sf() as session:
        yield session
