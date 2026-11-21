#!/usr/bin/env python3
"""
PreToolUse Hook: check_risk_bounds.py
Enforces risk limits for paper execution orders:
- Trade risk must not exceed 1.0% of paper equity.
- Post-trade single-stock weight must not exceed 25.0% of paper equity.
Outputs camelCase JSON: {"decision": "allow" | "deny", "reason": "..."}
"""
import sys
import json


def evaluate_risk_bounds(input_data: dict) -> dict:
    tool_call = input_data.get("toolCall", {})
    args = tool_call.get("args", {})

    # Support nested order dict or flat args
    order = args.get("order") if isinstance(args.get("order"), dict) else args

    try:
        symbol = order.get("symbol", "UNKNOWN")
        side = str(order.get("side", "BUY")).upper()
        quantity = float(order.get("quantity", 0))
        price = float(order.get("price", 0))
        paper_equity = float(order.get("paperEquity") or order.get("paper_equity") or 0)
        current_pos_val = float(order.get("currentPositionValue") or order.get("current_position_value") or 0)

        # Stop loss or explicit trade risk
        stop_loss_val = order.get("stopLoss") or order.get("stop_loss") or order.get("hardStopPrice") or order.get("hard_stop_price")
        explicit_risk = order.get("tradeRisk") or order.get("trade_risk")
    except (TypeError, ValueError) as err:
        return {
            "decision": "deny",
            "reason": f"Invalid parameter format in order risk evaluation: {str(err)}"
        }

    if paper_equity <= 0:
        return {
            "decision": "deny",
            "reason": "Missing or non-positive paper equity value for risk assessment."
        }

    if quantity <= 0 or price <= 0:
        return {
            "decision": "deny",
            "reason": f"Invalid order price ({price}) or quantity ({quantity})."
        }

    # 1. Trade Risk Check (Max 1.0% of paper equity)
    if explicit_risk is not None:
        trade_risk = float(explicit_risk)
    elif stop_loss_val is not None:
        stop_loss = float(stop_loss_val)
        trade_risk = abs(price - stop_loss) * quantity
    else:
        # Without stop loss or explicit risk, risk is entire position
        trade_risk = price * quantity

    max_allowed_risk = paper_equity * 0.010000001
    risk_pct = (trade_risk / paper_equity) * 100.0

    if trade_risk > max_allowed_risk:
        return {
            "decision": "deny",
            "reason": f"Trade risk ({risk_pct:.2f}%) exceeds maximum allowable 1.0% of paper equity (risk: {trade_risk:.2f}, equity: {paper_equity:.2f})."
        }

    # 2. Single-Stock Weight Check (Max 25.0% of paper equity)
    order_val = price * quantity
    if side == "BUY":
        post_trade_val = current_pos_val + order_val
    else:
        post_trade_val = max(0.0, current_pos_val - order_val)

    max_allowed_val = paper_equity * 0.250000001
    weight_pct = (post_trade_val / paper_equity) * 100.0

    if post_trade_val > max_allowed_val:
        return {
            "decision": "deny",
            "reason": f"Post-trade position weight ({weight_pct:.2f}%) for {symbol} exceeds maximum allowable 25.0% of paper equity (position: {post_trade_val:.2f}, equity: {paper_equity:.2f})."
        }

    return {
        "decision": "allow",
        "reason": f"Order passed risk gates: trade risk {risk_pct:.2f}% (<= 1.0%), post-trade weight {weight_pct:.2f}% (<= 25.0%)."
    }


def main():
    try:
        raw_in = sys.stdin.read()
        if not raw_in.strip():
            data = {}
        else:
            data = json.loads(raw_in)
        result = evaluate_risk_bounds(data)
    except Exception as exc:
        result = {
            "decision": "deny",
            "reason": f"Error checking risk bounds: {str(exc)}"
        }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
