from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.team_auth import resolve_user_from_db, user_from_headers_or_token
from app.modules.outreach.engine.business_profile_manager import (
    build_business_profile_context,
    load_business_profile,
    save_business_profile,
)
from app.modules.outreach.engine.llm_writer import generate_email_with_llm


router = APIRouter(prefix="/settings/business-profile", tags=["business-profile"])


class ProductProfile(BaseModel):
    name: str
    category: str = ""
    description: str = ""
    aliases: list[str] = Field(default_factory=list)
    applications: list[str] = Field(default_factory=list)
    customer_types: list[str] = Field(default_factory=list)
    problems_solved: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    price_range: str = ""
    moq: str = ""
    delivery_cycle: str = ""


class SenderProfile(BaseModel):
    name: str = ""
    title: str = "International Sales"
    email: str = ""
    whatsapp: str = ""
    phone: str = ""


class MarketingAsset(BaseModel):
    id: str = ""
    title: str = ""
    channel: str = "email"
    objective: str = "first_touch"
    product_name: str = ""
    target_market: str = ""
    target_customer: str = ""
    language: str = "English"
    subject: str = ""
    body: str = ""
    created_at: str = ""


class BusinessProfilePayload(BaseModel):
    company_name: str = ""
    brand_name: str = ""
    company_type: str = ""
    website: str = ""
    country: str = "China"
    established_year: str = ""
    employee_scale: str = ""
    factory_scale: str = ""
    company_intro: str = ""
    export_markets: list[str] = Field(default_factory=list)
    products: list[ProductProfile] = Field(default_factory=list)
    target_markets: list[str] = Field(default_factory=list)
    target_industries: list[str] = Field(default_factory=list)
    preferred_buyer_types: list[str] = Field(default_factory=list)
    target_contact_roles: list[str] = Field(default_factory=list)
    excluded_company_types: list[str] = Field(default_factory=list)
    excluded_keywords: list[str] = Field(default_factory=list)
    discovery_notes: str = ""
    company_strengths: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    proof_points: list[str] = Field(default_factory=list)
    customer_cases: list[str] = Field(default_factory=list)
    trade_terms: list[str] = Field(default_factory=list)
    payment_terms: list[str] = Field(default_factory=list)
    moq: str = ""
    delivery_lead_time: str = ""
    warranty: str = ""
    sample_policy: str = ""
    customization_policy: str = ""
    after_sales_policy: str = ""
    default_email_language: str = "English"
    marketing_tone: str = "专业、简洁、可信"
    marketing_guardrails: list[str] = Field(default_factory=list)
    marketing_assets: list[MarketingAsset] = Field(default_factory=list)
    sender: SenderProfile = Field(default_factory=SenderProfile)


class MarketingCopyPayload(BaseModel):
    channel: str = "email"
    objective: str = "first_touch"
    target_market: str = ""
    target_customer: str = ""
    target_contact_role: str = ""
    product_name: str = ""
    tone: str = ""
    language: str = ""
    extra_instruction: str = ""


def _require_user(request: Request, db: Session) -> dict[str, Any]:
    user = resolve_user_from_db(db, user_from_headers_or_token(request))
    if not user.get("id"):
        raise PermissionError("请先登录后再修改企业大脑")
    return user


def _select_product(profile: dict[str, Any], product_name: str) -> dict[str, Any]:
    products = profile.get("products") or []
    target = str(product_name or "").strip().lower()
    if target:
        for product in products:
            if str(product.get("name") or "").strip().lower() == target:
                return product
    return products[0] if products else {}


