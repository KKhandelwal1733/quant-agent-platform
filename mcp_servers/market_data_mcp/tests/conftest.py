"""Pytest configuration and offline fixtures for market_data_mcp tests."""
import os
import sys
from pathlib import Path
import pytest

# Ensure mcp_servers and market_data_mcp are on sys.path
_PKG_ROOT = Path(__file__).resolve().parent.parent
_MCP_DIR = _PKG_ROOT.parent

if str(_MCP_DIR) not in sys.path:
    sys.path.insert(0, str(_MCP_DIR))
if str(_PKG_ROOT) not in sys.path:
    sys.path.insert(0, str(_PKG_ROOT))

_TEST_CACHE_DIR = Path("D:/quant-agent-platform/.cache/test_market_data_cache")


@pytest.fixture(autouse=True)
def offline_mocks(monkeypatch):
    """Set isolated cache and enable deterministic offline execution for tests."""
    monkeypatch.setenv("MARKET_DATA_CACHE_DIR", str(_TEST_CACHE_DIR))
    monkeypatch.setenv("MARKET_DATA_OFFLINE", "1")
