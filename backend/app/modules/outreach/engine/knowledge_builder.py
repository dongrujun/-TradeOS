#负责把客户信息和你的业务知识拼成上下文。
# app/modules/outreach/engine/knowledge_builder.py

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from app.models.company_profile import CompanyProfile
from app.modules.outreach.engine.context_normalizer import (
    build_company_summary_zh,
    derive_extra_pain_points,
    infer_company_type_text,
    merge_pain_points,
    normalize_company_name,
    normalize_country,
    normalize_industry,
    normalize_main_products,
    normalize_subject_company_name,
    normalize_whitespace,
    safe_str,
)


APP_DIR = Path(__file__).resolve().parents[3]
CONFIG_DIR = APP_DIR / "config" / "agent"
KNOWLEDGE_PATH = CONFIG_DIR / "knowledge_base.json"


def _load_knowledge() -> dict:
    if not KNOWLEDGE_PATH.exists():
        raise FileNotFoundError(f"knowledge_base.json 不存在: {KNOWLEDGE_PATH}")

    data = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("knowledge_base.json 格式错误，必须是对象")
    return data


def _get_company_profile(db, customer) -> Optional[CompanyProfile]:
    profile_id = getattr(customer, "company_profile_id", None)
    if not profile_id:
        return None

    return db.query(CompanyProfile).filter(CompanyProfile.id == profile_id).first()


def _pick_first_non_empty(*values: Any) -> str:
    for value in values:
        text = normalize_whitespace(value)
        if text:
            return text
    return ""


def build_knowledge_context(
    *,
    db,
    customer,
    identity: dict,
    rule: dict,
    scene_key: str = "first_touch",
) -> dict:
    profile = _get_company_profile(db, customer)

    raw_company_name = _pick_first_non_empty(
        getattr(customer, "company_name", None),
        getattr(profile, "company_name", None),
        getattr(profile, "title", None),
    )
    company_name = normalize_company_name(raw_company_name, fallback="贵司")
    subject_company_name = normalize_subject_company_name(company_name)

    raw_industry = _pick_first_non_empty(
        getattr(customer, "industry", None),
        getattr(profile, "industry", None),
    )
    industry = normalize_industry(raw_industry, fallback="相关行业")

    raw_country = _pick_first_non_empty(
        getattr(customer, "country", None),
        getattr(profile, "country", None),
    )
    country = normalize_country(raw_country, fallback="海外市场")

    website = _pick_first_non_empty(
        getattr(customer, "website", None),
        getattr(profile, "official_site_url", None),
        getattr(profile, "website", None),
    )

    email = _pick_first_non_empty(
        getattr(customer, "email", None),
        getattr(profile, "email", None),
    )

    raw_main_products = _pick_first_non_empty(
        getattr(customer, "main_products", None),
        getattr(profile, "main_products", None),
        getattr(profile, "product_keywords", None),
    )
    main_products, main_products_short, main_products_list = normalize_main_products(raw_main_products, max_items=5)

    raw_ai_summary = _pick_first_non_empty(
        getattr(customer, "ai_summary", None),
        getattr(profile, "ai_summary", None),
    )

    kb_key = rule.get("knowledge_key")
    kb = (_load_knowledge().get(kb_key) or {}) if kb_key else {}

    default_pain_points = kb.get("default_pain_points") or []
    offer_strengths = kb.get("offer_strengths") or []
    proof_points = kb.get("proof_points") or []
    offer_summary = safe_str(kb.get("offer_summary"))
    closing_cta = safe_str(kb.get("closing_cta"))
    forbidden_words = kb.get("forbidden_words") or []

    company_type_text = infer_company_type_text(
        raw_company_name,
        raw_main_products,
        raw_ai_summary,
        getattr(customer, "industry", None),
        getattr(profile, "industry", None),
    )

    extra_pain_points = derive_extra_pain_points(
        has_email=bool(email),
        has_website=bool(website),
        score=getattr(customer, "score", None),
    )
    pain_points = merge_pain_points(default_pain_points, extra_pain_points)

    pain_points_text = ""
    if pain_points:
        pain_points_text = "常见瓶颈通常包括：" + "；".join(pain_points)

    offer_strengths_text = "；".join([safe_str(x) for x in offer_strengths if safe_str(x)])
    proof_points_text = "；".join([safe_str(x) for x in proof_points if safe_str(x)])

    company_summary = build_company_summary_zh(
        company_name=company_name,
        industry_zh=industry,
        main_products_short=main_products_short,
        ai_summary_raw=raw_ai_summary,
        company_type_text=company_type_text,
    )

    website_line = f"（{website}）" if website else ""
    main_products_line = f"，主营方向包括 {main_products_short}" if main_products_short else ""

    return {
        "scene_key": scene_key,
        "rule_key": rule.get("key"),
        "rule_name": rule.get("rule_name"),
        "knowledge_key": kb_key,

        "company_name_raw": raw_company_name,
        "company_name": company_name,
        "subject_company_name": subject_company_name,
        "industry_raw": raw_industry,
        "industry": industry,
        "country_raw": raw_country,
        "country": country,
        "website": website,
        "website_line": website_line,
        "customer_email": email,

        "main_products_raw": raw_main_products,
        "main_products": main_products,
        "main_products_short": main_products_short,
        "main_products_list": main_products_list,
        "main_products_line": main_products_line,

        "company_type_text": company_type_text,
        "company_summary": company_summary,
        "ai_summary_raw": raw_ai_summary,

        "pain_points": pain_points,
        "pain_points_text": pain_points_text,
        "offer_summary": offer_summary,
        "offer_strengths": offer_strengths,
        "offer_strengths_text": offer_strengths_text,
        "proof_points": proof_points,
        "proof_points_text": proof_points_text,
        "closing_cta": closing_cta,
        "forbidden_words": forbidden_words,

        "identity_key": identity.get("identity_key"),
        "identity_name": identity.get("identity_name"),
        "identity_role_name": identity.get("identity_role_name"),
        "identity_tone": identity.get("identity_tone"),
        "identity_positioning": identity.get("identity_positioning"),
        "identity_signature": identity.get("identity_signature"),
        "identity_value_pillars_text": identity.get("identity_value_pillars_text"),
    }