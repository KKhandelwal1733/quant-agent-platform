"""
File-based JSON cache with configurable TTL.
Stateless — no database imports.
"""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Optional

def _get_cache_dir() -> Path:
    return Path(os.environ.get("MARKET_DATA_CACHE_DIR", "d:/quant-agent-platform/.cache/market_data_mcp"))

_DEFAULT_TTL = 3600  # 1 hour

# In-memory fast path
_mem_cache: dict[str, tuple[float, Any]] = {}


def _key_path(key: str) -> Path:
    safe = hashlib.sha256(key.encode()).hexdigest()
    return _get_cache_dir() / f"{safe}.json"


def get(key: str) -> Optional[Any]:
    """Return cached value if present and not expired, else None."""
    now = time.time()
    # check in-memory first
    if key in _mem_cache:
        expires, value = _mem_cache[key]
        if now < expires:
            return value
        del _mem_cache[key]
    # check on disk
    path = _key_path(key)
    if path.exists():
        try:
            blob = json.loads(path.read_text(encoding="utf-8"))
            if now < blob["expires"]:
                _mem_cache[key] = (blob["expires"], blob["value"])
                return blob["value"]
        except (json.JSONDecodeError, KeyError):
            pass
        path.unlink(missing_ok=True)
    return None


def set(key: str, value: Any, ttl: int = _DEFAULT_TTL) -> None:  # noqa: A001
    """Store value in both memory and disk cache."""
    expires = time.time() + ttl
    _mem_cache[key] = (expires, value)
    _get_cache_dir().mkdir(parents=True, exist_ok=True)
    path = _key_path(key)
    path.write_text(
        json.dumps({"expires": expires, "value": value}),
        encoding="utf-8",
    )


def invalidate(key: str) -> None:
    """Remove entry from both memory and disk cache."""
    _mem_cache.pop(key, None)
    path = _key_path(key)
    path.unlink(missing_ok=True)
