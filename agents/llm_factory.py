"""Centralized Gemini LLM factory for Quant Agent Platform."""

from __future__ import annotations

import hashlib
import logging
import os
from typing import Any, Dict, List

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


def get_search_model_name() -> str:
    return os.environ.get("SEARCH_LLM_MODEL", DEFAULT_INTAKE_MODEL).strip() or DEFAULT_INTAKE_MODEL


def is_web_search_enabled() -> bool:
    """Return True when Gemini Google Search grounding should be enabled."""
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        return False
    flag = os.environ.get("ENABLE_GEMINI_WEB_SEARCH", "").strip().lower()
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return flag in ("1", "true", "yes")
    return flag not in ("0", "false", "no")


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


def get_web_search_llm(**kwargs: Any) -> Any:
    """Return a ChatGoogleGenerativeAI instance bound with Gemini's built-in google_search tool."""
    model = create_chat_model(
        model=get_search_model_name(),
        temperature=0.0,
        **kwargs,
    )
    return model.bind_tools([{"google_search": {}}])


def _extract_response_text(response: Any) -> str:
    content = getattr(response, "content", response)
    if isinstance(content, list):
        parts = [
            str(block.get("text", "") if isinstance(block, dict) else block)
            for block in content
        ]
        return "\n".join(p for p in parts if p).strip()
    return str(content or "").strip()


def extract_grounding_citations(response: Any) -> List[Dict[str, str]]:
    """Extract source_url + content_sha256 citations from Gemini grounding_metadata."""
    text = _extract_response_text(response)
    content_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest() if text else ""
    metadata = getattr(response, "response_metadata", None) or {}
    grounding = metadata.get("grounding_metadata") or {}
    chunks = grounding.get("grounding_chunks") or []

    citations: List[Dict[str, str]] = []
    seen_urls: set[str] = set()
    for chunk in chunks:
        if not isinstance(chunk, dict):
            continue
        web = chunk.get("web") or {}
        url = str(web.get("uri") or chunk.get("uri") or "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        citations.append({
            "source_url": url,
            "title": str(web.get("title") or chunk.get("title") or "").strip(),
            "content_sha256": content_sha256,
        })
    return citations


async def invoke_web_search_llm(messages: Any, **kwargs: Any) -> Dict[str, Any]:
    """Invoke Gemini with native google_search grounding and return text + hashed citations."""
    search_llm = get_web_search_llm(**kwargs)
    try:
        response = await search_llm.ainvoke(messages)
    except Exception as exc:
        if not is_rate_limit_error(exc) or get_search_model_name() == DEFAULT_FALLBACK_MODEL:
            raise
        logger.warning(
            "Web search LLM (%s) hit rate limit (%s); falling back to %s.",
            get_search_model_name(),
            exc,
            DEFAULT_FALLBACK_MODEL,
        )
        fallback = create_chat_model(model=DEFAULT_FALLBACK_MODEL, temperature=0.0, **kwargs).bind_tools(
            [{"google_search": {}}]
        )
        response = await fallback.ainvoke(messages)

    return {
        "text": _extract_response_text(response),
        "citations": extract_grounding_citations(response),
        "raw": response,
    }
