from __future__ import annotations

from typing import Optional
import httpx
import pytest

from agents.daily_audit_graph import MANDATORY_FOOTER, scanner_node, self_audit_node
from agents.ledger_intake_graph import parse_ledger_intake
from agents.llm_factory import (
    DEFAULT_AUDIT_MODEL,
    DEFAULT_FALLBACK_MODEL,
    DEFAULT_INTAKE_MODEL,
    LLMConfigurationError,
    extract_grounding_citations,
    get_audit_llm,
    get_intake_llm,
    get_web_search_llm,
    invoke_audit_llm_with_fallback,
    invoke_web_search_llm,
)
from apps.api.main import APP
from apps.api.security import mint_hitl_token, verify_hitl_token
from contracts.models.pydantic_models import NLActionType, ParsedLedgerIntake, ParsedTradeAction


def _mock_intake_llm(
    monkeypatch: pytest.MonkeyPatch,
    result: Optional[ParsedLedgerIntake],
    parsing_error: Optional[Exception] = None,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    class _FakeStructuredLLM:
        def __init__(self, include_raw: bool = False):
            self.include_raw = include_raw

        async def ainvoke(self, messages):
            if self.include_raw:
                return {"raw": None, "parsed": result, "parsing_error": parsing_error}
            return result

    class _FakeLLM:
        def with_structured_output(self, schema, method="json_schema", include_raw=False):
            assert schema is ParsedLedgerIntake
            assert method == "json_schema"
            return _FakeStructuredLLM(include_raw=include_raw)

    monkeypatch.setattr("agents.ledger_intake_graph.get_intake_llm", lambda: _FakeLLM())


@pytest.mark.asyncio
async def test_quick_reply_and_relative_sell(monkeypatch: pytest.MonkeyPatch):
    _mock_intake_llm(
        monkeypatch,
        ParsedLedgerIntake(is_quick_confirm=True, quick_confirm_type="KEPT_SAME", actions=[]),
    )
    quick = await parse_ledger_intake("Kept Same")
    assert quick["status"] == "READY_TO_COMMIT"
    assert quick["actions"] == []

    _mock_intake_llm(
        monkeypatch,
        ParsedLedgerIntake(
            actions=[
                ParsedTradeAction(
                    action_type=NLActionType.SELL,
                    symbol="SBIN",
                    quantity=8,
                    price=None,
                )
            ]
        ),
    )
    relative = await parse_ledger_intake("sold half my SBIN", {"SBIN": 16})
    assert relative["status"] == "NEED_CLARIFICATION"


@pytest.mark.asyncio
async def test_missing_field_clarification(monkeypatch: pytest.MonkeyPatch):
    _mock_intake_llm(
        monkeypatch,
        ParsedLedgerIntake(
            actions=[
                ParsedTradeAction(
                    action_type=NLActionType.BUY,
                    symbol="RELIANCE",
                    quantity=None,
                    price=None,
                )
            ]
        ),
    )
    parsed = await parse_ledger_intake("Buy RELIANCE")
    assert parsed["status"] == "NEED_CLARIFICATION"
    assert "quantity" in parsed["clarification_question"].lower()


@pytest.mark.asyncio
async def test_gtt_cancel_and_compound_parsing(monkeypatch: pytest.MonkeyPatch):
    _mock_intake_llm(
        monkeypatch,
        ParsedLedgerIntake(
            actions=[
                ParsedTradeAction(
                    action_type=NLActionType.CANCEL_GTT,
                    symbol="RELIANCE",
                )
            ]
        ),
    )
    parsed = await parse_ledger_intake("cancel Reliance GTT")
    assert parsed["status"] == "READY_TO_COMMIT"
    assert parsed["actions"][0]["action"] == "CANCEL_GTT"

    _mock_intake_llm(
        monkeypatch,
        ParsedLedgerIntake(
            actions=[
                ParsedTradeAction(
                    action_type=NLActionType.BUY,
                    symbol="NTPC",
                    quantity=10,
                    price=350.0,
                )
            ]
        ),
    )
    parsed = await parse_ledger_intake("bought 10 more NTPC at 350")
    assert parsed["status"] == "READY_TO_COMMIT"
    assert parsed["actions"][0]["symbol"] == "NTPC"
    assert parsed["actions"][0]["quantity"] == 10
    assert parsed["actions"][0]["price"] == 350.0


@pytest.mark.asyncio
async def test_intake_chat_returns_503_without_gemini_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=APP), base_url="http://test") as client:
        resp = await client.post("/api/intake/chat", json={"message": "bought 10 INFY at 1500"})
    assert resp.status_code == 503
    assert "GEMINI_API_KEY" in resp.json()["detail"]


def test_llm_factory_defaults_and_missing_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMConfigurationError):
        get_intake_llm()

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("INTAKE_LLM_MODEL", raising=False)
    monkeypatch.delenv("AUDIT_LLM_MODEL", raising=False)
    intake_llm = get_intake_llm()
    audit_llm = get_audit_llm()
    assert intake_llm.model == DEFAULT_INTAKE_MODEL
    assert intake_llm.temperature == 0.0
    assert audit_llm.model == DEFAULT_AUDIT_MODEL
    assert audit_llm.temperature == 0.1


