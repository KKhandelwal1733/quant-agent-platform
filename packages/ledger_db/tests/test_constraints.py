"""
Tests for constraints.py — verify DDL strings contain expected clauses.
"""

import pytest

from ledger_db.constraints import get_check_constraints_ddl


class TestCheckConstraints:
    def setup_method(self):
        self.ddl_list = get_check_constraints_ddl()
        self.all_ddl = "\n".join(self.ddl_list)

    def test_returns_non_empty_list(self):
        assert len(self.ddl_list) > 0

    def test_all_contain_check(self):
        for ddl in self.ddl_list:
            assert "CHECK" in ddl

    def test_all_contain_alter_table(self):
        for ddl in self.ddl_list:
            assert "ALTER TABLE" in ddl

    def test_all_contain_add_constraint(self):
        for ddl in self.ddl_list:
            assert "ADD CONSTRAINT" in ddl

    def test_contains_gte_zero(self):
        for ddl in self.ddl_list:
            assert ">= 0" in ddl

    def test_covers_current_holdings_quantity(self):
        assert "current_holdings" in self.all_ddl
        assert "quantity" in self.all_ddl

    def test_covers_paper_holdings_quantity(self):
        assert "paper_holdings" in self.all_ddl

    def test_covers_liquid_cash(self):
        assert "liquid_cash" in self.all_ddl

    def test_covers_available_cash(self):
        assert "available_cash" in self.all_ddl

    def test_covers_average_price(self):
        assert "average_price" in self.all_ddl

    def test_covers_execution_price(self):
        assert "execution_price" in self.all_ddl

    def test_covers_trigger_price(self):
        assert "trigger_price" in self.all_ddl
