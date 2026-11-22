from __future__ import annotations

import io
import os
from pathlib import Path

import pytest
import yaml
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]


def test_subagent_definitions_and_plugin():
    agents_dir = ROOT / ".agents" / "agents"
    expected = {
        "research-scanner.md": ("flash", "deny", {"read_file", "search_web"}),
        "risk-critic.md": ("hydrogen", "deny", {"read_file"}),
        "execution-ticket.md": ("hydrogen", "ask", {"read_file"}),
        "ledger-intake.md": ("flash", "deny", {"read_file"}),
    }
    for name, (model, policy, tools) in expected.items():
        raw = (agents_dir / name).read_text(encoding="utf-8")
        fm = yaml.safe_load(raw.split("---", 2)[1])
        assert fm["model"] == model
        assert fm["commandExecutionPolicy"] == policy
        assert set(fm["tools"]) == tools

    risk = yaml.safe_load((agents_dir / "risk-critic.md").read_text(encoding="utf-8").split("---", 2)[1])
    assert "ledger_mcp" not in risk["mcpServers"]

    import json
    plugin = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    assert plugin["agents"] == ".agents/agents"


@pytest.mark.asyncio
@pytest.mark.skipif(not (os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")), reason="Live test database credentials not configured")
async def test_supavisor_checkpointer_live():
    from agents.checkpointer import get_checkpointer
    cp = await get_checkpointer(use_postgres=True, run_setup=False)
    assert cp is not None


def test_excel_export_has_exact_tabs():
    fastapi = pytest.importorskip("fastapi")
    openpyxl = pytest.importorskip("openpyxl")
    from fastapi.testclient import TestClient
    from apps.api.main import APP

    response = TestClient(APP).get("/api/export/excel")
    assert response.status_code == 200
    wb = load_workbook(io.BytesIO(response.content), read_only=True)
    assert wb.sheetnames == [
        "Current_Holdings",
        "Active_GTT_&_Cash",
        "Real_Trade_Log_&_Monthly_PnL",
        "Paper_Holdings",
        "Paper_Order_Journal",
        "Monthly_Performance_&_Benchmark",
        "Daily_Strategy_Feedback",
        "Trade_Quality_Audit",
        "Missed_Opportunity_Register",
        "Strategy_Learning_&_Rules",
        "60_Day_Model_Performance",
    ]
