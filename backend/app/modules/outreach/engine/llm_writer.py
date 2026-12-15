# app/modules/outreach/engine/llm_writer.py

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _first_env(*keys: str, default: str = "") -> str:
    for key in keys:
        value = _safe_str(os.getenv(key))
        if value:
            return value
    return default


def _extract_json_object(text: str) -> dict:
    text = _safe_str(text)
    if not text:
        raise ValueError("LLM 返回为空")

    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    raise ValueError(f"无法从 LLM 返回中解析 JSON: {text[:500]}")


def _normalize_output(data: dict) -> dict:
    subject = _safe_str(data.get("subject"))
    body = _safe_str(data.get("body"))

    if not subject:
        raise ValueError("LLM 生成的 subject 为空")

    if not body:
        raise ValueError("LLM 生成的 body 为空")

    return {
        "subject": subject,
        "body": body,
    }


def _build_request_payload(system_prompt: str, user_prompt: str, model: str) -> dict:
    return {
        "model": model,
        "temperature": 0.8,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "response_format": {"type": "json_object"},
    }


def _post_json_utf8(url: str, headers: dict, payload: dict) -> dict:
    """
    强制用 UTF-8 编码请求体，避免中文 prompt 被默认 ASCII 处理。
    """
    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    final_headers = {
        **headers,
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "application/json",
    }

    with httpx.Client(timeout=120.0) as client:
        resp = client.post(
            url,
            headers=final_headers,
            content=body_bytes,
        )

        if resp.status_code >= 400:
            try:
                error_text = resp.text
            except Exception:
                error_text = "<无法读取响应正文>"
            raise ValueError(f"LLM 接口请求失败: status={resp.status_code}, body={error_text}")

        try:
            return resp.json()
        except Exception:
            raise ValueError(f"LLM 返回不是合法 JSON: {resp.text[:500]}")


def generate_email_with_llm(
    *,
    system_prompt: str,
    user_prompt: str,
) -> dict:
    """
    使用 OpenAI 兼容接口调用模型。

    支持以下环境变量名，优先顺序从前到后：
    API Base:
      - LLM_API_BASE
      - OPENAI_API_BASE
      - OPENAI_BASE_URL
      - DEEPSEEK_API_BASE

    API Key:
      - LLM_API_KEY
      - OPENAI_API_KEY
      - DEEPSEEK_API_KEY

    Model:
      - LLM_MODEL
      - OPENAI_MODEL
      - DEEPSEEK_MODEL
    """

    # 优先：ERP 嵌入会话里的 HXAgent LLM JWT（/api/hx-agent/llm/v1）
    erp_endpoint = None
    try:
        from app.services.erp_llm import resolve_llm_endpoint

        erp_endpoint = resolve_llm_endpoint()
    except Exception:
        erp_endpoint = None

    if erp_endpoint:
        api_base = erp_endpoint["base_url"]
        api_key = erp_endpoint["api_key"]
        model = erp_endpoint.get("model") or "erp-coding"
    else:
        api_base = _first_env(
            "LLM_API_BASE",
            "OPENAI_API_BASE",
            "OPENAI_BASE_URL",
            "DEEPSEEK_API_BASE",
        )
        api_key = _first_env(
            "LLM_API_KEY",
            "OPENAI_API_KEY",
            "DEEPSEEK_API_KEY",
        )
        model = _first_env(
            "LLM_MODEL",
            "OPENAI_MODEL",
            "DEEPSEEK_MODEL",
            default="deepseek-v4-flash",
        )

    if not api_base:
        raise ValueError(
            "缺少环境变量：LLM_API_BASE / OPENAI_API_BASE / OPENAI_BASE_URL / DEEPSEEK_API_BASE"
            "（或从 ERP 客户增长菜单进入以使用企业模型）"
        )

    if not api_key:
        raise ValueError(
            "缺少环境变量：LLM_API_KEY / OPENAI_API_KEY / DEEPSEEK_API_KEY"
            "（或从 ERP 客户增长菜单进入以使用企业模型）"
        )

    base = api_base.rstrip("/")
    url = f"{base}/chat/completions"

    payload = _build_request_payload(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        model=model,
    )

    headers = {
        "Authorization": f"Bearer {api_key}",
    }

    data = _post_json_utf8(
        url=url,
        headers=headers,
        payload=payload,
    )

    choices = data.get("choices") or []
    if not choices:
        raise ValueError(
            f"LLM 返回 choices 为空: {json.dumps(data, ensure_ascii=False)[:500]}"
        )

    message = choices[0].get("message") or {}
    content = _safe_str(message.get("content"))
    parsed = _extract_json_object(content)
    normalized = _normalize_output(parsed)

    return {
        **normalized,
        "model": model,
        "raw_content": content,
    }