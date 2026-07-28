from __future__ import annotations

from typing import Any


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "；".join([str(x).strip() for x in value if str(x).strip()])
    return str(value).strip()


def build_llm_prompts(
    *,
    identity: dict,
    rule: dict,
    knowledge_context: dict,
    business_profile: dict,
    scene_key: str = "first_touch",
) -> dict:
    target_company = _safe_str(knowledge_context.get("company_name")) or "the target company"
    target_industry = _safe_str(knowledge_context.get("industry")) or "its industry"
    target_country = _safe_str(knowledge_context.get("country")) or "its market"
    target_website = _safe_str(knowledge_context.get("website"))
    target_products = _safe_str(knowledge_context.get("main_products"))
    target_summary = _safe_str(knowledge_context.get("ai_summary_raw")) or _safe_str(knowledge_context.get("company_summary"))
    contact_name = _safe_str(knowledge_context.get("contact_name"))
    contact_role = _safe_str(knowledge_context.get("contact_role"))

    supplier_company = _safe_str(business_profile.get("company_name"))
    supplier_brand = _safe_str(business_profile.get("brand_name"))
    supplier_country = _safe_str(business_profile.get("country"))
    supplier_intro = _safe_str(business_profile.get("company_intro"))
    supplier_type = _safe_str(business_profile.get("company_type"))
    products_text = _safe_str(business_profile.get("products_text"))
    product_details_text = _safe_str(business_profile.get("product_details_text"))
    strengths_text = _safe_str(business_profile.get("company_strengths_text"))
    certifications_text = _safe_str(business_profile.get("certifications_text"))
    proof_points_text = _safe_str(business_profile.get("proof_points_text"))
    customer_cases_text = _safe_str(business_profile.get("customer_cases_text"))
    target_markets_text = _safe_str(business_profile.get("target_markets_text"))
    target_industries_text = _safe_str(business_profile.get("target_industries_text"))
    preferred_buyer_types_text = _safe_str(business_profile.get("preferred_buyer_types_text"))
    target_contact_roles_text = _safe_str(business_profile.get("target_contact_roles_text"))
    trade_rules_text = _safe_str(business_profile.get("trade_rules_text"))
    marketing_guardrails_text = _safe_str(business_profile.get("marketing_guardrails_text"))
    marketing_tone = _safe_str(business_profile.get("marketing_tone")) or "professional, concise and credible"
    language = _safe_str(business_profile.get("default_email_language")) or "English"
    signature = _safe_str(business_profile.get("signature"))
    missing_fields = business_profile.get("missing_fields") or []

    if missing_fields:
        raise ValueError(
            "请先在企业资料页完成配置，缺少字段: " + ", ".join([str(x) for x in missing_fields])
        )

    system_prompt = f"""
You are a senior B2B export sales representative writing a first-touch email to a real overseas prospect.

The sender is not selling AI software. The sender is selling the actual products configured below.
Never mention AI, agents, scraping, monitoring, databases, data collection, or how the prospect was found.

Return JSON only:
{{
  "subject": "...",
  "body": "..."
}}

Mandatory rules:
1. Write the email in {language}.
2. Sell only the supplier's configured products. Do not invent products, certifications, customers, production capacity, prices, lead times, or case studies.
3. Personalize using only evidence supplied about the target company. If evidence is weak, use cautious wording such as "It appears" or "I noticed your company works in...".
4. The opening must connect one target-company fact to one plausible product fit. Do not begin with a long sender introduction.
5. Keep the email concise. For English, aim for 90-170 words excluding the signature. For other languages, use a comparable length.
6. Use short paragraphs. No numbered report, no exaggerated marketing language, no generic praise.
7. Include one clear, low-pressure CTA: confirm whether the product category is relevant, request the right contact, or ask permission to send catalogue/specifications/quotation.
8. The subject should be specific and natural, normally 4-10 English words or a comparable length in another language.
9. Do not use spam-like claims such as best price, top quality, number one, guaranteed savings, urgent, exclusive offer.
10. End with the exact configured signature below. Do not add personal WeChat, Douyin, or any contact detail not present in the supplier profile.
11. Respect the configured target-customer boundaries, trade rules, and marketing guardrails. Never promise a condition that is absent from the knowledge base.
12. Use a {marketing_tone} tone.

Supplier profile:
- Company: {supplier_company}
- Brand: {supplier_brand}
- Company type: {supplier_type}
- Country: {supplier_country}
- Company introduction: {supplier_intro}
- Products: {products_text}
- Product details: {product_details_text}
- Target markets: {target_markets_text}
- Target industries: {target_industries_text}
- Preferred buyer types: {preferred_buyer_types_text}
- Target contact roles: {target_contact_roles_text}
- Company strengths: {strengths_text}
- Certifications: {certifications_text}
- Proof points: {proof_points_text}
- Customer cases: {customer_cases_text}
- Trade and delivery rules: {trade_rules_text}
- Marketing guardrails: {marketing_guardrails_text}

Exact signature:
{signature}
""".strip()

    customer_lines = [
        f"Target company: {target_company}",
        f"Country/market: {target_country}",
        f"Industry: {target_industry}",
    ]
    if target_website:
        customer_lines.append(f"Website: {target_website}")
    if target_products:
        customer_lines.append(f"Products/business: {target_products}")
    if target_summary:
        customer_lines.append(f"Website evidence/summary: {target_summary}")
    if contact_name:
        customer_lines.append(f"Contact name: {contact_name}")
    if contact_role:
        customer_lines.append(f"Contact role: {contact_role}")

    user_prompt = f"""
Create one first-touch B2B sales email based on the information below.

Target prospect:
{chr(10).join(customer_lines)}

Before writing, silently decide:
- which configured supplier product is most relevant;
- what evidence supports the fit;
- what must not be claimed because it is not verified.

The email should:
- show that the sender understands the prospect's business;
- introduce the most relevant product and no more than two verified strengths;
- ask one easy-to-answer question;
- use the exact configured signature;
- return only the JSON object.

Current scene: {scene_key}
Matched rule: {_safe_str(rule.get('rule_name'))}
""".strip()

    return {
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "meta": {
            "scene_key": scene_key,
            "identity_key": identity.get("identity_key"),
            "identity_name": identity.get("identity_name"),
            "rule_key": rule.get("key"),
            "rule_name": rule.get("rule_name"),
            "knowledge_key": knowledge_context.get("knowledge_key"),
            "supplier_company": supplier_company,
            "supplier_products": business_profile.get("product_names") or [],
            "email_language": language,
        },
    }
