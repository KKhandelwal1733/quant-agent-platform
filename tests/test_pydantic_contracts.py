from datetime import date, datetime, timezone
import pytest
from pydantic import ValidationError

from contracts.models.pydantic_models import (
    BracketTicket,
    CandidateSetup,
    CorrelationAlert,
    DailyAuditReport,
    ExecutionState,
    FiiDiiFlow,
    GttOrder,
    GttStatus,
    HistoricalReplay60d,
    Holding,
    LedgerDiffPreview,
    MonteCarloResult,
    NLActionType,
    ParsedExecutionBatch,
    ParsedTradeAction,
    PromoterHoldingSnapshot,
    RiskVerdict,
    SetupOutcome,
    TradeQualityScore,
)


def test_holding_model_valid():
    holding = Holding(
        symbol="TCS",
        quantity=50,
        average_price=3500.0,
        current_price=3650.0,
        hard_stop_price=3300.0,
        sector="Information Technology",
        target_price=3900.0,
        entry_date=date(2026, 11, 1)
    )
    assert holding.symbol == "TCS"
    assert holding.hard_stop_price == 3300.0
    assert holding.sector == "Information Technology"
    assert holding.unrealized_pnl == (3650.0 - 3500.0) * 50
    assert holding.unrealized_pnl_pct == pytest.approx(((3650.0 - 3500.0) / 3500.0) * 100.0)


def test_holding_model_validation_errors():
    # Missing required hard_stop_price
    with pytest.raises(ValidationError):
        Holding(
            symbol="TCS",
            quantity=50,
            average_price=3500.0,
            current_price=3650.0,
            sector="IT"
        )

    # Missing sector
    with pytest.raises(ValidationError):
        Holding(
            symbol="TCS",
            quantity=50,
            average_price=3500.0,
            current_price=3650.0,
            hard_stop_price=3300.0,
            sector=""
        )


def test_gtt_order_model():
    order = GttOrder(
        order_id="GTT-1001",
        symbol="INFY",
        trigger_price=1800.0,
        limit_price=1795.0,
        quantity=100,
        status=GttStatus.ACTIVE
    )
    assert order.status == GttStatus.ACTIVE
    assert order.status.value in ["ACTIVE", "TRIGGERED", "CANCELLED", "EXPIRED"]


def test_execution_state_model():
    state = ExecutionState(
        portfolio_id="PORT-01",
        real_portfolio_value=1250000.0,
        paper_portfolio_value=1050000.0,
        cash_balance=250000.0,
        tax_reserve=35000.0,
        active_positions_count=8
    )
    assert state.real_portfolio_value == 1250000.0
    assert state.tax_reserve == 35000.0


def test_fii_dii_flow_model():
    flow = FiiDiiFlow(
        date=date(2026, 11, 21),
        fii_buy_value=12500.5,
        fii_sell_value=11200.0,
        fii_net_value=1300.5,
        dii_buy_value=9800.0,
        dii_sell_value=8500.0,
        dii_net_value=1300.0,
        source_url="https://nseindia.com/reports/fii-dii",
        content_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )
    assert flow.fii_net_value == 1300.5
    assert len(flow.content_sha256) == 64


def test_promoter_holding_snapshot_model():
    snapshot = PromoterHoldingSnapshot(
        symbol="TATAMOTORS",
        snapshot_date=date(2026, 9, 30),
        promoter_holding_pct=46.36,
        promoter_pledge_pct=1.82
    )
    assert snapshot.promoter_holding_pct == 46.36
    assert snapshot.promoter_pledge_pct == 1.82


def test_candidate_setup_model():
    setup = CandidateSetup(
        setup_id="SETUP-550",
        symbol="BEL",
        strategy_name="VCP_Contraction",
        entry_price=310.0,
        stop_loss=295.0,
        target_price=350.0,
        risk_reward_ratio=2.67,
        setup_score=88.5
    )
    assert setup.risk_reward_ratio == 2.67
    assert setup.setup_score == 88.5


