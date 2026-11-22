"""
Unit tests for audit writing tool record_daily_run_artifacts in ledger_mcp.
"""

from datetime import date
import pytest
from ledger_mcp.server import record_daily_run_artifacts


@pytest.mark.asyncio
async def test_record_daily_run_artifacts(mock_ledger):
    """Test persisting daily run report, 100-pt quality scores, and missed opportunities."""
    run_id = "RUN-2026-11-21-EOD"
    report = {
        "audit_date": date(2026, 11, 21),
        "session_status": "COMPLETED",
        "report_markdown": "# Post-Close Audit Report 2026-11-21\nEverything balanced.",
        "total_holdings_count": 2,
        "portfolio_equity": 500000.0,
    }
    quality_scores = [
        {
            "setup_id": "SETUP-1",
            "symbol": "TCS",
            "setup_type": "EXECUTED",
            "trend_score": 24.0,
            "volume_score": 23.0,
            "risk_reward_score": 22.0,
            "catalyst_score": 20.0,
            "total_score": 89.0,
            "notes": "Strong breakout on high institutional volume",
        },
        {
            "setup_id": "SETUP-2",
            "symbol": "RELIANCE",
            "setup_type": "REJECTED",
            "trend_score": 15.0,
            "volume_score": 10.0,
            "risk_reward_score": 14.0,
            "catalyst_score": 12.0,
            "total_score": 51.0,
            "rejection_reason": "Low composite rubric score (< 70.0)",
        },
    ]
    missed_opps = [
        {
            "symbol": "HDFCBANK",
            "signal_date": date(2026, 11, 21),
            "trigger_price": 1650.0,
            "potential_gain_pct": 3.5,
            "rejection_filter": "MaxSectorExposureCap",
            "post_analysis_notes": "Financial sector cap at 30% blocked trade",
        }
    ]

    res = await record_daily_run_artifacts(
        run_id=run_id,
        report=report,
        quality_scores=quality_scores,
        missed_opps=missed_opps,
    )

    assert res["run_id"] == run_id
    assert res["audit_run_status"] == "RECORDED"
    assert res["quality_scores_count"] == 2
    assert res["missed_opps_count"] == 1

    # Verify store records
    assert len(mock_ledger.audit_runs) == 1
    assert mock_ledger.audit_runs[0]["run_id"] == run_id
    assert len(mock_ledger.quality_scores) == 2
    assert len(mock_ledger.missed_opps) == 1
    assert mock_ledger.missed_opps[0]["symbol"] == "HDFCBANK"
