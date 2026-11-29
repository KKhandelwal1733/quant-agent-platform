"""
Pydantic v2 data models for quantitative trading platform.
Enforces strict typing, field constraints, and JSON schema compatibility.
"""
import datetime as _dt
from datetime import date as dt_date, datetime as dt_datetime, timezone as dt_timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
import uuid
from pydantic import BaseModel, Field, field_validator, model_validator


class GttStatus(str, Enum):
    ACTIVE = "ACTIVE"
    TRIGGERED = "TRIGGERED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class NLActionType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    SET_STOP_LOSS = "SET_STOP_LOSS"
    PLACE_GTT = "PLACE_GTT"
    CANCEL_GTT = "CANCEL_GTT"
    CONFIRM_DIVIDEND_CREDIT = "CONFIRM_DIVIDEND_CREDIT"
    ACCEPTED = "ACCEPTED"
    KEPT_SAME = "KEPT_SAME"


class OrderTimingStatus(str, Enum):
    FILLED_AT_CLOSE = "FILLED_AT_CLOSE"
    QUEUED_NEXT_OPEN = "QUEUED_NEXT_OPEN"


class SetupOutcome(str, Enum):
    EXECUTED = "EXECUTED"
    REJECTED = "REJECTED"


class HolidaySessionType(str, Enum):
    FULL_CLOSURE = "FULL_CLOSURE"
    SPECIAL_SESSION = "SPECIAL_SESSION"


class AmfiCapCategory(str, Enum):
    LARGE_CAP = "LARGE_CAP"    # AMFI Rank 1-100
    MID_CAP = "MID_CAP"        # AMFI Rank 101-250
    SMALL_CAP = "SMALL_CAP"    # AMFI Rank 251+


class ExchangeHoliday(BaseModel):
    exchange: str = Field(default="NSE", description="Exchange code, e.g. NSE, BSE")
    holiday_date: dt_date = Field(..., description="Date of holiday or special trading session")
    session_type: HolidaySessionType = Field(default=HolidaySessionType.FULL_CLOSURE, description="Closure type: FULL_CLOSURE or SPECIAL_SESSION")
    description: str = Field(..., description="Holiday name or reason, e.g. Republic Day")
    source_url: Optional[str] = Field(None, description="Source URL where holiday was scraped/verified")
    content_sha256: Optional[str] = Field(None, description="SHA256 of official holiday source content")
    is_user_override: bool = Field(default=False, description="Whether record was manually entered or overridden by user")
    updated_at: Optional[dt_datetime] = Field(None, description="Timestamp of last update")


class Holding(BaseModel):
    symbol: str = Field(..., description="NSE/BSE trading ticker symbol, e.g., 'TCS'")
    quantity: int = Field(..., gt=0, description="Total active shares held")
    average_price: float = Field(..., gt=0.0, description="Volume-weighted average entry price")
    current_price: float = Field(..., gt=0.0, description="Latest market or closing price")
    hard_stop_price: float = Field(..., gt=0.0, description="Non-negotiable catastrophic stop loss price")
    sector: str = Field(..., min_length=1, description="Industry sector classification")
    target_price: Optional[float] = Field(None, gt=0.0, description="Target take-profit price")
    unrealized_pnl: Optional[float] = Field(None, description="Mark-to-market unrealized P&L in currency")
    unrealized_pnl_pct: Optional[float] = Field(None, description="Unrealized P&L percentage")
    entry_date: Optional[dt_date] = Field(None, description="Date position was initiated")
    last_updated: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))

    @model_validator(mode="after")
    def compute_mtm(self) -> "Holding":
        if self.unrealized_pnl is None:
            self.unrealized_pnl = (self.current_price - self.average_price) * self.quantity
        if self.unrealized_pnl_pct is None and self.average_price > 0:
            self.unrealized_pnl_pct = ((self.current_price - self.average_price) / self.average_price) * 100.0
        return self


