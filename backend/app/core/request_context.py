"""Per-request context: TradeOS auth token + ERP embed session fields."""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Dict, Optional

_auth_token: ContextVar[str] = ContextVar("tradeos_auth_token", default="")
_company_code: ContextVar[str] = ContextVar("tradeos_company_code", default="")


def set_auth_token(token: str) -> None:
    _auth_token.set((token or "").strip())


def get_auth_token() -> str:
    return _auth_token.get() or ""


def set_company_code(code: str) -> None:
    _company_code.set((code or "").strip())


def get_company_code() -> str:
    return _company_code.get() or ""


def bind_from_session(auth_token: str, ctx: Optional[Dict[str, Any]]) -> None:
    set_auth_token(auth_token or "")
    if ctx:
        set_company_code(str(ctx.get("company_code") or ""))
