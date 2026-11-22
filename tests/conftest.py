import sys
from pathlib import Path

# Add project root, contracts src, and ledger_db src to Python path
WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
CONTRACTS_SRC = WORKSPACE_ROOT / "packages" / "contracts" / "src"
LEDGER_DB_SRC = WORKSPACE_ROOT / "packages" / "ledger_db" / "src"

for p in (WORKSPACE_ROOT, CONTRACTS_SRC, LEDGER_DB_SRC):
    p_str = str(p)
    if p_str not in sys.path:
        sys.path.insert(0, p_str)
