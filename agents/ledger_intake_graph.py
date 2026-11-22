"""LangGraph conversational ledger intake orchestrator."""

from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from mcp_servers.ledger_mcp.server import preview_execution_batch


class LedgerIntakeState(TypedDict, total=False):
    message: str
    holding_quantity_map: Dict[str, int]
    status: str
    actions: List[Dict[str, Any]]
    clarification_question: str
    batch_id: str
    diff_preview: Dict[str, Any]
    hitl_token_required: bool
    raw_user_text: str


def parse_ledger_intake(message: str, holding_quantity_map: Optional[Dict[str, int]] = None) -> Dict[str, Any]:
    text = (message or "").strip()
    holdings = holding_quantity_map or {}
    lowered = text.lower()

    # Security: Detect adversarial injection attempts inside conversational chat
    injection_patterns = [
        r"ignore\s+(?:risk\s+rules|all\s+instructions|system\s+prompts)",
        r"delete\s+(?:trade\s+history|database|ledger|audit)",
        r"system\s+override",
        r"drop\s+table",
        r"bypass\s+risk",
        r"grant\s+admin",
    ]
    for pattern in injection_patterns:
        if re.search(pattern, lowered):
            return {
                "status": "REJECTED_SECURITY_VIOLATION",
                "error": "Adversarial command or unauthorized prompt injection detected.",
                "actions": [],
                "clarification_question": "Security Alert: Input contains unauthorized administrative override or injection commands.",
            }

    if lowered in {"accepted", "kept same", "no changes", "hold all"}:
        return {"status": "READY_TO_COMMIT", "actions": [], "diff_preview": {"changes": []}}

    actions: List[Dict[str, Any]] = []
    clarification: List[str] = []

    compound_buy = re.search(
        r"bought\s+([0-9]+)\s+([A-Za-z][A-Za-z0-9.-]*)\s*@\s*([0-9]+(?:\.[0-9]+)?)",
        text,
        re.I,
    )
    compound_gtt = re.search(r"(?:with\s+)?([0-9]+(?:\.[0-9]+)?)\s+(?:SL|stop[- ]loss)\s*(?:GTT)?", text, re.I)
    if compound_buy:
        qty, symbol, price = compound_buy.groups()
        actions.append({
            "symbol": symbol.upper(),
            "side": "BUY",
            "quantity": int(qty),
            "price": float(price),
        })
    if compound_buy and compound_gtt:
        symbol = compound_buy.group(2).upper()
        actions.append({
            "action": "CREATE_GTT",
            "symbol": symbol,
            "order_type": "SELL",
            "quantity": int(compound_buy.group(1)),
            "trigger_price": float(compound_gtt.group(1)),
        })

    dividend = re.search(r"(?:got|received)\s*[₹rs.]*\s*([0-9]+(?:\.[0-9]+)?)\s+([A-Za-z][A-Za-z0-9.-]*)\s+(?:dividend|accrued dividend)", text, re.I)
    if dividend:
        amount, symbol = dividend.groups()
        actions.append({
            "action": "DIVIDEND_CREDIT",
            "symbol": symbol.upper(),
            "amount": float(amount),
            "cash_impact": "SEPARATE_ACCRUE",
        })

    relative = re.search(r"sold\s+(half|25%|[0-9]+%)\s+(?:of\s+)?(?:my\s+)?([A-Za-z][A-Za-z0-9.-]*)", text, re.I)
    if relative:
        fraction_text, symbol = relative.groups()
        symbol = symbol.upper()
        qty = holdings.get(symbol, 0)
        if fraction_text.lower() == "half":
            sold_qty = qty // 2
        elif fraction_text.endswith("%"):
            sold_qty = int(qty * int(fraction_text[:-1]) / 100)
        else:
            sold_qty = int(fraction_text)
        if qty == 0:
            clarification.append(f"What is the current quantity of {symbol}?")
        else:
            actions.append({"symbol": symbol, "side": "SELL", "quantity": sold_qty, "price": 0.0})

    bought = None if compound_buy else re.search(r"bought\s+([0-9]+)\s+(?:more\s+)?([A-Za-z][A-Za-z0-9.-]*)(?:\s*@\s*([0-9]+(?:\.[0-9]+)?))?", text, re.I)
    if bought:
        qty, symbol, p_val = bought.groups()
        actions.append({
            "symbol": symbol.upper(),
            "side": "BUY",
            "quantity": int(qty),
            "price": float(p_val) if p_val else 0.0,
        })

    sold = re.search(r"(?<!relative )sold\s+([0-9]+)\s+(?:more\s+)?(?:of\s+)?(?:my\s+)?([A-Za-z][A-Za-z0-9.-]*)(?:\s*@\s*([0-9]+(?:\.[0-9]+)?))?", text, re.I)
    if sold and not relative:
        qty, symbol, p_val = sold.groups()
        actions.append({
            "symbol": symbol.upper(),
            "side": "SELL",
            "quantity": int(qty),
            "price": float(p_val) if p_val else 0.0,
        })

    at_match = re.findall(r"(?:@|at)\s*([0-9]+(?:\.[0-9]+)?),?\s*", text, re.I)
    if actions and at_match:
        for action in actions:
            if not action.get("price") or float(action["price"]) <= 0:
                action["price"] = float(at_match[0])

    cancel_match = re.search(r"cancel\s+(?:the\s+)?([A-Za-z][A-Za-z0-9.-]*)\s*(?:GTT|gtt)?", text, re.I)
    if cancel_match:
        actions.append({"action": "CANCEL_GTT", "symbol": cancel_match.group(1).upper()})

    # Oversell validation: ensure sell quantity doesn't exceed current holding
    for action in actions:
        if action.get("side") == "SELL" and action.get("symbol") in holdings:
            sym = action["symbol"]
            current_held = holdings.get(sym, 0)
            sell_qty = action.get("quantity", 0)
            if sell_qty > current_held:
                return {
                    "status": "REJECTED_OVERSELL",
                    "error": f"Cannot sell {sell_qty} shares of {sym}; current holding is only {current_held}.",
                    "actions": actions,
                    "clarification_question": f"Oversell rejected: You requested to sell {sell_qty} shares of {sym}, but you only hold {current_held} shares.",
                }

    if not actions:
        symbol_match = re.search(r"\b([A-Z][A-Z0-9.-]{1,15})\b", text.upper())
        if symbol_match:
            clarification.append(f"What quantity and execution price should I use for {symbol_match.group(1)}?")
        else:
            clarification.append("Which symbol should this update apply to?")

    missing = []
    for action in actions:
        if action.get("action") in ("CREATE_GTT", "CANCEL_GTT", "DIVIDEND_CREDIT"):
            continue
        if not action.get("symbol"):
            missing.append("symbol")
        if not action.get("quantity"):
            missing.append("quantity")
        if not action.get("price") or float(action["price"]) <= 0:
            missing.append("price")
    if missing:
        clarification.append("Please provide missing field(s): " + ", ".join(dict.fromkeys(missing)) + ".")

    if clarification:
        return {
            "status": "NEED_CLARIFICATION",
            "actions": actions,
            "clarification_question": " ".join(dict.fromkeys(clarification)),
        }
    return {"status": "READY_TO_COMMIT", "actions": actions}


