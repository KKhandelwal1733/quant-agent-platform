from __future__ import annotations

import os

import pytest

from agents.ledger_intake_graph import parse_ledger_intake
from apps.api.security import mint_hitl_token, verify_hitl_token


def test_quick_reply_and_relative_sell():
    quick = parse_ledger_intake("Kept Same")
    assert quick["status"] == "READY_TO_COMMIT"
    assert quick["actions"] == []

    relative = parse_ledger_intake("sold half my SBIN", {"SBIN": 16})
    assert relative["status"] == "NEED_CLARIFICATION"


def test_missing_field_clarification():
    parsed = parse_ledger_intake("Buy RELIANCE")
    assert parsed["status"] == "NEED_CLARIFICATION"
    assert "quantity" in parsed["clarification_question"].lower()


def test_gtt_cancel_and_compound_parsing():
    parsed = parse_ledger_intake("cancel Reliance GTT")
    assert parsed["status"] == "READY_TO_COMMIT"
    assert parsed["actions"][0]["action"] == "CANCEL_GTT"

    parsed = parse_ledger_intake("bought 10 more NTPC at 350")
    assert parsed["status"] == "READY_TO_COMMIT"
    assert parsed["actions"][0]["symbol"] == "NTPC"
    assert parsed["actions"][0]["quantity"] == 10
    assert parsed["actions"][0]["price"] == 350.0


def test_hmac_mint_verify_and_rejection(monkeypatch):
    monkeypatch.setenv("HITL_HMAC_SECRET", "phase4-test-secret")
    token = mint_hitl_token("batch-123")
    assert verify_hitl_token("batch-123", token)
    assert not verify_hitl_token("different-batch", token)
    assert not verify_hitl_token("batch-123", "INVALID")