class GttOrder(BaseModel):
    order_id: str = Field(..., description="Unique GTT order identifier")
    symbol: str = Field(..., description="Trading ticker symbol")
    trigger_price: float = Field(..., gt=0.0, description="Price level that triggers order placement")
    limit_price: float = Field(..., gt=0.0, description="Execution limit price")
    quantity: int = Field(..., gt=0, description="Order quantity")
    order_type: str = Field(default="SELL", description="Order direction or type: BUY, SELL, OCO")
    status: GttStatus = Field(default=GttStatus.ACTIVE, description="Current GTT order status")
    created_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))
    triggered_at: Optional[dt_datetime] = Field(None, description="Timestamp when trigger was reached")
    notes: Optional[str] = Field(None, description="Audit note or strategy tag")


class ExecutionState(BaseModel):
    portfolio_id: str = Field(default="default_portfolio", description="Portfolio tracking ID")
    real_portfolio_value: float = Field(..., ge=0.0, description="Current live portfolio equity")
    paper_portfolio_value: float = Field(..., ge=0.0, description="Current paper portfolio equity")
    cash_balance: float = Field(..., ge=0.0, description="Available unallocated liquid cash")
    reserved_cash: float = Field(default=0.0, ge=0.0, description="Cash reserved for pending/queued orders")
    tax_reserve: float = Field(default=0.0, ge=0.0, description="Withheld short-term capital gains tax buffer")
    active_positions_count: int = Field(default=0, ge=0, description="Number of currently held positions")
    last_synced_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))


class FiiDiiFlow(BaseModel):
    date: dt_date = Field(..., description="Trade date for reported flows")
    fii_buy_value: float = Field(..., ge=0.0, description="FII gross purchases in crores")
    fii_sell_value: float = Field(..., ge=0.0, description="FII gross sales in crores")
    fii_net_value: float = Field(..., description="FII net institutional flow in crores")
    dii_buy_value: float = Field(..., ge=0.0, description="DII gross purchases in crores")
    dii_sell_value: float = Field(..., ge=0.0, description="DII gross sales in crores")
    dii_net_value: float = Field(..., description="DII net institutional flow in crores")
    source_url: str = Field(..., description="Verified primary source URL from exchange")
    content_sha256: str = Field(..., min_length=64, max_length=64, description="SHA-256 hash of raw exchange response")


class PromoterHoldingSnapshot(BaseModel):
    symbol: str = Field(..., description="Company ticker symbol")
    snapshot_date: dt_date = Field(..., description="Filing or snapshot quarter/date")
    promoter_holding_pct: float = Field(..., ge=0.0, le=100.0, description="Promoter equity holding percentage")
    promoter_pledge_pct: float = Field(..., ge=0.0, le=100.0, description="Percentage of promoter shares pledged")
    institutional_holding_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    retail_holding_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    source_url: Optional[str] = Field(None, description="Regulatory filing URL")
    content_sha256: Optional[str] = Field(None, min_length=64, max_length=64, description="SHA-256 hash of filing")


class CandidateSetup(BaseModel):
    setup_id: str = Field(..., description="Unique setup candidate identifier")
    symbol: str = Field(..., description="Target ticker symbol")
    strategy_name: str = Field(..., description="Strategy identifier, e.g. VCP_Breakout")
    entry_price: float = Field(..., gt=0.0, description="Calculated trigger entry price")
    stop_loss: float = Field(..., gt=0.0, description="Technical stop loss price")
    target_price: float = Field(..., gt=0.0, description="Technical target price")
    risk_reward_ratio: float = Field(..., gt=0.0, description="Calculated risk-reward multiple")
    timeframe: str = Field(default="DAILY", description="Chart timeframe: DAILY, WEEKLY")
    setup_score: float = Field(..., ge=0.0, le=100.0, description="Quant score between 0 and 100")
    detected_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))
    status: str = Field(default="PENDING", description="Status: PENDING, APPROVED, REJECTED, EXECUTED")


class HistoricalReplay60d(BaseModel):
    symbol: str = Field(..., description="Ticker symbol")
    start_date: dt_date = Field(..., description="Replay start date")
    end_date: dt_date = Field(..., description="Replay end date")
    total_trades: int = Field(..., ge=0, description="Number of historical setups triggered")
    win_rate_pct: float = Field(..., ge=0.0, le=100.0, description="Percentage of winning trades")
    profit_factor: float = Field(..., ge=0.0, description="Gross profits divided by gross losses")
    max_drawdown_pct: float = Field(..., le=0.0, description="Maximum historical peak-to-trough drawdown pct")
    cumulative_return_pct: float = Field(..., description="Cumulative return over 60-day period")
    replay_summary: str = Field(default="", description="Summary of replay metrics and edge stability")