@router.get("")
def get_business_profile(request: Request, db: Session = Depends(get_db)):
    try:
        _require_user(request, db)
        profile = load_business_profile()
        return {"success": True, "data": build_business_profile_context(profile)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("")
def update_business_profile(
    request: Request,
    payload: BusinessProfilePayload,
    db: Session = Depends(get_db),
):
    try:
        _require_user(request, db)
        profile = save_business_profile(payload.model_dump())
        return {
            "success": True,
            "message": "企业大脑已保存并对所有 Agent 生效",
            "data": build_business_profile_context(profile),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/generate-copy")
def generate_marketing_copy(
    request: Request,
    payload: MarketingCopyPayload,
    db: Session = Depends(get_db),
):
    try:
        _require_user(request, db)
        profile = build_business_profile_context(load_business_profile())
        if not profile.get("is_configured"):
            missing = "、".join(profile.get("missing_fields") or [])
            raise ValueError(f"请先补全企业大脑基础资料：{missing}")

        product = _select_product(profile, payload.product_name)
        if not product:
            raise ValueError("企业大脑中还没有可用产品")

        channel_names = {
            "email": "开发邮件",
            "whatsapp": "WhatsApp 消息",
            "linkedin": "LinkedIn 私信",
            "exhibition": "展会邀约",
            "follow_up": "跟进消息",
        }
        objective_names = {
            "first_touch": "首次触达",
            "follow_up": "跟进未回复客户",
            "product_recommendation": "推荐匹配产品",
            "reactivation": "重新激活沉默客户",
            "meeting": "邀请会议或演示",
        }

        language = payload.language.strip() or profile.get("default_email_language") or "English"
        tone = payload.tone.strip() or profile.get("marketing_tone") or "专业、简洁、可信"
        channel_name = channel_names.get(payload.channel, payload.channel or "开发邮件")
        objective_name = objective_names.get(payload.objective, payload.objective or "首次触达")

        system_prompt = f"""
You are a senior B2B export marketing copywriter working from a verified company knowledge base.
Generate one {channel_name} for {objective_name}.
Return JSON only: {{"subject":"...","body":"..."}}.

Strict rules:
1. Write in {language}.
2. Use only facts in the company knowledge base. Never invent prices, certifications, trade_customers, capacity, delivery time, guarantees, or product functions.
3. Tone: {tone}.
4. Make the message specific to the selected product, target market, and customer type.
5. Keep it concise and natural. Avoid empty praise and exaggerated claims.
6. Include one low-pressure next step.
7. For WhatsApp or LinkedIn, subject should be a short internal label and body should fit that channel.
8. Follow all marketing guardrails below.

Company knowledge base:
Company: {profile.get('company_name')}
Brand: {profile.get('brand_name')}
Company type: {profile.get('company_type')}
Company introduction: {profile.get('company_intro')}
Selected product: {product.get('name')}
Product category: {product.get('category')}
Product description: {product.get('description')}
Applications: {'; '.join(product.get('applications') or [])}
Target trade_customers: {'; '.join(product.get('customer_types') or [])}
Problems solved: {'; '.join(product.get('problems_solved') or [])}
Verified product strengths: {'; '.join(product.get('strengths') or [])}
Product certifications: {'; '.join(product.get('certifications') or [])}
Company strengths: {profile.get('company_strengths_text')}
Certifications: {profile.get('certifications_text')}
Proof points: {profile.get('proof_points_text')}
Customer cases: {profile.get('customer_cases_text')}
Trade and delivery rules: {profile.get('trade_rules_text')}
Marketing guardrails: {profile.get('marketing_guardrails_text')}
Exact sender signature:
{profile.get('signature')}
""".strip()

        user_prompt = f"""
Create the message now.
Target market: {payload.target_market or profile.get('target_markets_text') or 'not specified'}
Target customer: {payload.target_customer or profile.get('preferred_buyer_types_text') or 'not specified'}
Target contact role: {payload.target_contact_role or profile.get('target_contact_roles_text') or 'not specified'}
Objective: {objective_name}
Channel: {channel_name}
Additional instruction: {payload.extra_instruction or 'none'}

Use the exact sender signature when the channel normally needs a signature.
Return only the JSON object.
""".strip()

        result = generate_email_with_llm(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        return {
            "success": True,
            "message": "营销话术已基于企业大脑生成",
            "data": {
                "subject": result.get("subject"),
                "body": result.get("body"),
                "model": result.get("model"),
                "product_name": product.get("name"),
                "channel": payload.channel,
                "objective": payload.objective,
                "language": language,
            },
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