def test_historical_replay_60d_model():
    replay = HistoricalReplay60d(
        symbol="HAL",
        start_date=date(2026, 9, 1),
        end_date=date(2026, 11, 1),
        total_trades=14,
        win_rate_pct=64.28,
        profit_factor=2.45,
        max_drawdown_pct=-4.85,
        cumulative_return_pct=16.8
    )
    assert replay.win_rate_pct == 64.28
    assert replay.max_drawdown_pct <= 0.0


def test_monte_carlo_result_model():
    mc = MonteCarloResult(
        simulations_count=5000,
        horizon_days=60,
        expected_value=1120000.0,
        median_outcome=1115000.0,
        percentile_5=980000.0,
        percentile_95=1280000.0,
        probability_of_drawdown_10pct=0.045
    )
    assert mc.simulations_count == 5000
    assert mc.expected_value == 1120000.0


def test_correlation_alert_model():
    alert = CorrelationAlert(
        alert_id="CORR-01",
        symbol_a="TCS",
        symbol_b="INFY",
        correlation_coefficient=0.88,
        threshold=0.75,
        severity="WARNING"
    )
    assert alert.correlation_coefficient == 0.88


def test_risk_verdict_model():
    verdict = RiskVerdict(
        is_approved=True,
        decision="allow",
        trade_risk_pct=0.85,
        post_trade_weight_pct=18.5,
        reason="Within paper bounds",
        checked_at=datetime.now(timezone.utc)
    )
    assert verdict.decision == "allow"
    assert verdict.is_approved is True


def test_bracket_ticket_model():
    ticket = BracketTicket(
        ticket_id="TICKET-99",
        symbol="LTIM",
        side="BUY",
        quantity=30,
        entry_price=5400.0,
        hard_stop_price=5150.0,
        target_price=6000.0
    )
    assert ticket.hard_stop_price == 5150.0


def test_trade_quality_score_rubric_executed():
    """100-point rubric for EXECUTED setups (max 25 each pillar)."""
    score = TradeQualityScore(
        setup_id="EXEC-01",
        symbol="RELIANCE",
        setup_type=SetupOutcome.EXECUTED,
        trend_score=24.0,
        volume_score=22.5,
        risk_reward_score=23.0,
        catalyst_score=21.0
    )
    assert score.total_score == 90.5
    assert score.setup_type == SetupOutcome.EXECUTED


def test_trade_quality_score_rubric_rejected():
    """100-point rubric for REJECTED setups."""
    score = TradeQualityScore(
        setup_id="REJ-01",
        symbol="PAYTM",
        setup_type=SetupOutcome.REJECTED,
        trend_score=10.0,
        volume_score=12.0,
        risk_reward_score=15.0,
        catalyst_score=8.0,
        rejection_reason="Failed moving average alignment and high promoter pledge filter."
    )
    assert score.total_score == 45.0
    assert score.setup_type == SetupOutcome.REJECTED
    assert "Failed moving average" in score.rejection_reason


def test_daily_audit_report_model():
    report = DailyAuditReport(
        audit_date=date(2026, 11, 21),
        run_id="RUN-20261121-001",
        session_status="COMPLETED",
        real_portfolio_value=1500000.0,
        real_daily_pnl=12500.0,
        paper_portfolio_value=1200000.0,
        paper_daily_pnl=8500.0,
        cash_balance=300000.0,
        tax_reserve=45000.0
    )
    assert "Reply with 'Accepted', 'Kept Same'" in report.mandatory_footer


def test_nl_execution_models():
    # Verify all enum values
    expected_enums = [
        "BUY", "SELL", "SET_STOP_LOSS", "PLACE_GTT", "CANCEL_GTT",
        "CONFIRM_DIVIDEND_CREDIT", "ACCEPTED", "KEPT_SAME"
    ]
    for e in expected_enums:
        assert NLActionType(e).value == e

    action = ParsedTradeAction(
        action_id="act-01",
        action_type=NLActionType.BUY,
        symbol="BHARTIARTL",
        quantity=50,
        price=1600.0,
        stop_loss=1540.0,
        raw_text="buy 50 shares of Airtel at 1600 with stop loss 1540"
    )
    assert action.action_type == NLActionType.BUY

    batch = ParsedExecutionBatch(
        batch_id="batch-nl-001",
        actions=[action],
        source_user_input="Please buy 50 shares of Airtel at 1600 with stop loss 1540"
    )
    assert len(batch.actions) == 1
    assert batch.is_verified is False

    diff = LedgerDiffPreview(
        preview_id="prev-001",
        batch_id=batch.batch_id,
        current_cash=500000.0,
        projected_cash=420000.0,
        diff_summary=["Add 50 BHARTIARTL @ 1600", "Deduct cash ₹80,000"]
    )
    assert diff.projected_cash == 420000.0


