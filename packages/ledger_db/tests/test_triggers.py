"""
Tests for triggers.py — verify DDL strings contain expected clauses.
"""

import pytest

from ledger_db.triggers import (
    get_real_trade_log_trigger_ddl,
    get_paper_order_journal_trigger_ddl,
)


class TestRealTradeLogTrigger:
    def test_contains_before_update_or_delete(self):
        ddl = get_real_trade_log_trigger_ddl()
        assert "BEFORE UPDATE OR DELETE" in ddl

    def test_contains_raise_exception(self):
        ddl = get_real_trade_log_trigger_ddl()
        assert "RAISE EXCEPTION" in ddl

    def test_contains_table_name(self):
        ddl = get_real_trade_log_trigger_ddl()
        assert "real_trade_log" in ddl

    def test_contains_create_trigger(self):
        ddl = get_real_trade_log_trigger_ddl()
        assert "CREATE TRIGGER" in ddl

    def test_contains_create_function(self):
        ddl = get_real_trade_log_trigger_ddl()
        assert "CREATE OR REPLACE FUNCTION" in ddl


class TestPaperOrderJournalTrigger:
    def test_contains_before_update_or_delete(self):
        ddl = get_paper_order_journal_trigger_ddl()
        assert "BEFORE UPDATE OR DELETE" in ddl

    def test_contains_raise_exception(self):
        ddl = get_paper_order_journal_trigger_ddl()
        assert "RAISE EXCEPTION" in ddl

    def test_contains_table_name(self):
        ddl = get_paper_order_journal_trigger_ddl()
        assert "paper_order_journal" in ddl

    def test_contains_create_trigger(self):
        ddl = get_paper_order_journal_trigger_ddl()
        assert "CREATE TRIGGER" in ddl

    def test_contains_create_function(self):
        ddl = get_paper_order_journal_trigger_ddl()
        assert "CREATE OR REPLACE FUNCTION" in ddl
