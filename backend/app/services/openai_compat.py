"""Build OpenAI-compatible client preferring ERP hx-agent LLM session."""
from __future__ import annotations

import os
from typing import Any, Optional, Tuple

from app.core.config import settings


def resolve_chat_client() -> Tuple[Any, str]:
    """
    Returns (client, model_name).
    Prefers ERP embed LLM gateway; falls back to DEEPSEEK_*.
    """
    try:
        from openai import OpenAI
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("openai package is not installed") from exc

    try:
        from app.services.erp_llm import resolve_llm_endpoint

        erp = resolve_llm_endpoint()
    except Exception:
        erp = None

    if erp:
        return (
            OpenAI(api_key=erp["api_key"], base_url=erp["base_url"]),
            erp.get("model") or "erp-coding",
        )

    api_key = settings.DEEPSEEK_API_KEY or os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        raise RuntimeError("LLM API key is not configured（或从 ERP 客户增长菜单进入）")
    base = settings.DEEPSEEK_BASE_URL or os.getenv("OPENAI_BASE_URL") or "https://api.deepseek.com"
    model = settings.DEEPSEEK_MODEL or os.getenv("DEEPSEEK_MODEL") or "deepseek-chat"
    return OpenAI(api_key=api_key, base_url=base), model


def try_resolve_chat_client() -> Tuple[Optional[Any], Optional[str]]:
    try:
        return resolve_chat_client()
    except Exception:
        return None, None