def test_exchange_holiday_contract():
    from contracts.models.pydantic_models import ExchangeHoliday, HolidaySessionType

    hol = ExchangeHoliday(
        exchange="NSE",
        holiday_date=date(2026, 1, 26),
        session_type=HolidaySessionType.FULL_CLOSURE,
        description="Republic Day",
        source_url="https://www.nseindia.com/api/holiday-master?type=trading",
        content_sha256="abc123456789",
        is_user_override=False,
    )
    assert hol.exchange == "NSE"
    assert hol.holiday_date == date(2026, 1, 26)
    assert hol.session_type == HolidaySessionType.FULL_CLOSURE
    assert hol.description == "Republic Day"
    assert hol.is_user_override is False



def test_master_spec_contracts_reserved_cash_amfi_governance():
    from contracts.models.pydantic_models import (
        AmfiCapCategory,
        CandidateScore,
        CorporateActionAdjustment,
        GovernanceFlags,
    )

    state = ExecutionState(
        portfolio_id="PORT-02",
        real_portfolio_value=500000.0,
        paper_portfolio_value=100000.0,
        cash_balance=50000.0,
        reserved_cash=12500.0,
    )
    assert state.reserved_cash == 12500.0

    mc = MonteCarloResult(
        simulations_count=10000,
        horizon_days=60,
        expected_value=1100000.0,
        median_outcome=1090000.0,
        percentile_5=950000.0,
        percentile_95=1250000.0,
        probability_of_drawdown_10pct=0.05,
        mae_r=-0.65,
        mfe_r=1.85,
        max_drawdown_pct=-6.4,
    )
    assert mc.mae_r == -0.65
    assert mc.mfe_r == 1.85
    assert mc.max_drawdown_pct == -6.4

    cs = CandidateScore(
        symbol="PERSISTENT",
        sector="Information Technology",
        cap_category=AmfiCapCategory.MID_CAP,
        amfi_rank=105,
        engine="Emerging Leaders",
        fundamental_20=17.0,
        earnings_15=13.0,
        technical_20=18.0,
        relative_strength_15=14.0,
        volume_delivery_10=8.5,
        sector_momentum_10=8.0,
        risk_liquidity_10=8.5,
        delivery_pct=62.5,
    )
    assert cs.total_score == 87.0
    assert cs.conviction_tier == "HIGH CONVICTION"

    ca = CorporateActionAdjustment(
        symbol="RELIANCE",
        action_type="BONUS",
        ex_date=date(2026, 10, 28),
        ratio="1:1",
        adjustment_factor=0.5,
        details="1:1 Bonus Issue",
        source_url="https://www.nseindia.com/companies-listing/corporate-filings-actions?symbol=RELIANCE",
        content_sha256="a" * 64,
    )
    assert ca.adjustment_factor == 0.5

    gf = GovernanceFlags(
        symbol="XYZ",
        surveillance_status="ASM_STAGE_1",
        source_url="https://www.nseindia.com/get-quotes/equity?symbol=XYZ",
        content_sha256="b" * 64,
    )
    assert gf.has_red_flags is True

    rep = DailyAuditReport(
        audit_date=date(2026, 11, 20),
        run_id="RUN-TEST-01",
        real_portfolio_value=500000.0,
        real_daily_pnl=2500.0,
        paper_portfolio_value=100000.0,
        paper_daily_pnl=500.0,
        cash_balance=50000.0,
        reserved_cash=12500.0,
        paper_reserved_cash=5000.0,
        candidate_scores=[cs],
        corporate_actions=[ca],
        governance_flags=[gf],
        skill_execution_status={"trader-scanner": "EXECUTED", "trader-news": "UNAVAILABLE_OFFLINE"},
    )
    assert rep.skill_execution_status["trader-news"] == "UNAVAILABLE_OFFLINE"
