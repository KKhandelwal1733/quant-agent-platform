"""Unit tests for screener engine."""
from filings_news_mcp.screener import screen_tickers


def test_screener_all_pass():
    fundamentals = [
        {
            "ticker": "PASS_CORP",
            "quarters": [
                {
                    "roe": 20.0,
                    "debt_to_equity": 0.5,
                    "revenue_qoq_growth": 8.0,
                    "ebitda_qoq_growth": 10.0,
                    "pat_qoq_growth": 12.0,
                    "operating_margin": 25.0,
                }
            ],
            "promoter_shareholding": {
                "promoter_holding_pct": 55.0,
                "promoter_pledge_pct": 0.0,
            },
            "source_url": "https://finance.yahoo.com/quote/PASS_CORP",
            "content_sha256": "1" * 64,
        }
    ]

    rules = {
        "min_roe": 15.0,
        "max_de": 1.0,
        "min_revenue_growth_qoq": 5.0,
        "min_promoter_holding": 50.0,
        "max_promoter_pledge": 5.0,
    }

    results = screen_tickers(fundamentals, rules)
    assert len(results) == 1
    r = results[0]
    assert r["ticker"] == "PASS_CORP"
    assert r["passed"] is True
    assert len(r["violations"]) == 0
    assert r["scores"]["roe"] == 20.0
    assert r["scores"]["debt_to_equity"] == 0.5
    assert r["scores"]["promoter_holding_pct"] == 55.0


def test_screener_fail_roe():
    fundamentals = [
        {
            "ticker": "LOW_ROE_CORP",
            "quarters": [
                {
                    "roe": 10.0,  # Below 15.0
                    "debt_to_equity": 0.4,
                    "revenue_qoq_growth": 10.0,
                    "ebitda_qoq_growth": 10.0,
                    "pat_qoq_growth": 10.0,
                    "operating_margin": 15.0,
                }
            ],
            "promoter_shareholding": {
                "promoter_holding_pct": 60.0,
                "promoter_pledge_pct": 0.0,
            },
            "source_url": "https://finance.yahoo.com/quote/LOW_ROE_CORP",
            "content_sha256": "2" * 64,
        }
    ]

    rules = {
        "min_roe": 15.0,
        "max_de": 1.0,
    }

    results = screen_tickers(fundamentals, rules)
    assert len(results) == 1
    r = results[0]
    assert r["ticker"] == "LOW_ROE_CORP"
    assert r["passed"] is False
    assert any("ROE" in v for v in r["violations"])


def test_screener_fail_de():
    fundamentals = [
        {
            "ticker": "HIGH_DE_CORP",
            "quarters": [
                {
                    "roe": 22.0,
                    "debt_to_equity": 2.5,  # Above 1.0
                    "revenue_qoq_growth": 10.0,
                    "ebitda_qoq_growth": 10.0,
                    "pat_qoq_growth": 10.0,
                    "operating_margin": 15.0,
                }
            ],
            "promoter_shareholding": {
                "promoter_holding_pct": 55.0,
                "promoter_pledge_pct": 0.0,
            },
            "source_url": "https://finance.yahoo.com/quote/HIGH_DE_CORP",
            "content_sha256": "3" * 64,
        }
    ]

    rules = {
        "min_roe": 15.0,
        "max_de": 1.0,
    }

    results = screen_tickers(fundamentals, rules)
    assert len(results) == 1
    r = results[0]
    assert r["ticker"] == "HIGH_DE_CORP"
    assert r["passed"] is False
    assert any("D/E" in v for v in r["violations"])


def test_screener_fail_promoter_pledge():
    fundamentals = [
        {
            "ticker": "HIGH_PLEDGE_CORP",
            "quarters": [
                {
                    "roe": 25.0,
                    "debt_to_equity": 0.2,
                    "revenue_qoq_growth": 10.0,
                }
            ],
            "promoter_shareholding": {
                "promoter_holding_pct": 55.0,
                "promoter_pledge_pct": 12.0,  # Above 5.0
            },
            "source_url": "https://finance.yahoo.com/quote/HIGH_PLEDGE_CORP",
            "content_sha256": "4" * 64,
        }
    ]

    rules = {
        "max_promoter_pledge": 5.0,
    }

    results = screen_tickers(fundamentals, rules)
    assert len(results) == 1
    r = results[0]
    assert r["passed"] is False
    assert any("pledge" in v.lower() for v in r["violations"])
