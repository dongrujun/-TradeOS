from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.models.company_profile import CompanyProfile
from app.models.customer import Customer
from app.services.trade_rules import should_build_company


FREE_EMAIL_DOMAINS = {
    "qq.com",
    "163.com",
    "126.com",
    "vip.163.com",
    "gmail.com",
    "hotmail.com",
    "outlook.com",
    "yahoo.com",
    "foxmail.com",
    "yeah.net",
    "live.com",
    "msn.com",
    "sina.com",
}


def _normalize_space(value: str | None) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def _normalize_domain(value: str | None) -> str | None:
    value = _normalize_space(value)
    if not value:
        return None

    if value.startswith("http://") or value.startswith("https://"):
        host = urlparse(value).netloc.lower()
    else:
        host = value.lower()

    host = host.replace("www.", "").strip().strip("/")
    return host or None


def _normalize_url(value: str | None) -> str | None:
    value = _normalize_space(value)
    if not value:
        return None

    if value.startswith("http://") or value.startswith("https://"):
        return value.rstrip("/")

    if "." in value:
        return f"https://{value.rstrip('/')}"

    return None


def _normalize_email(value: str | None) -> str | None:
    value = _normalize_space(value)
    if not value:
        return None
    value = value.lower()
    if "@" not in value:
        return None
    return value


def _normalize_phone(value: str | None) -> str | None:
    value = _normalize_space(value)
    if not value:
        return None

    cleaned = re.sub(r"[^0-9+\-\s()]", "", value)
    cleaned = _normalize_space(cleaned)
    if not cleaned:
        return None

    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 16:
        return None

    return cleaned


def _normalize_linkedin(value: str | None, domain: str | None) -> str | None:
    value = _normalize_space(value)
    if not value:
        return None

    if "linkedin.com/company/" not in value.lower():
        return None

    if not domain:
        return value

    slug = value.rstrip("/").split("/")[-1].lower()
    domain_core = _normalize_domain(domain)
    if not domain_core:
        return value

    domain_core = domain_core.split(".")[0]
    slug_simple = re.sub(r"[^a-z0-9]", "", slug)
    domain_simple = re.sub(r"[^a-z0-9]", "", domain_core)

    if not slug_simple or not domain_simple:
        return None

    if domain_simple in slug_simple or slug_simple in domain_simple:
        return value

    return None


def _score_to_priority(score: int | None) -> str:
    if score is None:
        return "normal"
    if score >= 80:
        return "high"
    if score >= 50:
        return "medium"
    return "low"


def _normalize_tags(value):
    if value is None:
        return []

    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]

    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            return [raw]

    return []


def _pick_company_name(company: CompanyProfile) -> str | None:
    return _normalize_space(getattr(company, "company_name", None))


def _pick_website(company: CompanyProfile) -> str | None:
    official_site_url = _normalize_url(getattr(company, "official_site_url", None))
    if official_site_url:
        return official_site_url

    domain = _normalize_domain(getattr(company, "domain", None))
    if domain:
        return f"https://{domain}"

    return None


def _pick_domain(company: CompanyProfile) -> str | None:
    domain = _normalize_domain(getattr(company, "domain", None))
    if domain:
        return domain

    website = _pick_website(company)
    return _normalize_domain(website)


def _pick_email(company: CompanyProfile) -> str | None:
    return _normalize_email(getattr(company, "contact_email", None))


def _pick_phone(company: CompanyProfile) -> str | None:
    return _normalize_phone(getattr(company, "contact_phone", None))


def _pick_whatsapp(company: CompanyProfile) -> str | None:
    return _normalize_phone(getattr(company, "whatsapp", None))


def _pick_tags(company: CompanyProfile):
    tags = _normalize_tags(getattr(company, "product_keywords", None))

    company_type = (getattr(company, "company_type", None) or "").strip().lower()
    if company_type and company_type not in tags:
        tags.append(company_type)

    oem_odm = (getattr(company, "oem_odm_supported", None) or "").strip()
    if oem_odm and oem_odm not in tags:
        tags.append(oem_odm)

    deduped = []
    seen = set()
    for tag in tags:
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(tag)

    return deduped


def _score_email_record(email: str, domain: str | None) -> int:
    email = (email or "").strip().lower()
    if not email or "@" not in email:
        return -999

    local, email_domain = email.split("@", 1)
    site_core = ""
    normalized_domain = _normalize_domain(domain)
    if normalized_domain:
        site_core = normalized_domain.split(".")[0]

    score = 0

    if site_core and site_core in email_domain:
        score += 100

    if email_domain not in FREE_EMAIL_DOMAINS:
        score += 40
    else:
        score -= 10

    if local in {"info", "sales", "contact", "service", "office"}:
        score += 10
    else:
        score += 20

    return score


