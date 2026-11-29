"""Unit tests for scheduler IST<->UTC cron conversion, auth, CORS, and zero-hardcoding defaults."""

from __future__ import annotations

import httpx
import pytest

from apps.api.main import APP, _ist_to_utc_cron, _utc_cron_to_ist


def test_ist_to_utc_cron_conversion():
    assert _ist_to_utc_cron(16, 5, "1-5") == "35 10 * * 1-5"
    assert _ist_to_utc_cron(0, 15, "1-5") == "45 18 * * 1-5"


def test_utc_cron_to_ist_conversion():
    assert _utc_cron_to_ist("35 10 * * 1-5") == {"hour": 16, "minute": 5, "days": "1-5"}
    assert _utc_cron_to_ist("45 18 * * 1-5") == {"hour": 0, "minute": 15, "days": "1-5"}


async def test_scheduler_get_local_mode(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AZURE_SUBSCRIPTION_ID", raising=False)
    monkeypatch.delenv("AZURE_SCHEDULER_JOB_NAME", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url="http://test") as client:
        resp = await client.get("/api/scheduler/schedule")
    assert resp.status_code == 200
    data = resp.json()
    assert data["configured"] is False
    assert data["mode"] == "local"
    assert data["hour"] == 16
    assert data["minute"] == 5


async def test_scheduler_put_requires_auth(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SCHEDULER_AUTH_TOKEN", "top-secret-token")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url="http://test") as client:
        resp = await client.put("/api/scheduler/schedule", json={"hour": 16, "minute": 10})
    assert resp.status_code == 401


async def test_latest_run_uninitialized_has_no_hardcoded_holdings(monkeypatch: pytest.MonkeyPatch, tmp_path):
    async def _uninit():
        return {
            "onboarding_complete": False,
            "status": "ONBOARDING_REQUIRED",
            "holdings_count": 0,
            "liquid_cash": 0.0,
            "paper_cash": 0.0,
        }

    monkeypatch.setattr("apps.api.main.portfolio_status", _uninit)
    monkeypatch.setattr("apps.api.main.ROOT", tmp_path)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url="http://test") as client:
        resp = await client.get("/api/runs/latest")
    assert resp.status_code == 200
    data = resp.json()
    assert data["onboarding_complete"] is False
    assert data["status"] == "ONBOARDING_REQUIRED"
    assert data["risk_matrix"]["holdings"] == []
    assert data["paper_portfolio"]["holdings"] == []
    assert data["markdown_report"] == ""


async def test_cors_allows_azure_static_web_apps_multi_subdomain():
    origin = "https://gentle-meadow-03d426600.4.azurestaticapps.net"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url="http://test") as client:
        resp = await client.options(
            "/api/runs/latest",
            headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
        )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin


async def test_onboarding_import_natural_language_requires_gemini_key(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.setattr("apps.api.main.ROOT", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url="http://test") as client:
        resp = await client.post(
            "/api/onboarding/import",
            json={"natural_language": "I hold 10 INFY at 1500 with 1450 stop and ₹25,000 cash."},
        )
    assert resp.status_code == 503


async def test_onboarding_import_natural_language_llm_mocked(monkeypatch: pytest.MonkeyPatch, tmp_path):
    from contracts.models.pydantic_models import ParsedOnboardingHolding, ParsedOnboardingPortfolio

    monkeypatch.setattr("apps.api.main.ROOT", tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")

    class _FakeStructuredLLM:
        def __init__(self, include_raw: bool = False):
            self.include_raw = include_raw

        async def ainvoke(self, prompt):
            parsed = ParsedOnboardingPortfolio(
                holdings=[
                    ParsedOnboardingHolding(
                        symbol="TCS",
                        quantity=5,
                        average_price=3700.0,
                        hard_stop_price=3550.0,
                        sector="IT",
                    )
                ],
                liquid_cash=15000.0,
                watchlist=["INFY"],
            )
            if self.include_raw:
                return {"raw": None, "parsed": parsed, "parsing_error": None}
            return parsed

    class _FakeLLM:
        def with_structured_output(self, schema, method="json_schema", include_raw=False):
            assert schema is ParsedOnboardingPortfolio
            assert method == "json_schema"
            return _FakeStructuredLLM(include_raw=include_raw)

    monkeypatch.setattr("apps.api.main.get_intake_llm", lambda: _FakeLLM())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url="http://test") as client:
        resp = await client.post(
            "/api/onboarding/import",
            json={"natural_language": "I own five shares of TCS bought around 3700, stop 3550, plus 15k cash"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "IMPORTED"
    assert data["holdings_count"] == 1
