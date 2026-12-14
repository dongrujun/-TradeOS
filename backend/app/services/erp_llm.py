"""Call ERP HXAgent LLM gateway using session-bound access token."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from app.core.request_context import get_auth_token
from app.services.erp_session_store import get as get_erp_session


def resolve_llm_endpoint(auth_token: Optional[str] = None) -> Optional[Dict[str, str]]:
    token = (auth_token or "").strip() or get_auth_token()
    ctx = get_erp_session(token) if token else None
    if ctx and ctx.get("llm_access_token") and ctx.get("llm_base_url"):
        return {
            "base_url": str(ctx["llm_base_url"]).rstrip("/"),
            "api_key": str(ctx["llm_access_token"]),
            "model": os.getenv("LLM_MODEL", "erp-coding"),
        }
    return None


def chat_completions(
    *,
    messages: List[Dict[str, str]],
    auth_token: Optional[str] = None,
    temperature: float = 0.3,
    timeout: int = 120,
) -> Dict[str, Any]:
    endpoint = resolve_llm_endpoint(auth_token)
    if not endpoint:
        raise RuntimeError(
            "未绑定 ERP 模型会话：请从 ERP「客户增长」菜单进入，或配置本地 LLM_*"
        )

    url = endpoint["base_url"] + "/chat/completions"
    payload = {
        "model": endpoint["model"],
        "messages": messages,
        "temperature": temperature,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {endpoint['api_key']}",
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"ERP LLM 网关 HTTP {exc.code}: {body}") from exc
