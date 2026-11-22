"""Indian statutory charges calculator — pure deterministic arithmetic.

Covers Zerodha-style equity delivery charges:
  Brokerage, STT, Exchange Txn, GST, SEBI fee, Stamp Duty.
"""

from __future__ import annotations

import math


def calculate_charges(side: str, qty: int, price: float) -> dict:
    """Compute all Indian statutory charges for an equity delivery order.

    Args:
        side: "BUY" or "SELL" (case-insensitive).
        qty: Number of shares.
        price: Price per share in ₹.

    Returns:
        Dict with turnover, each charge component, total_charges, and net_amount.
    """
    side = side.upper()
    if side not in ("BUY", "SELL"):
        raise ValueError(f"side must be 'BUY' or 'SELL', got '{side}'")
    if qty <= 0:
        raise ValueError("qty must be positive")
    if price <= 0.0:
        raise ValueError("price must be positive")

    turnover = float(qty) * price

    # Brokerage: 0.03% or ₹20 per order, whichever is lower
    brokerage = min(turnover * 0.0003, 20.0)

    # STT: 0.025% on sell-side turnover only (delivery)
    stt = turnover * 0.00025 if side == "SELL" else 0.0

    # Exchange transaction charges: 0.00345% on turnover
    exchange_txn = turnover * 0.0000345

    # GST: 18% on (brokerage + exchange txn charges)
    gst = (brokerage + exchange_txn) * 0.18

    # SEBI turnover fee: 0.0001% (₹10 per crore)
    sebi_fee = turnover * 0.000001

    # Stamp duty: 0.015% on buy-side turnover only
    stamp_duty = turnover * 0.00015 if side == "BUY" else 0.0

    total_charges = brokerage + stt + exchange_txn + gst + sebi_fee + stamp_duty

    # Net amount: BUY pays turnover + charges, SELL receives turnover - charges
    if side == "BUY":
        net_amount = turnover + total_charges
    else:
        net_amount = turnover - total_charges

    return {
        "side": side,
        "qty": qty,
        "price": price,
        "turnover": round(turnover, 2),
        "brokerage": round(brokerage, 2),
        "stt": round(stt, 2),
        "exchange_txn": round(exchange_txn, 2),
        "gst": round(gst, 2),
        "sebi_fee": round(sebi_fee, 2),
        "stamp_duty": round(stamp_duty, 2),
        "total_charges": round(total_charges, 2),
        "net_amount": round(net_amount, 2),
    }


def round_trip_charges_pct(price: float) -> float:
    """Estimate round-trip charges as a percentage of turnover.

    Uses a representative single-lot calculation to get the percentage.
    For large orders where brokerage is capped at ₹20, actual pct will be lower.
    """
    buy = calculate_charges("BUY", 1, price)
    sell = calculate_charges("SELL", 1, price)
    total = buy["total_charges"] + sell["total_charges"]
    turnover = price  # single share
    return (total / turnover) * 100.0 if turnover > 0 else 0.0
