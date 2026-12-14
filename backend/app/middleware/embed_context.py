"""Bind ERP embed session (company / LLM / ERP bearer) onto each request."""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.request_context import (
    bind_from_session,
    get_company_code,
    set_auth_token,
    set_company_code,
)
from app.core.team_auth import parse_token
from app.services import erp_session_store


class EmbedContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        set_auth_token("")
        set_company_code("")
        auth = request.headers.get("Authorization") or ""
        token = ""
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
        if token:
            set_auth_token(token)
            payload = parse_token(token) or {}
            company = str(payload.get("company_code") or "").strip()
            if company:
                set_company_code(company)
            ctx = erp_session_store.get(token)
            if ctx:
                bind_from_session(token, ctx)
                if not (get_company_code() or "").strip():
                    set_company_code(str(ctx.get("company_code") or ""))
        return await call_next(request)
