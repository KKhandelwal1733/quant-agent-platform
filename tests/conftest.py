import sys
from pathlib import Path

# Add project root and contracts src to Python path
WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
CONTRACTS_SRC = WORKSPACE_ROOT / "packages" / "contracts" / "src"

if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

if str(CONTRACTS_SRC) not in sys.path:
    sys.path.insert(0, str(CONTRACTS_SRC))