def _build_email_array(company: CompanyProfile, domain: str | None) -> list[dict]:
    existing = getattr(company, "emails", None)

    results = []
    seen = set()

    if isinstance(existing, list):
        for item in existing:
            if not isinstance(item, dict):
                continue
            email = _normalize_email(item.get("email"))
            if not email or email in seen:
                continue
            seen.add(email)
            results.append({
                "email": email,
                "type": item.get("type") or ("corporate" if _score_email_record(email, domain) >= 100 else "public"),
                "score": int(item.get("score") or _score_email_record(email, domain)),
                "is_primary": False,
            })

    fallback_email = _pick_email(company)
    if fallback_email and fallback_email not in seen:
        seen.add(fallback_email)
        results.append({
            "email": fallback_email,
            "type": "corporate" if _score_email_record(fallback_email, domain) >= 100 else "public",
            "score": _score_email_record(fallback_email, domain),
            "is_primary": False,
        })

    results.sort(key=lambda x: x.get("score", 0), reverse=True)
    for i, item in enumerate(results):
        item["is_primary"] = (i == 0)

    return results


def _build_phone_array(company: CompanyProfile) -> list[dict]:
    existing = getattr(company, "phones", None)
    results = []
    seen = set()

    if isinstance(existing, list):
        for item in existing:
            if not isinstance(item, dict):
                continue
            number = _normalize_phone(item.get("number"))
            if not number or number in seen:
                continue
            seen.add(number)
            results.append({
                "number": number,
                "label": item.get("label") or "Office",
                "priority": int(item.get("priority", 2)),
                "is_cellphone": bool(item.get("is_cellphone", False)),
                "has_whatsapp": bool(item.get("has_whatsapp", False)),
                "contact_name": item.get("contact_name"),
                "is_personal": bool(item.get("is_personal", False)),
            })

    fallback_phone = _pick_phone(company)
    if fallback_phone and fallback_phone not in seen:
        seen.add(fallback_phone)
        results.append({
            "number": fallback_phone,
            "label": "Office",
            "priority": 2,
            "is_cellphone": False,
            "has_whatsapp": False,
            "contact_name": None,
            "is_personal": False,
        })

    results.sort(key=lambda x: (x.get("priority", 99), x.get("number", "")))
    return results


def _build_contact_array(company: CompanyProfile) -> list[dict]:
    existing = getattr(company, "contacts", None)

    if isinstance(existing, list) and existing:
        normalized = []
        for item in existing:
            if not isinstance(item, dict):
                continue
            normalized.append({
                "name_cn": _normalize_space(item.get("name_cn")),
                "name_en": _normalize_space(item.get("name_en")),
                "role": _normalize_space(item.get("role")),
            })
        normalized = [x for x in normalized if x.get("name_cn") or x.get("name_en") or x.get("role")]
        if normalized:
            return normalized

    fallback_name = _normalize_space(getattr(company, "contact_name", None))
    fallback_role = _normalize_space(getattr(company, "contact_role", None))
    if fallback_name or fallback_role:
        return [{
            "name_cn": fallback_name if fallback_name and re.search(r"[\u4e00-\u9fff]", fallback_name) else None,
            "name_en": fallback_name if fallback_name and not re.search(r"[\u4e00-\u9fff]", fallback_name) else None,
            "role": fallback_role,
        }]

    return []


def _find_existing_customer(db: Session, company: CompanyProfile) -> Customer | None:
    company_profile_id = getattr(company, "id", None)
    email = _pick_email(company)
    website = _pick_website(company)
    domain = _pick_domain(company)
    company_name = _pick_company_name(company)

    if company_profile_id:
        customer = (
            db.query(Customer)
            .filter(Customer.company_profile_id == company_profile_id)
            .first()
        )
        if customer:
            return customer

    if email:
        customer = (
            db.query(Customer)
            .filter(Customer.email == email)
            .first()
        )
        if customer:
            return customer

    if website:
        customer = (
            db.query(Customer)
            .filter(Customer.website == website)
            .first()
        )
        if customer:
            return customer

    if domain:
        customer = (
            db.query(Customer)
            .filter(Customer.domain == domain)
            .first()
        )
        if customer:
            return customer

    if company_name:
        customer = (
            db.query(Customer)
            .filter(Customer.company_name == company_name)
            .first()
        )
        if customer:
            return customer

    return None


