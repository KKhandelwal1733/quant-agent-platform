"""Pytest fixtures for risk_math_mcp test suite."""

import sys
from pathlib import Path
import pytest

# Ensure mcp_servers root is on sys.path
root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))
# Also ensure risk_math_mcp package can be imported directly
pkg_dir = Path(__file__).resolve().parent.parent
if str(pkg_dir) not in sys.path:
    sys.path.insert(0, str(pkg_dir))


@pytest.fixture
def sample_portfolio():
    return {
        "equity": 500_000.0,
        "cash": 300_000.0,
        "holdings": [
            {"symbol": "SBIN", "qty": 100, "current_price": 750.0},
            {"symbol": "INFY", "qty": 50, "current_price": 1800.0},
        ],
    }


@pytest.fixture
def synthetic_ohlcv():
    """60 bars of synthetic OHLCV data."""
    import numpy as np

    np.random.seed(42)
    bars = []
    price = 1000.0
    for i in range(60):
        ret = np.random.normal(0.001, 0.015)
        close = price * (1.0 + ret)
        high = max(price, close) * (1.0 + abs(np.random.normal(0, 0.005)))
        low = min(price, close) * (1.0 - abs(np.random.normal(0, 0.005)))
        bars.append({
            "open": round(price, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "close": round(close, 2),
            "volume": 100000,
        })
        price = close
    return bars
