"""Test fixtures package."""
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS_SRC = WORKSPACE_ROOT / "packages" / "contracts" / "src"
LEDGER_DB_SRC = WORKSPACE_ROOT / "packages" / "ledger_db" / "src"

for p in (WORKSPACE_ROOT, CONTRACTS_SRC, LEDGER_DB_SRC):
    p_str = str(p)
    if p_str not in sys.path:
        sys.path.insert(0, p_str)

from tests.fixtures.sample_portfolio import (
    SAMPLE_LIVE_HOLDINGS,
    SAMPLE_ACTIVE_GTTS,
    SAMPLE_WATCHLIST,
    SAMPLE_STRATEGY_RULES,
    SAMPLE_CASH_STATE,
    SAMPLE_PAPER_CASH,
    SAMPLE_ACCRUED_DIVIDENDS,
    seed_sample_portfolio,
)

__all__ = [
    "SAMPLE_LIVE_HOLDINGS",
    "SAMPLE_ACTIVE_GTTS",
    "SAMPLE_WATCHLIST",
    "SAMPLE_STRATEGY_RULES",
    "SAMPLE_CASH_STATE",
    "SAMPLE_PAPER_CASH",
    "SAMPLE_ACCRUED_DIVIDENDS",
    "seed_sample_portfolio",
]
