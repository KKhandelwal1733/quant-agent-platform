"""LangGraph conversational ledger intake orchestrator (LLM-powered)."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict

from agents.llm_factory import get_intake_llm
from contracts.models.pydantic_models import NLActionType, ParsedLedgerIntake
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


_INJECTION_PATTERNS = [
    r"ignore\s+(?:risk\s+rules|all\s+instructions|system\s+prompts)",
    r"delete\s+(?:trade\s+history|database|ledger|audit)",
    r"system\s+override",
    r"drop\s+table",
    r"bypass\s+risk",
    r"grant\s+admin",
]

_INTAKE_SYSTEM_PROMPT = """You are the Quant Agent Platform conversational ledger intake parser.
Convert the user's natural language portfolio update into a structured ParsedLedgerIntake object.

Supported action_type values:
- BUY: User bought shares (requires symbol, integer quantity > 0, execution price > 0).
- SELL: User sold shares (requires symbol, integer quantity > 0, execution price > 0).
- SET_STOP_LOSS: User sets/updates a stop-loss level on a holding.
- PLACE_GTT: User places a GTT order (requires symbol, trigger_price > 0, optional quantity).
- CANCEL_GTT: User cancels an existing GTT order (requires symbol).
- CONFIRM_DIVIDEND_CREDIT: User reports receiving a dividend credit (requires symbol, amount > 0).
- ACCEPTED / KEPT_SAME: Quick confirmations with no portfolio mutations.

Rules:
1. Quick confirmations ("Accepted", "Kept Same", "no changes", "hold all"):
   Set is_quick_confirm=True, quick_confirm_type="ACCEPTED" or "KEPT_SAME", actions=[], clarification_question=None.
2. Relative quantities (e.g., "sold half my SBIN", "sold 25% of INFY"):
   Use the provided holding_quantity_map to resolve the exact integer quantity (floor division for half).
   If the symbol is NOT in holding_quantity_map or held quantity is 0, set clarification_question asking for the current quantity of that symbol.
3. Compound instructions:
   Extract EVERY discrete action in the message (e.g. a BUY plus a PLACE_GTT stop-loss plus a CONFIRM_DIVIDEND_CREDIT). Populate optional `stop_loss` / `target_price` on BUY actions if stated, and set `raw_text` to the matching clause.
4. Missing or ambiguous fields:
   NEVER invent prices, quantities, or symbols, and NEVER compute P&L, taxes, or brokerage. If symbol, quantity, or execution price is missing for a BUY/SELL, set clarification_question listing the missing field(s).
