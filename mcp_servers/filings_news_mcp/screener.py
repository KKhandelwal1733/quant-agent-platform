"""Fundamental screening engine — pure deterministic, no LLM approximation."""
from __future__ import annotations

from typing import Any


def screen_tickers(
    fundamentals: list[dict[str, Any]],
    rules: dict[str, Any],
) -> list[dict[str, Any]]:
    """Screen a list of ticker-fundamentals dicts against *rules*.

    Supported rule keys (all optional):
        min_roe, max_de, min_revenue_growth_qoq, min_ebitda_growth_qoq,
        min_pat_growth_qoq, min_operating_margin, min_promoter_holding,
        max_promoter_pledge.

    Returns a list of ``{ticker, passed, scores, violations, source_url,
    content_sha256}`` dicts — one per ticker.
    """
    results: list[dict[str, Any]] = []

    for fund in fundamentals:
        ticker = fund.get("ticker", "UNKNOWN")
        quarters = fund.get("quarters", [])

        # Use the most recent quarter for point-in-time ratios
        latest = quarters[-1] if quarters else {}

        scores: dict[str, Any] = {
            "roe": latest.get("roe"),
            "debt_to_equity": latest.get("debt_to_equity"),
            "revenue_qoq_growth": latest.get("revenue_qoq_growth"),
            "ebitda_qoq_growth": latest.get("ebitda_qoq_growth"),
            "pat_qoq_growth": latest.get("pat_qoq_growth"),
            "operating_margin": latest.get("operating_margin"),
        }

        # Merge Indian-equity extras if present
        promoter = fund.get("promoter_shareholding", {})
        if promoter:
            scores["promoter_holding_pct"] = promoter.get("promoter_holding_pct")
            scores["promoter_pledge_pct"] = promoter.get("promoter_pledge_pct")

        violations: list[str] = []

        # ---- deterministic rule checks ------------------------------------

        if "min_roe" in rules:
            if scores["roe"] is None or scores["roe"] < rules["min_roe"]:
                violations.append(
                    f"ROE {scores['roe']} < min {rules['min_roe']}"
                )

        if "max_de" in rules:
            if scores["debt_to_equity"] is not None and scores["debt_to_equity"] > rules["max_de"]:
                violations.append(
                    f"D/E {scores['debt_to_equity']} > max {rules['max_de']}"
                )

        if "min_revenue_growth_qoq" in rules:
            g = scores["revenue_qoq_growth"]
            if g is None or g < rules["min_revenue_growth_qoq"]:
                violations.append(
                    f"Revenue QoQ growth {g} < min {rules['min_revenue_growth_qoq']}"
                )

        if "min_ebitda_growth_qoq" in rules:
            g = scores["ebitda_qoq_growth"]
            if g is None or g < rules["min_ebitda_growth_qoq"]:
                violations.append(
                    f"EBITDA QoQ growth {g} < min {rules['min_ebitda_growth_qoq']}"
                )

        if "min_pat_growth_qoq" in rules:
            g = scores["pat_qoq_growth"]
            if g is None or g < rules["min_pat_growth_qoq"]:
                violations.append(
                    f"PAT QoQ growth {g} < min {rules['min_pat_growth_qoq']}"
                )

        if "min_operating_margin" in rules:
            om = scores["operating_margin"]
            if om is None or om < rules["min_operating_margin"]:
                violations.append(
                    f"Operating margin {om} < min {rules['min_operating_margin']}"
                )

        if "min_promoter_holding" in rules:
            ph = scores.get("promoter_holding_pct")
            if ph is None or ph < rules["min_promoter_holding"]:
                violations.append(
                    f"Promoter holding {ph} < min {rules['min_promoter_holding']}"
                )

        if "max_promoter_pledge" in rules:
            pp = scores.get("promoter_pledge_pct")
            if pp is not None and pp > rules["max_promoter_pledge"]:
                violations.append(
                    f"Promoter pledge {pp} > max {rules['max_promoter_pledge']}"
                )

        results.append(
            {
                "ticker": ticker,
                "passed": len(violations) == 0,
                "scores": scores,
                "violations": violations,
                "source_url": fund.get("source_url"),
                "content_sha256": fund.get("content_sha256"),
            }
        )

    return results