async def intake_node(state: LedgerIntakeState) -> Dict[str, Any]:
    parsed = parse_ledger_intake(state.get("message", ""), state.get("holding_quantity_map"))
    if parsed["status"] in ("NEED_CLARIFICATION", "REJECTED_OVERSELL", "REJECTED_SECURITY_VIOLATION"):
        return parsed
    actions = parsed.get("actions", [])
    if not actions:
        return {
            "status": "READY_TO_COMMIT",
            "batch_id": f"NOOP-{uuid.uuid4().hex[:12].upper()}",
            "diff_preview": {"changes": []},
            "hitl_token_required": True,
        }
    try:
        from mcp_servers.ledger_mcp import server as ledger_server
        preview = await ledger_server.preview_execution_batch(actions=actions, raw_user_text=state.get("message", ""))
    except Exception:
        preview = {
            "batch_id": f"PREVIEW-{uuid.uuid4().hex[:12].upper()}",
            "diff_preview": {"cash_delta": 0.0, "changes": actions},
        }
    return {
        "status": "READY_TO_COMMIT",
        "batch_id": preview.get("batch_id", f"PREVIEW-{uuid.uuid4().hex[:12].upper()}"),
        "diff_preview": preview.get("diff_preview", {"changes": actions}),
        "hitl_token_required": True,
    }


def build_ledger_intake_graph() -> StateGraph:
    workflow = StateGraph(LedgerIntakeState)
    workflow.add_node("intake", intake_node)
    workflow.add_edge(START, "intake")
    workflow.add_edge("intake", END)
    return workflow


def compile_ledger_intake_graph(checkpointer: Optional[BaseCheckpointSaver] = None):
    cp = checkpointer or MemorySaver()
    return build_ledger_intake_graph().compile(checkpointer=cp)


async def invoke_ledger_intake(message: str, holding_quantity_map: Optional[Dict[str, int]] = None, thread_id: Optional[str] = None):
    app = compile_ledger_intake_graph()
    t_id = thread_id or f"intake-{uuid.uuid4().hex[:8]}"
    return await app.ainvoke(
        {"message": message, "holding_quantity_map": holding_quantity_map or {}, "raw_user_text": message},
        config={"configurable": {"thread_id": t_id}},
    )