@pytest.mark.asyncio
async def test_audit_llm_rate_limit_fallback(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    calls: list[str] = []

    class _FakeModel:
        def __init__(self, model_name: str):
            self.model_name = model_name

        async def ainvoke(self, messages):
            calls.append(self.model_name)
            if self.model_name == DEFAULT_AUDIT_MODEL:
                raise RuntimeError("429 ResourceExhausted: rate limit exceeded")
            return type("_Resp", (), {"content": "Grounded fallback commentary."})()

    monkeypatch.setattr("agents.llm_factory.get_audit_llm", lambda **kw: _FakeModel(DEFAULT_AUDIT_MODEL))
    monkeypatch.setattr(
        "agents.llm_factory.create_chat_model",
        lambda model, temperature=0.0, **kw: _FakeModel(model),
    )

    resp = await invoke_audit_llm_with_fallback("summarize")
    assert resp.content == "Grounded fallback commentary."
    assert calls == [DEFAULT_AUDIT_MODEL, DEFAULT_FALLBACK_MODEL]


@pytest.mark.asyncio
async def test_self_audit_synthesizes_section_h_when_completed_and_key_set(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    async def _fake_invoke(messages, **kwargs):
        return type(
            "_Resp",
            (),
            {"content": "- Maintained strict 1% risk cap and 1.8R minimum gate across all candidates."},
        )()

    monkeypatch.setattr("agents.daily_audit_graph.invoke_audit_llm_with_fallback", _fake_invoke)

    res = await self_audit_node({
        "run_date": "2026-11-20",
        "session_status": "COMPLETED",
        "live_holdings": [],
        "cash_state": {"liquid_cash": 10000.0},
    })
    report = res["audit_report_markdown"]
    assert "### 3. Executive Narrative & Strategy Learning" in report
    assert "Maintained strict 1% risk cap" in report
    assert report.strip().endswith(MANDATORY_FOOTER)


def test_hmac_mint_verify_and_rejection(monkeypatch):
    monkeypatch.setenv("HITL_HMAC_SECRET", "phase4-test-secret")
    token = mint_hitl_token("batch-123")
    assert verify_hitl_token("batch-123", token)
    assert not verify_hitl_token("different-batch", token)
    assert not verify_hitl_token("batch-123", "INVALID")


@pytest.mark.asyncio
async def test_intake_structured_parsing_error_returns_clarification(monkeypatch: pytest.MonkeyPatch):
    _mock_intake_llm(monkeypatch, None, parsing_error=ValueError("malformed json"))
    res = await parse_ledger_intake("bought some shares")
    assert res["status"] == "NEED_CLARIFICATION"
    assert res["actions"] == []
    assert "symbol" in res["clarification_question"].lower()


@pytest.mark.asyncio
async def test_web_search_llm_binding_and_scanner_grounding(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("ENABLE_GEMINI_WEB_SEARCH", "true")

    bound = get_web_search_llm()
    tools = bound.kwargs.get("tools", [])
    assert any(isinstance(t, dict) and "google_search" in t for t in tools)

    fake_resp = type(
        "_SearchResp",
        (),
        {
            "content": "BEL won a new defense electronics order.",
            "response_metadata": {
                "grounding_metadata": {
                    "grounding_chunks": [
                        {"web": {"uri": "https://www.nseindia.com/announcements/bel", "title": "NSE Announcements"}}
                    ]
                }
            },
        },
    )()
    cites = extract_grounding_citations(fake_resp)
    assert len(cites) == 1
    assert cites[0]["source_url"] == "https://www.nseindia.com/announcements/bel"
    assert len(cites[0]["content_sha256"]) == 64

    class _FakeSearchBound:
        async def ainvoke(self, messages):
            return fake_resp

    monkeypatch.setattr("agents.llm_factory.get_web_search_llm", lambda **kw: _FakeSearchBound())
    res = await invoke_web_search_llm("BEL NSE news")
    assert "BEL" in res["text"]
    assert res["citations"][0]["source_url"] == "https://www.nseindia.com/announcements/bel"

    monkeypatch.setattr("agents.daily_audit_graph.invoke_web_search_llm", lambda msgs, **kw: _FakeSearchBound().ainvoke(msgs))

    async def _fake_scanner_search(msgs, **kw):
        return res

    monkeypatch.setattr("agents.daily_audit_graph.invoke_web_search_llm", _fake_scanner_search)
    scan_out = await scanner_node({
        "run_date": "2026-11-29",
        "live_holdings": [{"symbol": "BEL"}],
        "watchlist": ["INFY"],
    })
    assert len(scan_out["web_search_findings"]) == 1
    assert scan_out["web_search_findings"][0]["citations"][0]["source_url"] == "https://www.nseindia.com/announcements/bel"
