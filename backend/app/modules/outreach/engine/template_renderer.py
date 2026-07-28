#负责把模板中的变量真正填进去。
# app/modules/outreach/engine/template_renderer.py

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any


APP_DIR = Path(__file__).resolve().parents[3]
CONFIG_DIR = APP_DIR / "config" / "agent"
TEMPLATES_PATH = CONFIG_DIR / "prompt_templates.json"

VAR_PATTERN = re.compile(r"{{\s*([a-zA-Z0-9_]+)\s*}}")


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "；".join([str(x).strip() for x in value if str(x).strip()])
    return str(value).strip()


@lru_cache(maxsize=1)
def _load_templates() -> list[dict]:
    if not TEMPLATES_PATH.exists():
        raise FileNotFoundError(f"prompt_templates.json 不存在: {TEMPLATES_PATH}")

    data = json.loads(TEMPLATES_PATH.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        items = data.get("items", [])
    else:
        items = data

    if not isinstance(items, list):
        raise ValueError("prompt_templates.json 格式错误，必须是数组或包含 items 的对象")

    return items


def get_template_by_key(template_key: str) -> dict:
    for item in _load_templates():
        if item.get("key") == template_key and item.get("status", "active") == "active":
            return item
    raise ValueError(f"未找到 template_key={template_key} 的模板")


def render_text(template: str, context: dict) -> str:
    def repl(match: re.Match) -> str:
        key = match.group(1)
        return _safe_str(context.get(key, ""))

    text = VAR_PATTERN.sub(repl, template)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def render_template(template_key: str, context: dict) -> dict:
    tpl = get_template_by_key(template_key)

    subject_template = tpl.get("subject_template") or ""
    body_template = tpl.get("body_template") or ""

    return {
        "template_key": tpl.get("key"),
        "template_name": tpl.get("name"),
        "subject": render_text(subject_template, context),
        "body": render_text(body_template, context),
    }