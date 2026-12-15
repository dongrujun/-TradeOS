import json
import os
import re
from typing import Any

from sqlalchemy.orm import Session
from dotenv import load_dotenv

from app.models.company_profile import CompanyProfile
from app.config.china_regions import PROVINCE_MAP, CITY_MAP
from app.core.config import settings

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


load_dotenv()


BAD_EMAIL_DOMAINS = {"example.com", "test.com", "demo.com", "sample.com"}
FREE_EMAIL_DOMAINS = {
    "gmail.com", "hotmail.com", "outlook.com", "yahoo.com",
    "163.com", "126.com", "qq.com", "vip.163.com", "yeah.net",
    "sina.com", "foxmail.com", "live.com", "msn.com", "aol.com",
}


SYSTEM_PROMPT = """
你是一个 B2B 外贸海外买家画像与匹配度分析助手。

输入包括：用户的搜索要求（通常包含用户销售的产品、目标国家和买家类型），以及候选公司的官网资料。
你的任务是提取公司事实，并判断该公司是否可能购买、使用或分销用户销售的产品。

严格输出 JSON，不要解释，不要 markdown：
{
  "company_name": "正式公司名",
  "country": "国家",
  "province": "州/省",
  "city": "城市",
  "industry": "行业",
  "main_products": "候选公司主营产品或业务",
  "company_type": "公司实际类型",
  "buyer_type": "distributor/importer/wholesaler/end-user manufacturer/retailer/contractor/other",
  "contact_name": "联系人，没有则空",
  "contact_role": "职位，没有则空",
  "company_address": "地址",
  "postal_code": "邮编",
  "email": "真实公开邮箱，没有则空",
  "phone": "真实公开电话，没有则空",
  "whatsapp": "真实公开 WhatsApp，没有则空",
  "linkedin_url": "LinkedIn，没有则空",
  "purchase_fit_reason": "为什么可能购买、使用或分销搜索产品",
  "recommended_pitch": "建议从什么产品价值或应用场景切入",
  "disqualifiers": ["排除或风险因素"],
  "pain_points": ["与采购或供应有关的可能痛点，必须基于事实谨慎表达"],
  "tags": ["buyer_type", "行业", "匹配标签"],
  "priority": "high/medium/low",
  "score": 0,
  "company_summary": "简洁公司画像与匹配判断"
}

规则：
1. score 衡量其成为用户产品潜在买家的可能性，不是网站质量分。0-100。
2. 高分必须有官网业务证据支持；不能因为有邮箱就高分。
3. 直接竞争的同类出口供应商通常低分，除非其业务明确会采购该部件、设备或材料。
4. 经销商、进口商、批发商、零售商、工程公司或实际使用该产品的制造企业可以高分。
5. 不得编造采购计划、联系人、邮箱、认证、营收或项目。
6. 不确定的信息留空或在 reason 中使用“可能”。
7. company_name 不要使用 SEO 标题；email 不确定就留空。
""".strip()


def _safe_json_loads(text: str) -> dict[str, Any]:
    text = (text or "").strip()

    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    return json.loads(text)


