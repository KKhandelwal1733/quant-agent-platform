"""HMAC human-in-the-loop authorization helpers."""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime, timezone


def _get_hitl_secret() -> str | None:
    return (
        os.environ.get("HITL_SIGNING_SECRET")
        or os.environ.get("HITL_HMAC_SECRET")
        or os.environ.get("HITL_SECRET_KEY")
    )


def mint_hitl_token(batch_id: str, ttl_seconds: int = 900) -> str:
    secret = _get_hitl_secret()
    if not secret:
        raise RuntimeError("HITL_SIGNING_SECRET / HITL_HMAC_SECRET is not configured")
    expires = int(datetime.now(timezone.utc).timestamp()) + ttl_seconds
    payload = f"{batch_id}.{expires}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"v1.{payload}.{signature}"


def verify_hitl_token(batch_id: str, token: str, ttl_seconds: int = 900) -> bool:
    secret = _get_hitl_secret()
    if not secret or not token:
        return False
    parts = token.split(".")
    if len(parts) != 4 or parts[0] != "v1":
        return False
    token_batch, expires_text, signature = parts[1], parts[2], parts[3]
    if token_batch != batch_id:
        return False
    try:
        expires = int(expires_text)
    except ValueError:
        return False
    now = int(datetime.now(timezone.utc).timestamp())
    if expires < now or expires - now > ttl_seconds:
        return False
    payload = f"{token_batch}.{expires_text}"
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
