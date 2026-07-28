#负责决定“这封信是谁写的”。
# app/modules/outreach/engine/identity_manager.py

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional


APP_DIR = Path(__file__).resolve().parents[3]
CONFIG_DIR = APP_DIR / "config" / "agent"
IDENTITIES_PATH = CONFIG_DIR / "identities.json"


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


@lru_cache(maxsize=1)
def _load_identities() -> list[dict]:
    if not IDENTITIES_PATH.exists():
        raise FileNotFoundError(f"identities.json 不存在: {IDENTITIES_PATH}")

    data = json.loads(IDENTITIES_PATH.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("items", [])
    else:
        items = data

    if not isinstance(items, list):
        raise ValueError("identities.json 格式错误，必须是数组或包含 items 的对象")

    return items


def get_identity_by_key(identity_key: str) -> Optional[dict]:
    for item in _load_identities():
        if item.get("key") == identity_key and item.get("status", "active") == "active":
            return item
    return None


def choose_identity(
    *,
    customer=None,
    stage: str = "first_touch",
    preferred_key: Optional[str] = None,
    rule: Optional[dict] = None,
) -> dict:
    if preferred_key:
        found = get_identity_by_key(preferred_key)
        if found:
            return found

    if rule and rule.get("identity_key"):
        found = get_identity_by_key(rule["identity_key"])
        if found:
            return found

    active_items = [
        item for item in _load_identities()
        if item.get("status", "active") == "active"
    ]
    if not active_items:
        raise ValueError("没有可用的 identity 配置")

    for item in active_items:
        stages = item.get("default_for_stages") or []
        if stage in stages:
            return item

    return active_items[0]


def build_identity_context(identity: dict) -> dict:
    value_pillars = identity.get("value_pillars") or []
    tone = _safe_str(identity.get("tone")) or "专业、克制、直接"
    signature = _safe_str(identity.get("signature")) or "祝好"
    positioning = _safe_str(identity.get("positioning"))
    role_name = _safe_str(identity.get("role_name")) or _safe_str(identity.get("name")) or "顾问"

    return {
        "identity_key": identity.get("key"),
        "identity_name": _safe_str(identity.get("name")) or role_name,
        "identity_role_name": role_name,
        "identity_tone": tone,
        "identity_positioning": positioning,
        "identity_signature": signature,
        "identity_value_pillars": value_pillars,
        "identity_value_pillars_text": "；".join([_safe_str(x) for x in value_pillars if _safe_str(x)]),
    }