class MonteCarloResult(BaseModel):
    simulations_count: int = Field(default=1000, gt=0, description="Number of Monte Carlo paths generated")
    horizon_days: int = Field(default=60, gt=0, description="Simulation horizon in calendar/trading days")
    expected_value: float = Field(..., description="Deterministic expected portfolio value at horizon")
    median_outcome: float = Field(..., description="50th percentile simulated outcome")
    percentile_5: float = Field(..., description="5th percentile conservative downside boundary")
    percentile_95: float = Field(..., description="95th percentile optimistic upside boundary")
    probability_of_drawdown_10pct: float = Field(..., ge=0.0, le=1.0, description="Probability of experiencing >10% drawdown")
    mae_r: float = Field(default=0.0, description="Maximum Adverse Excursion in R-multiples across simulated paths")
    mfe_r: float = Field(default=0.0, ge=0.0, description="Maximum Favorable Excursion in R-multiples across simulated paths")
    max_drawdown_pct: float = Field(default=0.0, le=0.0, description="Simulated maximum peak-to-trough drawdown percentage")
    sharpe_ratio_distribution: Dict[str, float] = Field(default_factory=dict, description="Sharpe ratio percentiles")


class CorrelationAlert(BaseModel):
    alert_id: str = Field(..., description="Unique alert identifier")
    symbol_a: str = Field(..., description="First ticker symbol")
    symbol_b: str = Field(..., description="Second ticker symbol")
    correlation_coefficient: float = Field(..., ge=-1.0, le=1.0, description="Pearson correlation coefficient")
    threshold: float = Field(default=0.75, ge=-1.0, le=1.0, description="Exceeded threshold")
    severity: str = Field(default="WARNING", description="Severity level: INFO, WARNING, CRITICAL")
    detected_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))


class RiskVerdict(BaseModel):
    is_approved: bool = Field(..., description="True if order satisfies all risk bounds")
    decision: str = Field(..., description="'allow', 'deny', or 'ask'")
    trade_risk_pct: float = Field(..., ge=0.0, description="Trade risk as percentage of equity")
    post_trade_weight_pct: float = Field(..., ge=0.0, description="Single stock weight after order execution")
    reason: str = Field(..., description="Audit reason or violation explanation")
    checked_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))


class BracketTicket(BaseModel):
    ticket_id: str = Field(..., description="Unique bracket order ticket ID")
    symbol: str = Field(..., description="Ticker symbol")
    side: str = Field(..., description="BUY or SELL")
    quantity: int = Field(..., gt=0, description="Number of shares")
    entry_order_type: str = Field(default="LIMIT", description="MARKET, LIMIT, STOP_LIMIT")
    entry_price: float = Field(..., gt=0.0, description="Target limit entry price")
    hard_stop_price: float = Field(..., gt=0.0, description="Mandatory protective hard stop")
    target_price: float = Field(..., gt=0.0, description="Profit booking target price")
    trailing_stop_offset: Optional[float] = Field(None, gt=0.0, description="ATR-based trailing offset")
    created_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))


