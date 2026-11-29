"""Centralized Gemini LLM factory for Quant Agent Platform."""

from __future__ import annotations

import logging
import os
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI

logger = logging.getLogger("agents.llm_factory")

DEFAULT_INTAKE_MODEL = "gemini-3.5-flash-lite"
DEFAULT_AUDIT_MODEL = "gemini-4-hydrogen"
DEFAULT_FALLBACK_MODEL = "gemini-3.5-flash-lite"


class LLMConfigurationError(RuntimeError):
    """Raised when required LLM configuration (such as GEMINI_API_KEY) is missing."""


def get_gemini_api_key() -> str:
    """Return configured GEMINI_API_KEY or raise LLMConfigurationError."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise LLMConfigurationError(
            "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY to enable LLM execution."
        )
    return api_key


def get_intake_model_name() -> str:
    return os.environ.get("INTAKE_LLM_MODEL", DEFAULT_INTAKE_MODEL).strip() or DEFAULT_INTAKE_MODEL


def get_audit_model_name() -> str:
    return os.environ.get("AUDIT_LLM_MODEL", DEFAULT_AUDIT_MODEL).strip() or DEFAULT_AUDIT_MODEL


def create_chat_model(
    model: str,
    temperature: float = 0.0,
    **kwargs: Any,
) -> ChatGoogleGenerativeAI:
    """Construct a ChatGoogleGenerativeAI instance using GEMINI_API_KEY."""
    api_key = get_gemini_api_key()
    return ChatGoogleGenerativeAI(
        model=model,
        temperature=temperature,
        google_api_key=api_key,
        **kwargs,
    )


def get_intake_llm(**kwargs: Any) -> ChatGoogleGenerativeAI:
    """Return the deterministic-temperature intake/parsing Gemini model."""
    return create_chat_model(
        model=get_intake_model_name(),
        temperature=0.0,
        **kwargs,
    )


def get_audit_llm(**kwargs: Any) -> ChatGoogleGenerativeAI:
    """Return the executive narrative audit Gemini model."""
    return create_chat_model(
        model=get_audit_model_name(),
        temperature=0.1,
        **kwargs,
    )


def is_rate_limit_error(exc: Exception) -> bool:
    """Return True if an exception indicates HTTP 429 / rate-limit / quota exhaustion."""
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code == 429:
        return True
    msg = str(exc).lower()
    return any(
        token in msg
        for token in ("429", "rate limit", "rate_limit", "resourceexhausted", "resource exhausted", "too many requests")
    )


async def invoke_audit_llm_with_fallback(messages: Any, **kwargs: Any) -> Any:
    """Invoke the audit LLM and automatically fall back to gemini-3.5-flash-lite on 429/rate-limit."""
    primary = get_audit_llm(**kwargs)
    try:
        return await primary.ainvoke(messages)
    except Exception as exc:
        if not is_rate_limit_error(exc):
            raise
        fallback_model = DEFAULT_FALLBACK_MODEL
        logger.warning(
            "Audit LLM (%s) hit rate limit (%s); falling back to %s.",
            get_audit_model_name(),
            exc,
            fallback_model,
        )
        fallback = create_chat_model(model=fallback_model, temperature=0.1, **kwargs)
        return await fallback.ainvoke(messages)