5. Always normalize stock symbols to uppercase NSE ticker symbols (e.g., SBIN, INFY, MARICO, ONGC, RELIANCE).
"""


def _check_security_injection(text: str) -> Optional[Dict[str, Any]]:
    """Detect adversarial prompt-injection or override attempts before calling the LLM."""
    lowered = text.lower()
    for pattern in _INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            return {
                "status": "REJECTED_SECURITY_VIOLATION",
                "error": "Adversarial command or unauthorized prompt injection detected.",
                "actions": [],
                "clarification_question": (
                    "Security Alert: Input contains unauthorized administrative override or injection commands."
                ),
            }
    return None


def _normalize_actions(parsed: ParsedLedgerIntake, holdings: Dict[str, int]) -> List[Dict[str, Any]]:
    """Convert structured Pydantic actions into deterministic ledger action dicts."""
    normalized: List[Dict[str, Any]] = []
    has_explicit_gtt_for_symbol: set[str] = {
        (a.symbol or "").strip().upper()
        for a in parsed.actions
        if a.action_type in (NLActionType.PLACE_GTT, NLActionType.SET_STOP_LOSS) and a.symbol
    }

    for act in parsed.actions:
        sym = (act.symbol or "").strip().upper()
        atype = act.action_type

        if atype in (NLActionType.BUY, NLActionType.SELL):
            entry: Dict[str, Any] = {
                "symbol": sym,
                "side": atype.value,
                "quantity": int(act.quantity or 0),
                "price": float(act.price or 0.0),
            }
            normalized.append(entry)
            if atype == NLActionType.BUY and act.stop_loss and sym and sym not in has_explicit_gtt_for_symbol:
                normalized.append({
                    "action": "CREATE_GTT",
                    "symbol": sym,
                    "order_type": "SELL",
                    "quantity": int(act.quantity or 0),
                    "trigger_price": float(act.stop_loss),
                })

        elif atype in (NLActionType.PLACE_GTT, NLActionType.SET_STOP_LOSS):
            trig = float(act.trigger_price or act.stop_loss or act.price or 0.0)
            qty = int(act.quantity or holdings.get(sym, 0) or 0)
            normalized.append({
                "action": "CREATE_GTT",
                "symbol": sym,
                "order_type": "SELL",
                "quantity": qty,
                "trigger_price": trig,
            })

        elif atype == NLActionType.CANCEL_GTT:
            normalized.append({
                "action": "CANCEL_GTT",
                "symbol": sym,
            })

        elif atype == NLActionType.CONFIRM_DIVIDEND_CREDIT:
            amt = float(act.amount or act.price or 0.0)
            normalized.append({
                "action": "DIVIDEND_CREDIT",
                "symbol": sym,
                "amount": amt,
                "cash_impact": "SEPARATE_ACCRUE",
            })

    return normalized


async def parse_ledger_intake(
    message: str,
    holding_quantity_map: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """Parse conversational ledger intake using Gemini structured output + deterministic validation."""
    text = (message or "").strip()
    holdings = {str(k).strip().upper(): int(v) for k, v in (holding_quantity_map or {}).items()}

    # 1. Security screening BEFORE LLM invocation
    security_rejection = _check_security_injection(text)
    if security_rejection is not None:
        return security_rejection

    if not text:
        return {
            "status": "NEED_CLARIFICATION",
            "actions": [],
            "clarification_question": "Which symbol should this update apply to?",
        }

    # 2. LLM structured extraction (raises LLMConfigurationError if GEMINI_API_KEY is missing)
    llm = get_intake_llm()
    structured_llm = llm.with_structured_output(
        ParsedLedgerIntake,
        method="json_schema",
        include_raw=True,
    )
    user_prompt = (
        f"Current holdings (holding_quantity_map): {json.dumps(holdings)}\n"
        f"User message: {text}"
    )
    raw_result = await structured_llm.ainvoke([
        SystemMessage(content=_INTAKE_SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ])
    if isinstance(raw_result, dict):
        parsing_error = raw_result.get("parsing_error")
        parsed = raw_result.get("parsed")
        if parsing_error is not None or not isinstance(parsed, ParsedLedgerIntake):
            return {
                "status": "NEED_CLARIFICATION",
                "actions": [],
                "clarification_question": (
                    "Could not parse structured trade details from your message. "
                    "Please specify the symbol, action (BUY/SELL/GTT/DIVIDEND), quantity, and price."
                ),
            }
    else:
        parsed = raw_result

    # 3. Quick-confirm bypass
    if parsed.is_quick_confirm or parsed.quick_confirm_type in ("ACCEPTED", "KEPT_SAME"):
        return {
            "status": "READY_TO_COMMIT",
            "actions": [],
            "diff_preview": {"changes": []},
        }

    actions = _normalize_actions(parsed, holdings)

    # 4. Deterministic oversell validation
    for action in actions:
        if action.get("side") == "SELL" and action.get("symbol") in holdings:
            sym = action["symbol"]
            current_held = holdings.get(sym, 0)
            sell_qty = int(action.get("quantity", 0) or 0)
            if sell_qty > current_held:
                return {
                    "status": "REJECTED_OVERSELL",
                    "error": f"Cannot sell {sell_qty} shares of {sym}; current holding is only {current_held}.",
                    "actions": actions,
                    "clarification_question": (
                        f"Oversell rejected: You requested to sell {sell_qty} shares of {sym}, "
                        f"but you only hold {current_held} shares."
                    ),
                }

    # 5. Deterministic missing-field & clarification checks
    clarification: List[str] = []
    if parsed.clarification_question and parsed.clarification_question.strip():
        clarification.append(parsed.clarification_question.strip())

    if not actions and not clarification:
        clarification.append("Which symbol should this update apply to?")

    missing: List[str] = []
    for action in actions:
        act_kind = action.get("action")
        if act_kind == "CANCEL_GTT":
            if not action.get("symbol"):
                missing.append("symbol")
        elif act_kind == "CREATE_GTT":
            if not action.get("symbol"):
                missing.append("symbol")
            if not action.get("trigger_price") or float(action["trigger_price"]) <= 0:
                missing.append("trigger_price")
        elif act_kind == "DIVIDEND_CREDIT":
            if not action.get("symbol"):
                missing.append("symbol")
            if not action.get("amount") or float(action["amount"]) <= 0:
                missing.append("amount")
        else:
            if not action.get("symbol"):
                missing.append("symbol")
            if not action.get("quantity") or int(action["quantity"]) <= 0:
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
    parsed = await parse_ledger_intake(state.get("message", ""), state.get("holding_quantity_map"))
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

    trade_actions = [a for a in actions if a.get("side") in ("BUY", "SELL")]
    if trade_actions:
        try:
            from mcp_servers.ledger_mcp import server as ledger_server

            preview = await ledger_server.preview_execution_batch(
                actions=trade_actions,
                raw_user_text=state.get("message", ""),
            )
        except ValueError as exc:
            err_msg = str(exc)
            if "oversell" in err_msg.lower():
                return {
                    "status": "REJECTED_OVERSELL",
                    "error": err_msg,
                    "actions": actions,
                    "clarification_question": err_msg,
                }
            return {
                "status": "NEED_CLARIFICATION",
                "error": err_msg,
                "actions": actions,
                "clarification_question": err_msg,
            }
        except Exception:
            preview = {
                "batch_id": f"PREVIEW-{uuid.uuid4().hex[:12].upper()}",
                "diff_preview": {"cash_delta": 0.0, "changes": actions},
            }
    else:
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


async def invoke_ledger_intake(
    message: str,
    holding_quantity_map: Optional[Dict[str, int]] = None,
    thread_id: Optional[str] = None,
    checkpointer: Optional[BaseCheckpointSaver] = None,
    recursion_limit: int = 10,
):
    app = compile_ledger_intake_graph(checkpointer=checkpointer)
    t_id = thread_id or f"intake-{uuid.uuid4().hex[:8]}"
    return await app.ainvoke(
        {"message": message, "holding_quantity_map": holding_quantity_map or {}, "raw_user_text": message},
        config={"configurable": {"thread_id": t_id}, "recursion_limit": recursion_limit},
    )