class TradeQualityScore(BaseModel):
    """
    100-Point Trade Quality Scoring Rubric.
    Covers both EXECUTED and REJECTED setups across 4 pillars:
    - Trend (max 25.0)
    - Volume (max 25.0)
    - Risk-Reward (max 25.0)
    - Catalyst (max 25.0)
    """
    setup_id: str = Field(..., description="Identifier of candidate or executed trade setup")
    symbol: str = Field(..., description="Company ticker symbol")
    setup_type: SetupOutcome = Field(..., description="Outcome category: EXECUTED or REJECTED")
    trend_score: float = Field(..., ge=0.0, le=25.0, description="Trend strength, moving averages alignment (0-25)")
    volume_score: float = Field(..., ge=0.0, le=25.0, description="Institutional volume expansion and contraction (0-25)")
    risk_reward_score: float = Field(..., ge=0.0, le=25.0, description="Risk-reward ratio and stop tightness (0-25)")
    catalyst_score: float = Field(..., ge=0.0, le=25.0, description="Fundamental / quarterly earnings / sectoral catalyst (0-25)")
    total_score: float = Field(default=0.0, ge=0.0, le=100.0, description="Aggregate score out of 100")
    rejection_reason: Optional[str] = Field(None, description="Specific filter that triggered rejection (if REJECTED)")
    evaluator_notes: Optional[str] = Field(None, description="Detailed notes on rubric scoring")
    scored_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))

    @model_validator(mode="after")
    def compute_total(self) -> "TradeQualityScore":
        calculated = self.trend_score + self.volume_score + self.risk_reward_score + self.catalyst_score
        self.total_score = round(calculated, 2)
        if self.setup_type == SetupOutcome.REJECTED and not self.rejection_reason:
            self.rejection_reason = "Rejected due to low composite rubric score (<70.0) or hard filter violation."
        return self


class CandidateScore(BaseModel):
    """
    100-Point NSE-Wide Opportunity Radar Scoring Breakdown.
    Components:
    - fundamental_20 (0-20)
    - earnings_15 (0-15)
    - technical_20 (0-20)
    - relative_strength_15 (0-15)
    - volume_delivery_10 (0-10)
    - sector_momentum_10 (0-10)
    - risk_liquidity_10 (0-10)
    """
    symbol: str = Field(..., description="NSE/BSE trading ticker symbol")
    sector: str = Field(default="GENERAL", description="Industry sector")
    cap_category: AmfiCapCategory = Field(default=AmfiCapCategory.LARGE_CAP, description="AMFI market-cap category")
    amfi_rank: Optional[int] = Field(None, ge=1, description="AMFI 6-month average market cap rank")
    engine: Optional[str] = Field(None, description="Discovery engine: Fundamental Growth, Technical Breakouts, Emerging Leaders, Mean Reversion")
    fundamental_20: float = Field(..., ge=0.0, le=20.0, description="Fundamental quality score (0-20)")
    earnings_15: float = Field(..., ge=0.0, le=15.0, description="Earnings momentum score (0-15)")
    technical_20: float = Field(..., ge=0.0, le=20.0, description="Technical setup score (0-20)")
    relative_strength_15: float = Field(..., ge=0.0, le=15.0, description="Relative strength score (0-15)")
    volume_delivery_10: float = Field(..., ge=0.0, le=10.0, description="Volume & delivery % score (0-10)")
    sector_momentum_10: float = Field(..., ge=0.0, le=10.0, description="Sector momentum score (0-10)")
    risk_liquidity_10: float = Field(..., ge=0.0, le=10.0, description="Risk & liquidity score (0-10)")
    total_score: float = Field(default=0.0, ge=0.0, le=100.0, description="Composite 100-point score")
    conviction_tier: str = Field(default="REJECT", description="85-100 HIGH CONVICTION, 75-84 STRONG, 65-74 WATCHLIST, <65 REJECT")
    delivery_pct: Optional[float] = Field(None, ge=0.0, le=100.0, description="Delivery percentage")
    source_url: Optional[str] = Field(None, description="Primary data source URL")
    content_sha256: Optional[str] = Field(None, min_length=64, max_length=64, description="SHA-256 hash of payload")

    @model_validator(mode="after")
    def compute_score_and_tier(self) -> "CandidateScore":
        total = (
            self.fundamental_20
            + self.earnings_15
            + self.technical_20
            + self.relative_strength_15
            + self.volume_delivery_10
            + self.sector_momentum_10
            + self.risk_liquidity_10
        )
        self.total_score = round(total, 2)
        if self.total_score >= 85.0:
            self.conviction_tier = "HIGH CONVICTION"
        elif self.total_score >= 75.0:
            self.conviction_tier = "STRONG"
        elif self.total_score >= 65.0:
            self.conviction_tier = "WATCHLIST"
        else:
            self.conviction_tier = "REJECT"
        return self