def _join_if_list(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        cleaned = [str(x).strip() for x in value if str(x).strip()]
        return ", ".join(cleaned) if cleaned else None
    value = str(value).strip()
    return value or None


def _ensure_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return []
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            return [value]
    return []


def _normalize_phone_like(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        parts = [str(x).strip() for x in value if str(x).strip()]
        return ", ".join(parts) if parts else None
    text = str(value).strip()
    return text or None


def _extract_whatsapp_from_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = re.search(r"(\+?\d[\d\-\s\(\)]{6,}\d)", text)
    if match:
        return match.group(1).strip()
    return text


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _clean_company_name(value: Any) -> str:
    if value is None:
        return ""
    name = str(value).strip()
    if not name:
        return ""

    low = name.lower()

    for prefix in ["about - ", "about us - ", "home - ", "contact - "]:
        if low.startswith(prefix):
            name = name[len(prefix):].strip(" -|")
            low = name.lower()
            break

    bad_terms = [
        "wholesale", "for sale", "manufacturers suppliers factory",
        "suppliers, manufacturers, factory", "custom", "top precision",
        "machine shop since", "cnc machining parts", "metal stamping",
        "beauty accessories"
    ]

    if sum(1 for x in bad_terms if x in low) >= 2:
        return ""

    if "manufacturer" in low and not any(k in low for k in ["co., ltd", "company", "inc", "corp", "llc", "group"]):
        return ""

    if "supplier" in low and not any(k in low for k in ["co., ltd", "company", "inc", "corp", "llc", "group"]):
        return ""

    return name


def _extract_company_name_from_summary(summary: str) -> str:
    summary = _normalize_text(summary)
    if not summary:
        return ""

    patterns = [
        r"([A-Z][A-Za-z0-9&.,\-\s]{2,80}?(?:Co\.,?\s*Ltd\.?|Company Limited|Limited|Inc\.?|Corp\.?|LLC|Group))",
        r"(Shenchi Technology)",
        r"(Sino Industries)",
        r"(Neapco)",
        r"(Turntech)",
        r"(Shangshi)",
        r"(Mory CNC)",
    ]

    for pattern in patterns:
        m = re.search(pattern, summary, re.I)
        if m:
            name = str(m.group(1)).strip()
            cleaned = _clean_company_name(name)
            if cleaned:
                return cleaned

    return ""


def _domain_to_name(domain: str) -> str:
    if not domain:
        return ""
    host = domain.replace("www.", "").split(".")[0]
    host = host.replace("-", " ").replace("_", " ").strip()
    if not host:
        return ""
    parts = host.split()
    return " ".join(x.capitalize() for x in parts)


def _pick_better_company_name(ai_name: str, existing_name: str, about_summary: str, domain: str) -> str:
    ai_name = _clean_company_name(ai_name)
    existing_name = _clean_company_name(existing_name)

    if ai_name:
        return ai_name

    summary_name = _extract_company_name_from_summary(about_summary)
    if summary_name:
        return summary_name

    if existing_name:
        return existing_name

    return _domain_to_name(domain)


def _normalize_country(value: str) -> str:
    v = _normalize_text(value)
    if not v:
        return ""
    low = v.lower()
    if low in {"china", "cn", "prc", "中国"}:
        return "China"
    return v


def _normalize_province(value: str) -> str:
    v = _normalize_text(value)
    if not v:
        return ""
    for zh, en in PROVINCE_MAP.items():
        if v == zh or v.lower() == en.lower():
            return en
    return v


def _normalize_city(value: str) -> str:
    v = _normalize_text(value)
    if not v:
        return ""
    for zh, en in CITY_MAP.items():
        if v == zh or v.lower() == en.lower():
            return en
    return v


def _infer_region_from_text(*texts: str) -> tuple[str, str]:
    joined = " ".join([t for t in texts if t]).strip()
    if not joined:
        return "", ""

    province = ""
    city = ""
    lower_joined = joined.lower()

    for zh, en in PROVINCE_MAP.items():
        if zh in joined or en.lower() in lower_joined:
            province = en
            break

    for zh, en in CITY_MAP.items():
        if zh in joined or en.lower() in lower_joined:
            city = en
            break

    if not province and city:
        city_to_province = {
            "Hangzhou": "Zhejiang",
            "Ningbo": "Zhejiang",
            "Wenzhou": "Zhejiang",
            "Taizhou": "Zhejiang",
            "Shaoxing": "Zhejiang",
            "Jiaxing": "Zhejiang",
            "Jinhua": "Zhejiang",
            "Huzhou": "Zhejiang",
            "Yiwu": "Zhejiang",
            "Wenling": "Zhejiang",
            "Farmington Hills": "Michigan",
        }
        province = city_to_province.get(city, "")

    return province, city


def _normalize_email(value: Any, domain: str = "") -> str:
    if value is None:
        return ""
    email = str(value).strip().lower()
    if not email or "@" not in email:
        return ""

    local, email_domain = email.split("@", 1)
    if not local or not email_domain:
        return ""

    if email_domain in BAD_EMAIL_DOMAINS:
        return ""

    if local in {"example", "test", "demo", "sample"}:
        return ""

    return email


def _pick_better_email(ai_email: str, existing_email: str, domain: str) -> str:
    ai_email = _normalize_email(ai_email, domain)
    existing_email = _normalize_email(existing_email, domain)

    def score(email: str) -> int:
        if not email:
            return -999
        local, email_domain = email.split("@", 1)
        score_value = 0
        site_core = domain.replace("www.", "").split(".")[0] if domain else ""

        if site_core and site_core in email_domain:
            score_value += 100
        if email_domain not in FREE_EMAIL_DOMAINS:
            score_value += 40
        else:
            score_value -= 10
        if local in {"info", "sales", "contact", "service", "office"}:
            score_value += 10
        else:
            score_value += 20
        return score_value

    best = sorted([ai_email, existing_email], key=score, reverse=True)[0]
    return best if score(best) > -999 else ""


def _build_user_prompt(company: CompanyProfile, keyword: str | None = None) -> str:
    official_site_url = getattr(company, "official_site_url", None)
    domain = getattr(company, "domain", None)

    if not official_site_url and domain:
        official_site_url = f"https://{domain}"

    base_info = {
        "company_name": getattr(company, "company_name", "") or "",
        "official_site_url": official_site_url or "",
        "source_page_url": getattr(company, "source_page_url", "") or "",
        "domain": domain or "",
        "country": getattr(company, "country", "") or "",
        "province": getattr(company, "province", "") or "",
        "city": getattr(company, "city", "") or "",
        "address_line": getattr(company, "address_line", "") or "",
        "postal_code": getattr(company, "postal_code", "") or "",
        "industry": getattr(company, "industry", "") or "",
        "company_type": getattr(company, "company_type", "") or "",
        "contact_email": getattr(company, "contact_email", "") or "",
        "contact_phone": getattr(company, "contact_phone", "") or "",
        "contact_name": getattr(company, "contact_name", "") or "",
        "contact_role": getattr(company, "contact_role", "") or "",
        "whatsapp": getattr(company, "whatsapp", "") or "",
        "linkedin_url": getattr(company, "linkedin_url", "") or "",
        "about_summary": getattr(company, "about_summary", "") or "",
        "ai_summary": getattr(company, "ai_summary", "") or "",
        "main_products": getattr(company, "main_products", "") or "",
        "main_business": getattr(company, "main_business", "") or "",
        "pain_points": getattr(company, "pain_points", "") or "",
    }

    return f"""
用户的海外买家搜索要求：
{keyword or ""}

候选公司官网与基础资料：
{json.dumps(base_info, ensure_ascii=False, indent=2)}

请判断该公司是否可能购买、使用或分销搜索要求中的产品，并输出规定的结构化 JSON。
""".strip()


def _normalize_ai_data(data: dict[str, Any], company: CompanyProfile | None = None) -> dict[str, Any]:
    data.setdefault("company_name", "")
    data.setdefault("country", "")
    data.setdefault("province", "")
    data.setdefault("city", "")
    data.setdefault("industry", "")
    data.setdefault("main_products", "")
    data.setdefault("company_type", "")
    data.setdefault("contact_name", "")
    data.setdefault("contact_role", "")
    data.setdefault("company_address", "")
    data.setdefault("postal_code", "")
    data.setdefault("email", "")
    data.setdefault("phone", "")
    data.setdefault("whatsapp", "")
    data.setdefault("linkedin_url", "")
    data.setdefault("pain_points", "")
    data.setdefault("tags", [])
    data.setdefault("priority", "low")
    data.setdefault("score", 0)
    data.setdefault("ai_summary", "")
    data.setdefault("company_summary", "")
    data.setdefault("buyer_type", "")
    data.setdefault("purchase_fit_reason", "")
    data.setdefault("recommended_pitch", "")
    data.setdefault("disqualifiers", [])

    if data["priority"] not in {"high", "medium", "low"}:
        data["priority"] = "low"

    try:
        data["score"] = int(data["score"])
    except Exception:
        data["score"] = 0

    data["score"] = max(0, min(100, data["score"]))

    data["tags"] = _ensure_list(data.get("tags"))
    data["disqualifiers"] = _ensure_list(data.get("disqualifiers"))
    data["buyer_type"] = str(data.get("buyer_type") or "").strip()
    data["purchase_fit_reason"] = str(data.get("purchase_fit_reason") or "").strip()
    data["recommended_pitch"] = str(data.get("recommended_pitch") or "").strip()
    if data["buyer_type"] and data["buyer_type"] not in data["tags"]:
        data["tags"].append(data["buyer_type"])
    data["main_products"] = _join_if_list(data.get("main_products"))
    data["pain_points"] = _join_if_list(data.get("pain_points"))
    data["phone"] = _normalize_phone_like(data.get("phone"))
    data["whatsapp"] = _extract_whatsapp_from_text(data.get("whatsapp"))

    existing_name = getattr(company, "company_name", "") if company else ""
    about_summary = getattr(company, "about_summary", "") if company else ""
    domain = getattr(company, "domain", "") if company else ""
    existing_email = getattr(company, "contact_email", "") if company else ""

    data["company_name"] = _pick_better_company_name(
        data.get("company_name"),
        existing_name,
        about_summary,
        domain,
    )

    data["email"] = _pick_better_email(
        data.get("email", ""),
        existing_email,
        domain,
    )

    for key in [
        "country", "province", "city", "industry", "company_type",
        "contact_name", "contact_role", "company_address", "postal_code", "linkedin_url"
    ]:
        value = data.get(key)
        data[key] = str(value).strip() if value else ""

    data["country"] = _normalize_country(data.get("country", ""))
    data["province"] = _normalize_province(data.get("province", ""))
    data["city"] = _normalize_city(data.get("city", ""))

    if company:
        region_province, region_city = _infer_region_from_text(
            data.get("company_address", ""),
            data.get("company_summary", ""),
            data.get("ai_summary", ""),
            getattr(company, "about_summary", "") or "",
            getattr(company, "company_name", "") or "",
        )
        if not data["province"] and region_province:
            data["province"] = region_province
        if not data["city"] and region_city:
            data["city"] = region_city

    return data


def _priority_to_score(priority: str, score: int) -> int:
    if score and score > 0:
        return score
    mapping = {"high": 85, "medium": 60, "low": 30}
    return mapping.get(priority, 30)


def _apply_ai_data_to_company(company: CompanyProfile, data: dict[str, Any]) -> None:
    domain = getattr(company, "domain", None)
    official_site_url = getattr(company, "official_site_url", None)

    if not official_site_url and domain:
        official_site_url = f"https://{domain}"

    company.company_name = data.get("company_name") or getattr(company, "company_name", None)
    company.official_site_url = official_site_url or getattr(company, "official_site_url", None)
    company.source_page_url = getattr(company, "source_page_url", None) or official_site_url

    company.country = data.get("country") or getattr(company, "country", None)
    company.province = data.get("province") or getattr(company, "province", None)
    company.city = data.get("city") or getattr(company, "city", None)
    company.address_line = data.get("company_address") or getattr(company, "address_line", None)
    company.postal_code = data.get("postal_code") or getattr(company, "postal_code", None)

    company.industry = data.get("industry") or getattr(company, "industry", None)
    company.company_type = (data.get("company_type") or getattr(company, "company_type", None) or "").lower() or None

    company.contact_name = data.get("contact_name") or getattr(company, "contact_name", None)
    company.contact_role = data.get("contact_role") or getattr(company, "contact_role", None)

    if data.get("email"):
        company.contact_email = data.get("email")
    company.contact_phone = data.get("phone") or getattr(company, "contact_phone", None)
    company.whatsapp = data.get("whatsapp") or getattr(company, "whatsapp", None)
    company.linkedin_url = data.get("linkedin_url") or getattr(company, "linkedin_url", None)

    summary_parts = [
        str(data.get("company_summary") or data.get("ai_summary") or "").strip(),
        str(data.get("purchase_fit_reason") or "").strip(),
    ]
    combined_summary = " | ".join([part for part in summary_parts if part])
    company.ai_summary = combined_summary or getattr(company, "ai_summary", None)

    if hasattr(company, "main_products"):
        company.main_products = data.get("main_products") or getattr(company, "main_products", None)

    if hasattr(company, "pain_points"):
        company.pain_points = data.get("pain_points") or getattr(company, "pain_points", None)

    if hasattr(company, "product_keywords"):
        company.product_keywords = data.get("tags", [])

    if hasattr(company, "priority_score"):
        company.priority_score = _priority_to_score(
            data.get("priority", "low"),
            data.get("score", 0)
        )


def ai_enrich_company_profile(
    db: Session,
    company_profile_id: int,
    keyword: str | None = None,
    model: str | None = None,
    save: bool = True,
) -> dict[str, Any]:
    company = (
        db.query(CompanyProfile)
        .filter(CompanyProfile.id == company_profile_id)
        .first()
    )
    if not company:
        raise ValueError(f"company_profile not found: {company_profile_id}")

    user_prompt = _build_user_prompt(company=company, keyword=keyword)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    content = ""
    try:
        from app.services.erp_llm import resolve_llm_endpoint, chat_completions as erp_chat

        erp = resolve_llm_endpoint()
    except Exception:
        erp = None

    if erp:
        raw = erp_chat(messages=messages, temperature=0.2)
        choices = raw.get("choices") or []
        if not choices:
            raise ValueError("ERP LLM 返回 choices 为空")
        content = (choices[0].get("message") or {}).get("content") or ""
    else:
        if OpenAI is None:
            raise RuntimeError("openai package is not installed")
        api_key = settings.DEEPSEEK_API_KEY
        if not api_key:
            raise RuntimeError("DEEPSEEK_API_KEY is not set（或从 ERP 客户增长菜单进入）")
        model = model or settings.DEEPSEEK_MODEL
        client = OpenAI(
            api_key=api_key,
            base_url=settings.DEEPSEEK_BASE_URL,
        )
        resp = client.chat.completions.create(
            model=model,
            temperature=0.2,
            messages=messages,
            response_format={"type": "json_object"},
        )
        content = resp.choices[0].message.content or ""

    data = _safe_json_loads(content)

    if not isinstance(data, dict):
        raise ValueError("AI response is not a JSON object")

    data = _normalize_ai_data(data, company=company)

    if save:
        _apply_ai_data_to_company(company, data)
        db.add(company)
        db.commit()
        db.refresh(company)

    return {
        "success": True,
        "company_profile_id": company_profile_id,
        "model": model,
        "saved": save,
        "data": data,
        "raw_content": content,
    }