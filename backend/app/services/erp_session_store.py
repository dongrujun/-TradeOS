"""In-memory ERP/LLM context bound to a TradeOS auth token."""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, Optional

_lock = threading.Lock()
_store: Dict[str, Dict[str, Any]] = {}


def put(auth_token: str, ctx: Dict[str, Any]) -> None:
    if not auth_token:
        return
    payload = dict(ctx or {})
    payload["saved_at"] = time.time()
    with _lock:
        _store[auth_token] = payload


def get(auth_token: str) -> Optional[Dict[str, Any]]:
    if not auth_token:
        return None
    with _lock:
        return dict(_store.get(auth_token) or {}) or None


def pop(auth_token: str) -> None:
    if not auth_token:
        return
    with _lock:
        _store.pop(auth_token, None)