class CorporateActionAdjustment(BaseModel):
    symbol: str = Field(..., description="Company ticker symbol")
    action_type: str = Field(..., description="SPLIT, BONUS, RIGHTS, MERGER, DEMERGER, DIVIDEND")
    ex_date: dt_date = Field(..., description="Ex-date of corporate action")
    ratio: Optional[str] = Field(None, description="Action ratio, e.g. 2:1, 1:1")
    adjustment_factor: float = Field(default=1.0, gt=0.0, description="Price/quantity adjustment multiplier")
    details: str = Field(default="", description="Corporate action details")
    source_url: str = Field(..., description="Verified primary source URL")
    content_sha256: str = Field(..., min_length=64, max_length=64, description="SHA-256 hash of source content")


class GovernanceFlags(BaseModel):
    symbol: str = Field(..., description="Company ticker symbol")
    auditor_qualifications: List[str] = Field(default_factory=list, description="Auditor qualification / emphasis of matter flags")
    related_party_transactions_flagged: bool = Field(default=False, description="Flagged material RPTs")
    rpt_details: Optional[str] = Field(None, description="Details on flagged related party transactions")
    litigation_alerts: List[str] = Field(default_factory=list, description="Material litigation or regulatory notices")
    dilution_risk: bool = Field(default=False, description="Pending equity dilution / QIP / warrant overhang")
    dilution_details: Optional[str] = Field(None, description="Dilution risk details")
    surveillance_status: str = Field(default="NONE", description="ASM/GSM surveillance status, e.g. NONE, ASM_STAGE_1, GSM_STAGE_1")
    has_red_flags: bool = Field(default=False, description="True if any governance or surveillance flag is active")
    source_url: str = Field(..., description="Verified primary source URL")
    content_sha256: str = Field(..., min_length=64, max_length=64, description="SHA-256 hash of source content")

    @model_validator(mode="after")
    def evaluate_red_flags(self) -> "GovernanceFlags":
        if (
            self.auditor_qualifications
            or self.related_party_transactions_flagged
            or self.litigation_alerts
            or self.dilution_risk
            or (self.surveillance_status and self.surveillance_status.upper() != "NONE")
        ):
            self.has_red_flags = True
        return self


class DailyAuditReport(BaseModel):
    audit_date: dt_date = Field(..., description="Date of the audit run")
    run_id: str = Field(..., description="Unique execution run identifier")
    session_status: str = Field(default="COMPLETED", description="Audit status")
    real_portfolio_value: float = Field(..., ge=0.0)
    real_daily_pnl: float = Field(...)
    paper_portfolio_value: float = Field(..., ge=0.0)
    paper_daily_pnl: float = Field(...)
    holdings: List[Holding] = Field(default_factory=list)
    active_gtt_orders: List[GttOrder] = Field(default_factory=list)
    cash_balance: float = Field(..., ge=0.0)
    reserved_cash: float = Field(default=0.0, ge=0.0)
    paper_reserved_cash: float = Field(default=0.0, ge=0.0)
    tax_reserve: float = Field(default=0.0, ge=0.0)
    quality_scores: List[TradeQualityScore] = Field(default_factory=list)
    recommended_orders: List[BracketTicket] = Field(default_factory=list)
    # Sections A-J structured payloads
    market_overview: Dict[str, Any] = Field(default_factory=dict, description="Section A: Market Overview")
    opportunity_radar: Dict[str, Any] = Field(default_factory=dict, description="Section E: NSE-Wide Opportunity Radar")
    paper_execution_report: Dict[str, Any] = Field(default_factory=dict, description="Section G: Paper Execution Report")
    self_audit_summary: Dict[str, Any] = Field(default_factory=dict, description="Section H: Daily Agent Self-Audit")
    data_quality_verification: Dict[str, Any] = Field(default_factory=dict, description="Section I: Data Quality & Verification")
    next_session_action_plan: List[str] = Field(default_factory=list, description="Section J: Next-Session Action Plan")
    candidate_scores: List[CandidateScore] = Field(default_factory=list)
    corporate_actions: List[CorporateActionAdjustment] = Field(default_factory=list)
    governance_flags: List[GovernanceFlags] = Field(default_factory=list)
    skill_execution_status: Dict[str, str] = Field(
        default_factory=dict,
        description="Explicit skill execution/availability status without fabricating unavailable skills",
    )
    mandatory_footer: str = Field(
        default="Did you execute today's recommended trade(s), modify any quantities/prices, or keep all holdings the same? Reply with 'Accepted', 'Kept Same', or your exact trade details so I can sync Live_Portfolio_Master_Tracker on your next run."
    )