def build_customer_payload_from_company(company: CompanyProfile) -> dict:
    website = _pick_website(company)
    domain = _pick_domain(company)
    email = _pick_email(company)
    phone = _pick_phone(company)
    whatsapp = _pick_whatsapp(company)
    linkedin_url = _normalize_linkedin(getattr(company, "linkedin_url", None), domain)

    score = getattr(company, "priority_score", 0) or 0
    priority = _score_to_priority(score)
    tags = _pick_tags(company)

    contacts = _build_contact_array(company)
    phones = _build_phone_array(company)
    emails = _build_email_array(company, domain)

    primary_email = emails[0]["email"] if emails else email
    primary_phone = phones[0]["number"] if phones else phone

    return {
        "company_profile_id": getattr(company, "id", None),
        "company_name": _pick_company_name(company),
        "company_name_source": _normalize_space(getattr(company, "company_name_source", None)),
        "company_name_needs_cleanup": int(getattr(company, "company_name_needs_cleanup", 0) or 0),

        "website": website,
        "domain": domain,

        "country": _normalize_space(getattr(company, "country", None)),
        "province": _normalize_space(getattr(company, "province", None)),
        "city_name": _normalize_space(getattr(company, "city", None)),
        "address_line": _normalize_space(getattr(company, "address_line", None)),
        "postal_code": _normalize_space(getattr(company, "postal_code", None)),

        "industry": _normalize_space(getattr(company, "industry", None)),
        "company_type": _normalize_space(getattr(company, "company_type", None)),

        "contacts": contacts if contacts else None,
        "phones": phones if phones else None,
        "emails": emails if emails else None,

        "email": primary_email,
        "phone": primary_phone,

        "whatsapp": whatsapp,
        "linkedin_url": linkedin_url,

        "source": "website_crawl",
        "source_page_url": _normalize_url(getattr(company, "source_page_url", None)) or website,

        "priority": priority,
        "score": score,
        "tags": tags if tags else None,

        "pain_points": getattr(company, "pain_points", None),
        "main_products": getattr(company, "main_products", None),
        "ai_summary": getattr(company, "ai_summary", None),
        "trigger_deep_scrape": int(getattr(company, "trigger_deep_scrape", 0) or 0),

        "remark": getattr(company, "ai_summary", None) or getattr(company, "about_summary", None),
        "last_interaction_type": "customer_created",
    }


def create_or_update_customer(db: Session, customer: Customer | None, parsed: dict) -> Customer:
    if customer is None:
        customer = Customer()
        try:
            from app.core.tenant import current_tenant_company

            company = current_tenant_company()
            if company and not getattr(customer, "tenant_company_code", None):
                customer.tenant_company_code = company
        except Exception:
            pass

    for key, value in parsed.items():
        setattr(customer, key, value)

    if not getattr(customer, "status", None):
        customer.status = "new"
    if not getattr(customer, "stage", None):
        customer.stage = "discovered"

    db.add(customer)
    db.commit()
    db.refresh(customer)
    return customer


def build_customer_from_company(db: Session, company_profile_id: int) -> dict:
    company = (
        db.query(CompanyProfile)
        .filter(CompanyProfile.id == company_profile_id)
        .first()
    )
    if not company:
        raise ValueError(f"company_profile not found: {company_profile_id}")

    if not should_build_company(company):
        raise ValueError(f"company_profile not qualified for build: {company_profile_id}")

    existing_customer = _find_existing_customer(db, company)

    if existing_customer:
        customer = existing_customer
        print(f"[build_customer] 复用已有 customer: customer_id={customer.id}, company_profile_id={company_profile_id}")
    else:
        customer = None
        print(f"[build_customer] 正在创建新 customer: company_profile_id={company_profile_id}")

    payload = build_customer_payload_from_company(company)
    customer = create_or_update_customer(db=db, customer=customer, parsed=payload)

    return {
        "id": customer.id,
        "company_profile_id": customer.company_profile_id,
        "company_name": customer.company_name,
        "company_name_source": getattr(customer, "company_name_source", None),
        "company_name_needs_cleanup": getattr(customer, "company_name_needs_cleanup", 0),
        "website": customer.website,
        "domain": customer.domain,
        "country": customer.country,
        "province": customer.province,
        "city_name": customer.city_name,
        "address_line": customer.address_line,
        "postal_code": customer.postal_code,
        "industry": getattr(customer, "industry", None),
        "company_type": getattr(customer, "company_type", None),
        "contacts": getattr(customer, "contacts", None),
        "phones": getattr(customer, "phones", None),
        "emails": getattr(customer, "emails", None),
        "email": customer.email,
        "phone": customer.phone,
        "whatsapp": customer.whatsapp,
        "linkedin_url": customer.linkedin_url,
        "source": customer.source,
        "source_page_url": customer.source_page_url,
        "status": customer.status,
        "priority": customer.priority,
        "tags": customer.tags,
        "pain_points": customer.pain_points,
        "remark": customer.remark,
        "stage": customer.stage,
        "score": customer.score,
        "main_products": customer.main_products,
        "ai_summary": customer.ai_summary,
        "trigger_deep_scrape": getattr(customer, "trigger_deep_scrape", 0),
        "last_interaction_type": customer.last_interaction_type,
    }