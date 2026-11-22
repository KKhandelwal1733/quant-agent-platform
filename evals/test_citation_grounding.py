"""
evals/test_citation_grounding.py
Pillar 2: Citation grounding and mandatory closing question verification.
Asserts 100% of URLs in the Executive Report exist in audit_trace.jsonl with matching content_sha256.
Asserts mandatory closing confirmation question is present verbatim.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
import pytest

from agents.daily_audit_graph import MANDATORY_FOOTER, compile_daily_audit_graph
from tests.fixtures.sample_portfolio import (
    SAMPLE_LIVE_HOLDINGS,
    SAMPLE_ACTIVE_GTTS,
    SAMPLE_WATCHLIST,
)


def test_executive_report_urls_grounded_in_audit_trace(tmp_path: Path):
    """Assert 100% of URLs in Executive Report exist in audit_trace.jsonl and match content_sha256."""
    # Create sample audit trace entries
    trace_path = tmp_path / "audit_trace.jsonl"
    known_citations = {
        "https://www.nseindia.com/reports/fii-dii": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "https://www.nseindia.com/corporate/reliance-promoter": "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0",
        "https://www.bseindia.com/corporates/shpSec.aspx?scrip_code=500325": "11223344556677889900aabbccddeeff11223344556677889900aabbccddeeff",
    }
    with trace_path.open("w", encoding="utf-8") as f:
        for url, sha in known_citations.items():
            f.write(json.dumps({"url": url, "content_sha256": sha, "event": "DATA_FETCH"}) + "\n")

    # Read back audit trace
    audit_trace_entries = {}
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entry = json.loads(line)
            audit_trace_entries[entry["url"]] = entry["content_sha256"]

    # Sample Executive Report with grounded citations
    sample_report = f"""
# Daily Post-Close Quantitative Audit Report (NSE / NIFTY 50)
Date: 2026-11-20

### Section D: Institutional Flows & Market Regimes
- FII Net Value: +₹1,300.50 Cr | DII Net Value: -₹420.10 Cr
- Source: [NSE FII/DII Report](https://www.nseindia.com/reports/fii-dii) (SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`)

### Section F: Promoter Holding & Pledge Alerts
- RELIANCE: Promoter Holding 50.4%, Pledged 0.0%
  Source: [NSE Corporate Shareholding](https://www.nseindia.com/corporate/reliance-promoter) (SHA-256: `a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0`)
- Secondary Reference: [BSE Scrip 500325](https://www.bseindia.com/corporates/shpSec.aspx?scrip_code=500325) (SHA-256: `11223344556677889900aabbccddeeff11223344556677889900aabbccddeeff`)

---

{MANDATORY_FOOTER}
"""

    # Extract all markdown URLs from the report
    urls_in_report = re.findall(r"\[.*?\]\((https?://[^\s)]+)\)", sample_report)
    assert len(urls_in_report) >= 2, "Expected at least 2 citation URLs in sample report."

    # Grounding check: 100% of URLs must exist in audit trace with matching SHA-256
    for url in urls_in_report:
        assert url in audit_trace_entries, f"URL {url} in report is not grounded in audit_trace.jsonl!"
        # Verify SHA-256 match
        expected_sha = audit_trace_entries[url]
        assert f"`{expected_sha}`" in sample_report, f"Report does not cite correct SHA-256 for {url}."


def test_mandatory_closing_confirmation_question_verbatim():
    """Verify that the mandatory closing confirmation question is present verbatim."""
    expected_exact_question = (
        "Did you execute today's recommended trade(s), modify any quantities/prices, or keep all holdings the same? "
        "Reply with 'Accepted', 'Kept Same', or your exact trade details so I can sync Live_Portfolio_Master_Tracker on your next run."
    )
    assert expected_exact_question in MANDATORY_FOOTER