# --- Natural Language (NL) Two-Phase Execution Models ---

class ParsedTradeAction(BaseModel):
    action_id: str = Field(
        default_factory=lambda: f"act-{uuid.uuid4().hex[:8]}",
        description="Unique action ID within the batch",
    )
    action_type: NLActionType = Field(..., description="Parsed user intent: BUY, SELL, SET_STOP_LOSS, etc.")
    symbol: Optional[str] = Field(None, description="Target stock symbol")
    quantity: Optional[int] = Field(None, gt=0, description="Quantity of shares")
    price: Optional[float] = Field(None, gt=0.0, description="Target limit price")
    stop_loss: Optional[float] = Field(None, gt=0.0, description="Specified stop loss price")
    trigger_price: Optional[float] = Field(None, gt=0.0, description="Specified GTT trigger price")
    target_price: Optional[float] = Field(None, gt=0.0, description="Specified take-profit price")
    amount: Optional[float] = Field(None, gt=0.0, description="Dividend or cash credit amount in INR")
    notes: Optional[str] = Field(None, description="Discretionary context or reasoning")
    raw_text: str = Field(default="", description="Original natural language sentence segment")


class ParsedLedgerIntake(BaseModel):
    is_quick_confirm: bool = Field(
        default=False,
        description="True when user replies with Accepted, Kept Same, no changes, or hold all.",
    )
    quick_confirm_type: Optional[Literal["ACCEPTED", "KEPT_SAME"]] = Field(
        default=None,
        description="Quick confirmation type if is_quick_confirm is True; otherwise None.",
    )
    actions: List[ParsedTradeAction] = Field(
        default_factory=list,
        description="List of discrete parsed trade or ledger actions.",
    )
    clarification_question: Optional[str] = Field(
        default=None,
        description="Clarifying question if required fields (symbol, quantity, price, or holding) are missing.",
    )


class ParsedOnboardingHolding(BaseModel):
    symbol: str = Field(..., description="Uppercase NSE ticker symbol, e.g. INFY, TCS, HDFCBANK")
    quantity: int = Field(..., gt=0, description="Number of shares held")
    average_price: float = Field(..., ge=0.0, description="Average buy price per share")
    current_price: Optional[float] = Field(None, ge=0.0, description="Current market price if stated")
    hard_stop_price: float = Field(default=0.0, ge=0.0, description="Hard stop loss price; 0 if not stated")
    sector: str = Field(default="GENERAL", description="Industry sector; default GENERAL")


class ParsedOnboardingPortfolio(BaseModel):
    holdings: List[ParsedOnboardingHolding] = Field(default_factory=list)
    liquid_cash: float = Field(default=0.0, ge=0.0, description="Available liquid cash in INR")
    watchlist: List[str] = Field(default_factory=list, description="Watchlist NSE ticker symbols")


class ParsedExecutionBatch(BaseModel):
    batch_id: str = Field(..., description="Unique batch UUID")
    actions: List[ParsedTradeAction] = Field(..., description="List of discrete parsed trade actions")
    source_user_input: str = Field(..., description="Raw human instruction received")
    created_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))
    hitl_token: Optional[str] = Field(None, description="Cryptographic HMAC-SHA256 signature when authorized")
    is_verified: bool = Field(default=False, description="True once approved by human supervisor")


class LedgerDiffPreview(BaseModel):
    preview_id: str = Field(..., description="Diff preview identifier")
    batch_id: str = Field(..., description="Associated execution batch ID")
    current_holdings: List[Dict[str, Any]] = Field(default_factory=list)
    projected_holdings: List[Dict[str, Any]] = Field(default_factory=list)
    current_cash: float = Field(..., ge=0.0)
    projected_cash: float = Field(..., ge=0.0)
    projected_tax_reserve: float = Field(default=0.0, ge=0.0)
    diff_summary: List[str] = Field(default_factory=list, description="Human-readable summary of proposed mutations")
    generated_at: dt_datetime = Field(default_factory=lambda: dt_datetime.now(dt_timezone.utc))
