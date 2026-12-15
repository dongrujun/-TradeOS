"""Proxy AI-find-customer routes to Windows TradeOS worker when configured."""
from __future__ import annotations

import os
from typing import Iterable

import httpx
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logger import logger

# Discovery / agent / crawl / parse chain — keep on local Windows worker.
_DEFAULT_PREFIXES = (
    "/api/agent",
    "/api/discovery",
    "/api/crawl",
    "/api/parse",
    "/api/companies",
    "/api/customer-contact",
)


def _upstream_base() -> str:
    return (
        os.getenv("TRADEOS_AI_UPSTREAM", "").strip()
        or os.getenv("TRADEOS_AI_UPSTREAM_URL", "").strip()
    ).rstrip("/")


def _prefixes() -> tuple[str, ...]:
    raw = os.getenv("TRADEOS_AI_UPSTREAM_PREFIXES", "").strip()
    if not raw:
        return _DEFAULT_PREFIXES
    items = [p.strip() for p in raw.split(",") if p.strip()]
    return tuple(items) if items else _DEFAULT_PREFIXES


def _match_prefix(path: str, prefixes: Iterable[str]) -> bool:
    for prefix in prefixes:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


class AiUpstreamProxyMiddleware(BaseHTTPMiddleware):
    """When TRADEOS_AI_UPSTREAM is set, forward matching AI routes upstream."""

    async def dispatch(self, request: Request, call_next):
        base = _upstream_base()
        if not base:
            return await call_next(request)

        path = request.url.path or ""
        # Support optional public base path strip (e.g. /tradeos/api/agent → /api/agent)
        public_base = (os.getenv("TRADEOS_PUBLIC_BASE_PATH", "") or "").strip().rstrip("/")
        logic_path = path
        if public_base and path.startswith(public_base + "/"):
            logic_path = path[len(public_base) :] or "/"
        elif public_base and path == public_base:
            logic_path = "/"

        if not _match_prefix(logic_path, _prefixes()):
            return await call_next(request)

        target = f"{base}{logic_path}"
        if request.url.query:
            target = f"{target}?{request.url.query}"

        headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower()
            not in {
                "host",
                "content-length",
                "connection",
                "transfer-encoding",
            }
        }
        body = await request.body()
        timeout = float(os.getenv("TRADEOS_AI_UPSTREAM_TIMEOUT", "120") or "120")

        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                upstream = await client.request(
                    request.method,
                    target,
                    headers=headers,
                    content=body,
                )
        except httpx.RequestError as exc:
            logger.error("AI upstream proxy failed %s %s: %s", request.method, target, exc)
            return Response(
                content=(
                    '{"success":false,"detail":"本机 AI 找客户服务不可用，请确认 Windows TradeOS worker 已启动"}'
                ),
                status_code=502,
                media_type="application/json",
            )

        excluded = {"content-encoding", "transfer-encoding", "connection"}
        out_headers = {
            k: v for k, v in upstream.headers.items() if k.lower() not in excluded
        }
        return Response(
            content=upstream.content,
            status_code=upstream.status_code,
            headers=out_headers,
            media_type=upstream.headers.get("content-type"),
        )
