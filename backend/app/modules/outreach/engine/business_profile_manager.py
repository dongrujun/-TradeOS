from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


APP_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = APP_DIR.parent
PROFILE_TEMPLATE_PATH = APP_DIR / "config" / "agent" / "business_profile.example.json"
DEFAULT_PROFILE_PATH = BACKEND_DIR / "data" / "business_profile.json"
_WRITE_LOCK = threading.Lock()


def _profile_path(path: str | Path | None = None) -> Path:
    if path:
        return Path(path)
    configured = os.getenv("BUSINESS_PROFILE_PATH", "").strip()
    return Path(configured) if configured else DEFAULT_PROFILE_PATH


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _clean_list(value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.replace("；", "\n").replace(";", "\n").splitlines()
    if not isinstance(value, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in value:
        text = _clean_text(item)
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _normalize_product(item: Any) -> dict[str, Any] | None:
    if isinstance(item, str):
        item = {"name": item}
    if not isinstance(item, dict):
        return None
    name = _clean_text(item.get("name"))
    if not name:
        return None
    return {
        "name": name,
        "category": _clean_text(item.get("category")),
        "description": _clean_text(item.get("description")),
        "aliases": _clean_list(item.get("aliases")),
        "applications": _clean_list(item.get("applications")),
        "customer_types": _clean_list(item.get("customer_types")),
        "problems_solved": _clean_list(item.get("problems_solved")),
        "strengths": _clean_list(item.get("strengths")),
        "certifications": _clean_list(item.get("certifications")),
        "price_range": _clean_text(item.get("price_range")),
        "moq": _clean_text(item.get("moq")),
        "delivery_cycle": _clean_text(item.get("delivery_cycle")),
    }


def _normalize_marketing_asset(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    body = _clean_text(item.get("body"))
    if not body:
        return None
    created_at = _clean_text(item.get("created_at"))
    if not created_at:
        created_at = datetime.now(timezone.utc).isoformat()
    return {
        "id": _clean_text(item.get("id")) or created_at,
        "title": _clean_text(item.get("title")) or _clean_text(item.get("subject")) or "营销话术",
        "channel": _clean_text(item.get("channel")) or "email",
        "objective": _clean_text(item.get("objective")) or "first_touch",
        "product_name": _clean_text(item.get("product_name")),
        "target_market": _clean_text(item.get("target_market")),
        "target_customer": _clean_text(item.get("target_customer")),
        "language": _clean_text(item.get("language")) or "English",
        "subject": _clean_text(item.get("subject")),
        "body": body,
        "created_at": created_at,
    }


def normalize_business_profile(raw: dict[str, Any] | None) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    sender_raw = raw.get("sender") if isinstance(raw.get("sender"), dict) else {}

    products: list[dict[str, Any]] = []
    for item in raw.get("products") or []:
        normalized = _normalize_product(item)
        if normalized:
            products.append(normalized)

    marketing_assets: list[dict[str, Any]] = []
    for item in raw.get("marketing_assets") or []:
        normalized = _normalize_marketing_asset(item)
        if normalized:
            marketing_assets.append(normalized)
    marketing_assets = marketing_assets[-50:]

    profile = {
        "knowledge_base_version": "business-brain-v1",
        "profile_status": _clean_text(raw.get("profile_status")) or "needs_configuration",
        "company_name": _clean_text(raw.get("company_name")),
        "brand_name": _clean_text(raw.get("brand_name")),
        "company_type": _clean_text(raw.get("company_type")),
        "website": _clean_text(raw.get("website")),
        "country": _clean_text(raw.get("country")) or "China",
        "established_year": _clean_text(raw.get("established_year")),
        "employee_scale": _clean_text(raw.get("employee_scale")),
        "factory_scale": _clean_text(raw.get("factory_scale")),
        "company_intro": _clean_text(raw.get("company_intro")),
        "export_markets": _clean_list(raw.get("export_markets")),
        "products": products,
        "target_markets": _clean_list(raw.get("target_markets")),
        "target_industries": _clean_list(raw.get("target_industries")),
        "preferred_buyer_types": _clean_list(raw.get("preferred_buyer_types")),
        "target_contact_roles": _clean_list(raw.get("target_contact_roles")),
        "excluded_company_types": _clean_list(raw.get("excluded_company_types")),
        "excluded_keywords": _clean_list(raw.get("excluded_keywords")),
        "discovery_notes": _clean_text(raw.get("discovery_notes")),
        "company_strengths": _clean_list(raw.get("company_strengths")),
        "certifications": _clean_list(raw.get("certifications")),
        "proof_points": _clean_list(raw.get("proof_points")),
        "customer_cases": _clean_list(raw.get("customer_cases")),
        "trade_terms": _clean_list(raw.get("trade_terms")),
        "payment_terms": _clean_list(raw.get("payment_terms")),
        "moq": _clean_text(raw.get("moq")),
        "delivery_lead_time": _clean_text(raw.get("delivery_lead_time")),
        "warranty": _clean_text(raw.get("warranty")),
        "sample_policy": _clean_text(raw.get("sample_policy")),
        "customization_policy": _clean_text(raw.get("customization_policy")),
        "after_sales_policy": _clean_text(raw.get("after_sales_policy")),
        "default_email_language": _clean_text(raw.get("default_email_language")) or "English",
        "marketing_tone": _clean_text(raw.get("marketing_tone")) or "专业、简洁、可信",
        "marketing_guardrails": _clean_list(raw.get("marketing_guardrails")),
        "marketing_assets": marketing_assets,
        "sender": {
            "name": _clean_text(sender_raw.get("name")),
            "title": _clean_text(sender_raw.get("title")) or "International Sales",
            "email": _clean_text(sender_raw.get("email")),
            "whatsapp": _clean_text(sender_raw.get("whatsapp")),
            "phone": _clean_text(sender_raw.get("phone")),
        },
    }

    missing = validate_business_profile(profile)
    profile["profile_status"] = "ready" if not missing else "needs_configuration"
    return profile


def validate_business_profile(profile: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    company_name = _clean_text(profile.get("company_name"))
    if not company_name or company_name == "请填写公司名称":
        missing.append("company_name")

    products = profile.get("products") or []
    valid_products = [
        p for p in products
        if isinstance(p, dict)
        and _clean_text(p.get("name"))
        and _clean_text(p.get("name")) != "请填写主营产品"
    ]
    if not valid_products:
        missing.append("products")

    sender = profile.get("sender") if isinstance(profile.get("sender"), dict) else {}
    sender_name = _clean_text(sender.get("name"))
    if not sender_name or sender_name == "请填写发件人姓名":
        missing.append("sender.name")

    return missing


def calculate_completion(profile: dict[str, Any]) -> tuple[int, dict[str, bool]]:
    products = profile.get("products") or []
    sender = profile.get("sender") or {}

    company_ready = bool(
        _clean_text(profile.get("company_name"))
        and _clean_text(profile.get("company_intro"))
        and _clean_text(profile.get("website"))
    )
    products_ready = bool(products) and all(
        _clean_text(item.get("name"))
        and (item.get("applications") or item.get("customer_types") or item.get("description"))
        for item in products
        if isinstance(item, dict)
    )
    targeting_ready = bool(
        profile.get("target_markets")
        and profile.get("preferred_buyer_types")
        and (profile.get("target_industries") or profile.get("target_contact_roles"))
    )
    proof_ready = bool(
        profile.get("company_strengths")
        and (profile.get("proof_points") or profile.get("customer_cases") or profile.get("certifications"))
        and (_clean_text(profile.get("delivery_lead_time")) or profile.get("trade_terms"))
    )
    sender_ready = bool(_clean_text(sender.get("name")) and (_clean_text(sender.get("email")) or _clean_text(sender.get("whatsapp"))))

    section_status = {
        "company": company_ready,
        "products": products_ready,
        "targeting": targeting_ready,
        "proof_and_trade": proof_ready,
        "sender": sender_ready,
    }
    weights = {
        "company": 20,
        "products": 25,
        "targeting": 25,
        "proof_and_trade": 20,
        "sender": 10,
    }
    score = sum(weights[key] for key, ready in section_status.items() if ready)
    return score, section_status


def load_business_profile(path: str | Path | None = None) -> dict[str, Any]:
    target = _profile_path(path)
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        if PROFILE_TEMPLATE_PATH.exists():
            shutil.copyfile(PROFILE_TEMPLATE_PATH, target)
        else:
            target.write_text("{}\n", encoding="utf-8")
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("business_profile.json 必须是 JSON 对象")
    return normalize_business_profile(raw)


def save_business_profile(profile: dict[str, Any], path: str | Path | None = None) -> dict[str, Any]:
    target = _profile_path(path)
    normalized = normalize_business_profile(profile)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path = target.with_suffix(target.suffix + ".tmp")

    with _WRITE_LOCK:
        temp_path.write_text(
            json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temp_path.replace(target)

    return normalized


def build_business_profile_context(profile: dict[str, Any] | None = None) -> dict[str, Any]:
    profile = normalize_business_profile(profile) if profile is not None else load_business_profile()
    products = profile.get("products") or []

    product_names = [_clean_text(item.get("name")) for item in products if isinstance(item, dict)]
    product_names = [name for name in product_names if name and name != "请填写主营产品"]

    product_details: list[str] = []
    product_search_terms: list[str] = []
    for item in products:
        if not isinstance(item, dict):
            continue
        name = _clean_text(item.get("name"))
        if not name or name == "请填写主营产品":
            continue
        details: list[str] = []
        if item.get("category"):
            details.append("category: " + _clean_text(item.get("category")))
        if item.get("description"):
            details.append("description: " + _clean_text(item.get("description")))
        if item.get("applications"):
            details.append("applications: " + ", ".join(item["applications"]))
        if item.get("customer_types"):
            details.append("target customers: " + ", ".join(item["customer_types"]))
        if item.get("problems_solved"):
            details.append("problems solved: " + ", ".join(item["problems_solved"]))
        if item.get("strengths"):
            details.append("strengths: " + ", ".join(item["strengths"]))
        if item.get("certifications"):
            details.append("certifications: " + ", ".join(item["certifications"]))
        if item.get("price_range"):
            details.append("price range: " + _clean_text(item.get("price_range")))
        if item.get("moq"):
            details.append("MOQ: " + _clean_text(item.get("moq")))
        if item.get("delivery_cycle"):
            details.append("delivery cycle: " + _clean_text(item.get("delivery_cycle")))
        aliases = item.get("aliases") or []
        if aliases:
            details.append("aliases: " + ", ".join(aliases))
        product_details.append(f"{name}" + (f" ({'; '.join(details)})" if details else ""))
        product_search_terms.extend([name, *aliases, *(item.get("applications") or [])])

    sender = profile.get("sender") or {}
    signature_lines = [
        _clean_text(sender.get("name")),
        _clean_text(sender.get("title")),
        _clean_text(profile.get("company_name")),
    ]
    if _clean_text(sender.get("email")):
        signature_lines.append(f"Email: {_clean_text(sender.get('email'))}")
    if _clean_text(sender.get("whatsapp")):
        signature_lines.append(f"WhatsApp: {_clean_text(sender.get('whatsapp'))}")
    elif _clean_text(sender.get("phone")):
        signature_lines.append(f"Tel: {_clean_text(sender.get('phone'))}")
    if _clean_text(profile.get("website")):
        signature_lines.append(_clean_text(profile.get("website")))

    missing_fields = validate_business_profile(profile)
    completion_score, section_status = calculate_completion(profile)

    trade_parts = []
    for label, value in [
        ("Trade terms", profile.get("trade_terms")),
        ("Payment terms", profile.get("payment_terms")),
        ("MOQ", profile.get("moq")),
        ("Delivery lead time", profile.get("delivery_lead_time")),
        ("Warranty", profile.get("warranty")),
        ("Sample policy", profile.get("sample_policy")),
        ("Customization", profile.get("customization_policy")),
        ("After-sales", profile.get("after_sales_policy")),
    ]:
        if isinstance(value, list) and value:
            trade_parts.append(f"{label}: " + ", ".join(value))
        elif _clean_text(value):
            trade_parts.append(f"{label}: {_clean_text(value)}")

    return {
        **profile,
        "is_configured": not missing_fields,
        "missing_fields": missing_fields,
        "completion_score": completion_score,
        "section_status": section_status,
        "product_names": product_names,
        "product_search_terms": _clean_list(product_search_terms),
        "products_text": "；".join(product_names),
        "product_details_text": "\n".join(product_details),
        "company_strengths_text": "；".join(profile.get("company_strengths") or []),
        "certifications_text": "；".join(profile.get("certifications") or []),
        "proof_points_text": "；".join(profile.get("proof_points") or []),
        "customer_cases_text": "；".join(profile.get("customer_cases") or []),
        "target_markets_text": "；".join(profile.get("target_markets") or []),
        "target_industries_text": "；".join(profile.get("target_industries") or []),
        "preferred_buyer_types_text": "；".join(profile.get("preferred_buyer_types") or []),
        "target_contact_roles_text": "；".join(profile.get("target_contact_roles") or []),
        "excluded_company_types_text": "；".join(profile.get("excluded_company_types") or []),
        "excluded_keywords_text": "；".join(profile.get("excluded_keywords") or []),
        "trade_rules_text": "\n".join(trade_parts),
        "marketing_guardrails_text": "；".join(profile.get("marketing_guardrails") or []),
        "signature": "\n".join([line for line in signature_lines if line]),
    }
