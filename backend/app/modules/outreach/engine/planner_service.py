#这是总控。

#它做的事情应该是：

#读取 customer
#解析 identity
#匹配 rule
#构建 knowledge context
#渲染 template
#生成 subject body
#写回 trade_outreach_tasks

# app/modules/outreach/engine/planner_service.py
# app/modules/outreach/engine/planner_service.py

from __future__ import annotations

from app.modules.outreach.engine.identity_manager import (
    build_identity_context,
    choose_identity,
)
from app.modules.outreach.engine.knowledge_builder import build_knowledge_context
from app.modules.outreach.engine.llm_writer import generate_email_with_llm
from app.modules.outreach.engine.prompt_builder import build_llm_prompts
from app.modules.outreach.engine.rule_matcher import match_rule_for_customer
from app.modules.outreach.engine.business_profile_manager import build_business_profile_context


def generate_outreach_draft(
    *,
    db,
    customer,
    scene_key: str = "first_touch",
    preferred_identity_key: str | None = None,
) -> dict:
    """
    正式 AI 开发信引擎：
    customer -> rule -> identity -> knowledge -> prompt -> llm -> subject/body
    """

    rule = match_rule_for_customer(customer, scene_key=scene_key)

    identity_raw = choose_identity(
        customer=customer,
        stage=scene_key,
        preferred_key=preferred_identity_key,
        rule=rule,
    )
    identity = build_identity_context(identity_raw)

    knowledge_context = build_knowledge_context(
        db=db,
        customer=customer,
        identity=identity,
        rule=rule,
        scene_key=scene_key,
    )

    business_profile = build_business_profile_context()

    prompts = build_llm_prompts(
        identity=identity,
        rule=rule,
        knowledge_context=knowledge_context,
        business_profile=business_profile,
        scene_key=scene_key,
    )

    llm_result = generate_email_with_llm(
        system_prompt=prompts["system_prompt"],
        user_prompt=prompts["user_prompt"],
    )

    subject = (llm_result.get("subject") or "").strip()
    body = (llm_result.get("body") or "").strip()

    if not subject:
        raise ValueError("AI 生成开发信主题失败：subject 为空")

    if not body:
        raise ValueError("AI 生成开发信正文失败：body 为空")

    return {
        "subject": subject,
        "body": body,
        "identity_key": identity.get("identity_key"),
        "identity_name": identity.get("identity_name"),
        "rule_key": rule.get("key"),
        "rule_name": rule.get("rule_name"),
        "template_key": rule.get("template_key"),
        "template_name": None,
        "knowledge_key": knowledge_context.get("knowledge_key"),
        "matched_tags": rule.get("_matched_tags", []),
        "llm_model": llm_result.get("model"),
        "context_preview": {
            "company_name": knowledge_context.get("company_name"),
            "industry": knowledge_context.get("industry"),
            "main_products_short": knowledge_context.get("main_products_short"),
            "offer_summary": knowledge_context.get("offer_summary"),
            "supplier_company": business_profile.get("company_name"),
            "supplier_products": business_profile.get("product_names"),
        },
        "prompt_preview": {
            "system_prompt": prompts["system_prompt"][:500],
            "user_prompt": prompts["user_prompt"][:800],
        },
    }