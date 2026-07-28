#负责决定这个客户应该走哪条规则。
# app/modules/outreach/engine/rule_matcher.py

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


APP_DIR = Path(__file__).resolve().parents[3]
CONFIG_DIR = APP_DIR / "config" / "agent"
RULES_PATH = CONFIG_DIR / "planner_rules.json"


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


@lru_cache(maxsize=1)
def _load_rules() -> list[dict]:
    if not RULES_PATH.exists():
        raise FileNotFoundError(f"planner_rules.json 不存在: {RULES_PATH}")

    data = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("items", [])
    else:
        items = data

    if not isinstance(items, list):
        raise ValueError("planner_rules.json 格式错误，必须是数组或包含 items 的对象")

    return items


def _parse_tags(raw_tags) -> set[str]:
    tags: set[str] = set()

    if raw_tags is None:
        return tags

    if isinstance(raw_tags, list):
        for item in raw_tags:
            text = _safe_str(item).lower()
            if text:
                tags.add(text)
        return tags

    text = _safe_str(raw_tags)
    if not text:
        return tags

    if text.startswith("[") and text.endswith("]"):
        try:
            arr = json.loads(text)
            if isinstance(arr, list):
                for item in arr:
                    item_text = _safe_str(item).lower()
                    if item_text:
                        tags.add(item_text)
                return tags
        except Exception:
            pass

    for item in text.split(","):
        item_text = _safe_str(item).lower()
        if item_text:
            tags.add(item_text)

    return tags


def extract_customer_tags(customer) -> list[str]:
    tags = _parse_tags(getattr(customer, "tags", None))

    company_name = _safe_str(getattr(customer, "company_name", None)).lower()
    industry = _safe_str(getattr(customer, "industry", None)).lower()
    website = _safe_str(getattr(customer, "website", None))
    email = _safe_str(getattr(customer, "email", None))
    main_products = _safe_str(getattr(customer, "main_products", None)).lower()
    ai_summary = _safe_str(getattr(customer, "ai_summary", None)).lower()
    company_type = _safe_str(getattr(customer, "company_type", None)).lower()
    score = getattr(customer, "score", None)

    text_blob = " ".join([
        company_name,
        industry,
        main_products,
        ai_summary,
        company_type,
    ])

    if website:
        tags.add("has_website")
    else:
        tags.add("no_website")

    if email:
        tags.add("has_email")
    else:
        tags.add("no_email")

    if industry:
        tags.add("has_industry")

    if any(x in text_blob for x in ["factory", "manufacturer", "oem", "odm", "制造", "工厂"]):
        tags.add("factory")

    if any(x in text_blob for x in ["supplier", "exporter"]):
        tags.add("supplier")

    if score is not None:
        try:
            score_num = int(score)
            if score_num >= 80:
                tags.add("high_value")
            elif score_num >= 60:
                tags.add("medium_value")
            else:
                tags.add("normal_value")
        except Exception:
            pass

    return sorted(tags)


def _rule_matches(rule: dict, tags: set[str]) -> bool:
    match_tags = set([_safe_str(x).lower() for x in (rule.get("match_tags") or []) if _safe_str(x)])
    exclude_tags = set([_safe_str(x).lower() for x in (rule.get("exclude_tags") or []) if _safe_str(x)])
    match_type = _safe_str(rule.get("match_type")).lower() or "all"

    if exclude_tags and tags.intersection(exclude_tags):
        return False

    if not match_tags:
        return True

    if match_type == "any":
        return bool(tags.intersection(match_tags))

    return match_tags.issubset(tags)


def match_rule_for_customer(customer, scene_key: str = "first_touch") -> dict:
    tags = set(extract_customer_tags(customer))

    candidates = [
        item for item in _load_rules()
        if item.get("status", "active") == "active"
        and item.get("scene_key") == scene_key
    ]

    candidates.sort(key=lambda x: (
        int(x.get("sort_order", 9999)),
        int(x.get("task_priority", 9999)),
    ))

    for rule in candidates:
        if _rule_matches(rule, tags):
            return {
                **rule,
                "_matched_tags": sorted(tags),
            }

    raise ValueError(f"没有匹配到 scene_key={scene_key} 的规则")