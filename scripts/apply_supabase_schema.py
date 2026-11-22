"""
Idempotent Supabase PostgreSQL Schema, Constraints, and Trigger Provisioner.

Applies:
1. All 17 SQLAlchemy 2.0 tables from contracts.models.db_models.Base
2. All non-negative CHECK constraints (cash_balance >= 0, quantity >= 0)
3. PostgreSQL append-only triggers on real_trade_log and paper_order_journal
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

# Add project paths to sys.path
_repo_root = Path(__file__).resolve().parents[1]
_contracts_src = _repo_root / "packages" / "contracts" / "src"
_ledger_db_src = _repo_root / "packages" / "ledger_db" / "src"

for p in (_repo_root, _contracts_src, _ledger_db_src):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from contracts.models.db_models import Base
from ledger_db.constraints import install_constraints
from ledger_db.engine import create_engine, load_env_files, normalize_database_url
from ledger_db.triggers import install_triggers
from sqlalchemy import text


async def provision_supabase(url: str | None = None) -> dict[str, int]:
    load_env_files()
    target_url = url or os.environ.get("DATABASE_URL")
    if not target_url:
        raise ValueError(
            "No DATABASE_URL found. Please set DATABASE_URL in .env.local or environment."
        )

    clean_url, connect_args, poolclass = normalize_database_url(target_url)
    print(f"[*] Target host: {clean_url.split('@')[-1] if '@' in clean_url else 'configured'}")
    print(f"[*] Connect args: {connect_args}")
    print(f"[*] Pool class: {poolclass.__name__ if poolclass else 'DefaultPool'}")

    engine, _ = create_engine(clean_url)

    # 1. Create tables
    print("[1/4] Applying SQLAlchemy 2.0 tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("      Table DDL applied successfully.")

    # 2. Apply CHECK constraints
    print("[2/4] Applying non-negative CHECK constraints...")
    await install_constraints(engine)
    print("      CHECK constraints applied successfully.")

    # 3. Apply append-only triggers
    print("[3/4] Installing PostgreSQL append-only triggers...")
    await install_triggers(engine)
    print("      Append-only triggers installed on real_trade_log and paper_order_journal.")

    # 4. Verification queries
    print("[4/4] Verifying database schema in information_schema...")
    async with engine.connect() as conn:
        res_tables = await conn.execute(
            text(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            )
        )
        tables = [r[0] for r in res_tables.fetchall()]

        res_triggers = await conn.execute(
            text(
                "SELECT trigger_name, event_manipulation, event_object_table "
                "FROM information_schema.triggers "
                "WHERE trigger_name IN ('trg_real_trade_log_immutable', 'trg_paper_order_journal_immutable')"
            )
        )
        triggers = res_triggers.fetchall()

    print(f"      Verified {len(tables)} public tables in database.")
    print(f"      Verified {len(triggers)} append-only triggers active.")
    for t in triggers:
        print(f"        - {t[0]} on {t[2]} ({t[1]})")

    await engine.dispose()
    return {"tables_count": len(tables), "triggers_count": len(triggers)}


def main() -> None:
    try:
        results = asyncio.run(provision_supabase())
        print(f"[✓] Supabase PostgreSQL successfully provisioned: {results}")
    except Exception as exc:
        print(f"[!] Provisioning error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
