from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from app.core.config import settings


BASE_NEGATIVE_TERMS = {
    "-alibaba",
    "-made-in-china",
    "-globalsources",
    "-amazon",
    "-ebay",
    "-directory",
    "-marketplace",
    "-jobs",
    "-careers",
    "-wikipedia",
    "-news",
}


SYSTEM_PROMPT = """
You are a B2B export lead-discovery instruction parser (product: TradeOS).

Your job is to convert a user's natural-language request into a structured plan for finding overseas buyers, importers, distributors, wholesalers, retailers, contractors, or end-user manufacturers for the user's products.

Do NOT default to finding Chinese factories, suppliers, exporters, or competitors. The target is a potential buyer unless the user explicitly asks for suppliers.

Return JSON only in this shape:
{
  "intent": "discover_customers",
  "our_products": ["product sold by the user"],
  "target_countries": ["country or region"],
  "buyer_types": ["distributor", "importer", "end-user manufacturer"],
  "industry_keywords": ["English product/use-case keywords"],
  "search_config": {
    "expanded_keywords": ["product synonyms", "applications", "buyer-use phrases"],
    "buyer_role_terms": ["distributor", "importer"],
    "negative_filter": "-alibaba -made-in-china -globalsources -amazon -ebay -directory -marketplace -jobs -careers -wikipedia -news",
    "start_index": 0,
    "search_mode": "balanced"
  },
  "requirements": {
    "require_website": true,
    "require_email": false,
    "require_phone": false,
    "require_linkedin": false,
    "target_count": 30,
    "max_candidates": 120,
    "max_search_pages": 12,
    "max_ai_reviews": 60
  },
  "source_engine": "brightdata"
}

Rules:
1. `our_products` means what the user is selling, not what the target company sells.
2. Infer likely buyer types from the product when the user does not specify them.
3. Translate Chinese product descriptions into concise English search terms.
4. `expanded_keywords` should include 3-8 useful synonyms, applications, or downstream use cases; avoid irrelevant part-level decomposition.
5. If the user asks for a specific number of companies, put it in `target_count`; clamp it conceptually to 5-200.
6. Default `require_website` to true because the system searches independent company websites.
7. Default `start_index` to 0. Only use a deeper offset when the user explicitly asks for deep-page discovery.
8. Keep the negative filters focused on platforms, directories, recruitment pages, media, and irrelevant marketplaces.
9. Use the user's target country/region. Do not silently replace it with China.
""".strip()


def _extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError("LLM did not return valid JSON")
    parsed = json.loads(match.group(0))
    if not isinstance(parsed, dict):
        raise ValueError("LLM JSON root must be an object")
    return parsed


def _clean_string_list(value: Any, max_items: int = 12) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        text = str(item or "").strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
        if len(result) >= max_items:
            break
    return result


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except Exception:
        number = default
    return max(minimum, min(maximum, number))


def _normalize_result(parsed: dict[str, Any]) -> dict[str, Any]:
    parsed["intent"] = str(parsed.get("intent") or "discover_customers").strip()
    parsed["our_products"] = _clean_string_list(parsed.get("our_products"), max_items=8)
    parsed["target_countries"] = _clean_string_list(parsed.get("target_countries"), max_items=8)
    parsed["buyer_types"] = _clean_string_list(parsed.get("buyer_types"), max_items=8)
    parsed["industry_keywords"] = _clean_string_list(parsed.get("industry_keywords"), max_items=12)

    search_config = parsed.get("search_config") if isinstance(parsed.get("search_config"), dict) else {}
    search_config["expanded_keywords"] = _clean_string_list(search_config.get("expanded_keywords"), max_items=12)
    search_config["buyer_role_terms"] = _clean_string_list(search_config.get("buyer_role_terms"), max_items=8)

    ai_negative_terms = str(search_config.get("negative_filter") or "").split()
    negative_terms = BASE_NEGATIVE_TERMS | {term for term in ai_negative_terms if term.startswith("-")}
    search_config["negative_filter"] = " ".join(sorted(negative_terms))
    search_config["start_index"] = _clamp_int(search_config.get("start_index"), 0, 0, 100)
    search_config["search_mode"] = str(search_config.get("search_mode") or "balanced").strip().lower()
    parsed["search_config"] = search_config

    requirements = parsed.get("requirements") if isinstance(parsed.get("requirements"), dict) else {}
    parsed["requirements"] = {
        "require_website": bool(requirements.get("require_website", True)),
        "require_email": bool(requirements.get("require_email", False)),
        "require_phone": bool(requirements.get("require_phone", False)),
        "require_linkedin": bool(requirements.get("require_linkedin", False)),
        "target_count": _clamp_int(requirements.get("target_count"), 30, 5, 200),
        "max_candidates": _clamp_int(requirements.get("max_candidates"), 120, 20, 500),
        "max_search_pages": _clamp_int(requirements.get("max_search_pages"), 12, 1, 80),
        "max_ai_reviews": _clamp_int(requirements.get("max_ai_reviews"), 60, 0, 300),
    }

    parsed["source_engine"] = str(parsed.get("source_engine") or "brightdata").strip().lower()
    return parsed


def llm_parse_user_command(message: str) -> dict[str, Any]:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": message},
    ]
    try:
        from app.services.erp_llm import resolve_llm_endpoint

        erp = resolve_llm_endpoint()
    except Exception:
        erp = None

    if erp:
        api_key = erp["api_key"]
        base_url = erp["base_url"]
        model = erp.get("model") or "erp-coding"
    else:
        api_key = settings.DEEPSEEK_API_KEY or os.getenv("OPENAI_API_KEY", "")
        if not api_key:
            raise RuntimeError("LLM API key is not configured（或从 ERP 客户增长菜单进入）")
        base_url = settings.DEEPSEEK_BASE_URL or "https://api.deepseek.com"
        model = settings.COMMAND_PARSE_MODEL or settings.DEEPSEEK_MODEL

    payload = {
        "model": model,
        "temperature": 0.1,
        "messages": messages,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    with httpx.Client(timeout=60) as client:
        response = client.post(
            f"{base_url.rstrip('/')}/chat/completions",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    parsed = _extract_json(data["choices"][0]["message"]["content"])
    return _normalize_result(parsed)
