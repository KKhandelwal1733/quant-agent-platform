"""
Pydantic v2 validation models for ledger_mcp FastMCP server.
Strict typing, explicit field constraints, and deterministic structures.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

try:
    from contracts.models.pydantic_models import (
        LedgerDiffPreview,
        Holding,
        GttOrder,
        TradeQualityScore,
        DailyAuditReport,
        ParsedTradeAction,
    )
except ImportError:
    class LedgerDiffPreview(BaseModel):  # type: ignore[no-redef]
        preview_id: str
        batch_id: str
        current_holdings: List[Dict[str, Any]] = Field(default_factory=list)
        projected_holdings: List[Dict[str, Any]] = Field(default_factory=list)
        current_cash: float = Field(..., ge=0.0)
        projected_cash: float = Field(..., ge=0.0)
        projected_tax_reserve: float = Field(default=0.0, ge=0.0)
        diff_summary: List[str] = Field(default_factory=list)
        generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ActionSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class ChargesBreakdown(BaseModel):
    """Deterministic Indian statutory charges for an order leg."""
    side: ActionSide = Field(..., description="Trade side: BUY or SELL")
    qty: int = Field(..., gt=0, description="Share quantity")
    price: float = Field(..., gt=0.0, description="Price per share")
    turnover: float = Field(..., ge=0.0, description="Gross turnover (qty * price)")
    brokerage: float = Field(..., ge=0.0, description="Brokerage (0.03% or ₹20 cap)")
    stt: float = Field(..., ge=0.0, description="Securities Transaction Tax (0.025% sell-side)")
    exchange_txn: float = Field(..., ge=0.0, description="Exchange transaction charge (0.00345%)")
    gst: float = Field(..., ge=0.0, description="GST (18% on brokerage + exchange txn)")
    sebi_fee: float = Field(..., ge=0.0, description="SEBI fee (0.0001%)")
    stamp_duty: float = Field(..., ge=0.0, description="Stamp duty (0.015% buy-side)")
    total_charges: float = Field(..., ge=0.0, description="Sum of all statutory charges")
    net_amount: float = Field(..., ge=0.0, description="Total cash impact (turnover +/- charges)")


class BatchActionItem(BaseModel):
    """Individual trade action in an execution batch."""
    symbol: str = Field(..., min_length=1, description="Ticker symbol")
    side: ActionSide = Field(..., description="BUY or SELL")
    quantity: int = Field(..., gt=0, description="Share quantity")
    price: float = Field(..., gt=0.0, description="Execution limit price")
    stop_loss: Optional[float] = Field(None, gt=0.0, description="Hard stop price")
    target_price: Optional[float] = Field(None, gt=0.0, description="Target take-profit price")
    notes: Optional[str] = Field(None, description="Action rationale or strategy tag")

    @field_validator("symbol")
    @classmethod
    def sanitize_symbol(cls, v: str) -> str:
        s = v.strip().upper()
        if not s:
            raise ValueError("Symbol cannot be empty")
        return s


class PreviewExecutionBatchRequest(BaseModel):
    actions: List[BatchActionItem] = Field(..., min_length=1, description="List of trade actions")
    raw_user_text: str = Field(..., min_length=1, description="Raw input prompt from user")


class PreviewExecutionBatchResponse(BaseModel):
    batch_id: str = Field(..., description="UUID of pending batch")
    diff_preview: LedgerDiffPreview = Field(..., description="Projected ledger diff")
    charges_breakdown: List[ChargesBreakdown] = Field(..., description="Per-action charges breakdown")
    warnings: List[str] = Field(default_factory=list, description="Validation warnings or notifications")


class PaperOrderInput(BaseModel):
    """Input payload for simulated paper order submission."""
    symbol: str = Field(..., min_length=1, description="Ticker symbol")
    side: ActionSide = Field(..., description="BUY or SELL")
    quantity: int = Field(..., gt=0, description="Quantity")
    price: float = Field(..., gt=0.0, description="Entry price")
    stop_loss: float = Field(..., gt=0.0, description="Stop loss level")
    target_price: Optional[float] = Field(None, gt=0.0, description="Target take-profit price")
    is_pre_close: Optional[bool] = Field(None, description="True if signal formed pre-close")
    order_timing_status: Optional[str] = Field(None, description="Explicit FILLED_AT_CLOSE or QUEUED_NEXT_OPEN")
    risk_pct_at_entry: float = Field(default=0.01, ge=0.0, le=1.0)
    post_trade_weight_pct: float = Field(default=0.05, ge=0.0, le=1.0)

    @field_validator("symbol")
    @classmethod
    def sanitize_symbol(cls, v: str) -> str:
        return v.strip().upper()


class PaperOrderResponse(BaseModel):
    paper_order_id: str
    symbol: str
    side: str
    quantity: int
    price: float
    order_timing_status: str
    message: str


class SettleQueuedOrdersResponse(BaseModel):
    settled_count: int
    settled_orders: List[Dict[str, Any]]
    message: str


class CommitExecutionBatchRequest(BaseModel):
    batch_id: str = Field(..., min_length=1)
    hitl_token: str = Field(..., min_length=1)


class CommitExecutionBatchResponse(BaseModel):
    status: str
    batch_id: str
    executed_trades: List[Dict[str, Any]] = Field(default_factory=list)
    message: str


class RecordDailyRunArtifactsRequest(BaseModel):
    run_id: str = Field(..., min_length=1)
    report: Dict[str, Any]
    quality_scores: List[Dict[str, Any]] = Field(default_factory=list)
    missed_opps: List[Dict[str, Any]] = Field(default_factory=list)


class RecordDailyRunArtifactsResponse(BaseModel):
    run_id: str
    audit_run_status: str
    quality_scores_count: int
    missed_opps_count: int
    message: str


class PortfolioSnapshotResponse(BaseModel):
    account_type: str
    holdings: List[Dict[str, Any]]
    cash: Optional[Dict[str, Any]]
    active_gtts: List[Dict[str, Any]]


class CashAndTaxStateResponse(BaseModel):
    portfolio_id: str
    liquid_cash: float
    stcg_tax_reserve: float
    total_equity: float
    last_synced_at: Optional[datetime] = None
