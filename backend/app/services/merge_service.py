from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.models.raw_page import RawPage
from app.models.parsed_page import ParsedPage
from app.models.company_profile import CompanyProfile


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

BAD_EMAIL_DOMAINS = {
    "example.com",
    "test.com",
    "demo.com",
    "sample.com",
}

CITY_TO_PROVINCE = {
    "hangzhou": "Zhejiang",
    "ningbo": "Zhejiang",
    "wenzhou": "Zhejiang",
    "wenling": "Zhejiang",
    "taizhou": "Zhejiang",
    "shaoxing": "Zhejiang",
    "jiaxing": "Zhejiang",
    "jinhua": "Zhejiang",
    "yiwu": "Zhejiang",
    "huzhou": "Zhejiang",
    "quzhou": "Zhejiang",
    "lishui": "Zhejiang",
    "zhoushan": "Zhejiang",

    "shijiazhuang": "Hebei",
    "tangshan": "Hebei",
    "baoding": "Hebei",
    "langfang": "Hebei",
    "cangzhou": "Hebei",
    "handan": "Hebei",
    "xingtai": "Hebei",
    "hengshui": "Hebei",
    "qinhuangdao": "Hebei",

    "guangzhou": "Guangdong",
    "shenzhen": "Guangdong",
    "dongguan": "Guangdong",
    "foshan": "Guangdong",
    "zhongshan": "Guangdong",

    "suzhou": "Jiangsu",
    "wuxi": "Jiangsu",
    "nanjing": "Jiangsu",
    "changzhou": "Jiangsu",

    "farmington hills": "Michigan",
}


def _normalize_space(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _extract_host(value: str | None) -> str:
    value = (value or "").strip()
    if not value:
        return ""

    if value.startswith("http://") or value.startswith("https://"):
        host = urlparse(value).netloc.lower()
    else:
        host = value.lower()

    return host.replace("www.", "").strip()


def _domain_core(domain: str | None) -> str:
    host = _extract_host(domain)
    return host.split(".")[0] if host else ""


def _domain_fallback_name(domain: str | None) -> str:
    core = _domain_core(domain)
    if not core:
        return ""
    core = core.replace("-", " ").replace("_", " ").strip()
    return " ".join(x.capitalize() for x in core.split())[:255]


def _is_invalid_company_name(name: str | None) -> bool:
    name = _normalize_space(name)
    if not name:
        return True

    low = name.lower()
    bad_terms = [
        "wholesale",
        "manufacturer",
        "manufacturers",
        "supplier",
        "suppliers",
        "factory",
        "for sale",
        "top precision",
        "beauty accessories",
        "machine shop since",
        "cnc machining parts",
        "metal stamping",
    ]

    hit_count = sum(1 for x in bad_terms if x in low)
    has_legal_suffix = any(x in low for x in [
        "co., ltd", "co ltd", "limited", "inc", "corp", "llc", "group", "company"
    ])

    if hit_count >= 2 and not has_legal_suffix:
        return True

    if len(low.split()) > 12 and not has_legal_suffix:
        return True

    return False


def _extract_company_name_from_summary(summary: str | None) -> str:
    text = _normalize_space(summary)
    if not text:
        return ""

    patterns = [
        r"([A-Z][A-Za-z0-9&.,\-\s]{2,90}?(?:Co\.,?\s*Ltd\.?|Company Limited|Limited|Inc\.?|Corp\.?|LLC|Group))",
        r"(Shenchi Technology)",
        r"(Sino Industries)",
        r"(Neapco)",
        r"(Shangshi)",
        r"(Turntech)",
        r"(Hexin Toys)",
        r"(Yookingkids)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            candidate = _normalize_space(match.group(1))
            if candidate and not _is_invalid_company_name(candidate):
                return candidate

    return ""


def _pick_best_company_name(trade_parsed_pages: list[ParsedPage], domain: str = "") -> tuple[str, str, int]:
    candidates: list[tuple[int, str, str, int]] = []

    for page in trade_parsed_pages:
        title = _normalize_space(getattr(page, "title", ""))
        clean_text = _normalize_space(getattr(page, "clean_text", ""))

        if title and not _is_invalid_company_name(title):
            score = 10
            if page.page_type == "about":
                score += 30
            elif page.page_type == "home":
                score += 20
            elif page.page_type == "contact":
                score += 15
            elif page.page_type == "product":
                score -= 20
            candidates.append((score, title, "Title", 0))

        about_name = _extract_company_name_from_summary(clean_text[:3000])
        if about_name:
            score = 20
            if page.page_type == "about":
                score += 40
            elif page.page_type == "home":
                score += 20
            candidates.append((score, about_name, "AI", 0))

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        best_name = _normalize_space(candidates[0][1])
        best_source = candidates[0][2]
        needs_cleanup = 1 if _is_invalid_company_name(best_name) else 0
        if best_name:
            return best_name, best_source, needs_cleanup

    fallback = _domain_fallback_name(domain)
    return fallback, "Domain", (1 if _is_invalid_company_name(fallback) else 0)


def _pick_about_summary(trade_parsed_pages: list[ParsedPage]) -> str:
    for page in trade_parsed_pages:
        if page.page_type == "about" and page.clean_text:
            return page.clean_text[:2500]
    for page in trade_parsed_pages:
        if page.page_type == "home" and page.clean_text:
            return page.clean_text[:2500]
    for page in trade_parsed_pages:
        if page.clean_text:
            return page.clean_text[:2500]
    return ""


def _is_good_email(email: str, domain: str = "") -> bool:
    email = (email or "").strip().lower()
    if not email or "@" not in email:
        return False

    local, email_domain = email.split("@", 1)
    if not local or not email_domain:
        return False

    if email_domain in BAD_EMAIL_DOMAINS:
        return False

    if local in {"example", "test", "demo", "sample"}:
        return False

    return True


def _score_email(email: str, site_domain: str = "", page_type: str = "") -> int:
    email = (email or "").strip().lower()
    if not _is_good_email(email, site_domain):
        return -999

    local, email_domain = email.split("@", 1)
    site_core = _domain_core(site_domain)

    score = 0

    if page_type == "contact":
        score += 30
    elif page_type == "about":
        score += 20
    elif page_type == "home":
        score += 15
    else:
        score += 5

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


def _pick_emails(trade_parsed_pages: list[ParsedPage], domain: str = "") -> list[dict]:
    candidates: list[dict] = []
    seen = set()

    for page in trade_parsed_pages:
        emails = getattr(page, "emails_json", None) or []
        for email in emails:
            email = email.strip().lower()
            if email in seen:
                continue

            score = _score_email(email, site_domain=domain, page_type=page.page_type or "")
            if score <= -999:
                continue

            seen.add(email)
            email_domain = email.split("@", 1)[1]
            candidates.append({
                "email": email,
                "type": "corporate" if email_domain not in FREE_EMAIL_DOMAINS or _domain_core(domain) in email_domain else "public",
                "score": score,
                "is_primary": False,
            })

    candidates.sort(key=lambda x: x["score"], reverse=True)
    if candidates:
        candidates[0]["is_primary"] = True
    return candidates


def _normalize_phone(phone: str | None) -> str:
    phone = _normalize_space(phone)
    if not phone:
        return ""

    cleaned = re.sub(r"[^0-9+\-\s()]", "", phone)
    cleaned = _normalize_space(cleaned)

    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 16:
        return ""

    if re.fullmatch(r"\d{4}-\d{1,3}", cleaned):
        return ""

    return cleaned[:100]


def _build_phone_array(trade_parsed_pages: list[ParsedPage]) -> list[dict]:
    candidates: list[dict] = []
    seen = set()

    for page in trade_parsed_pages:
        phones = getattr(page, "phones_json", None) or []
        for phone in phones:
            normalized = _normalize_phone(phone)
            if not normalized:
                continue

            key = re.sub(r"\D", "", normalized)
            if key in seen:
                continue
            seen.add(key)

            is_cellphone = False
            priority = 2
            label = "Office"
            has_whatsapp = False

            digits = re.sub(r"\D", "", normalized)
            mobile_digits = digits
            if mobile_digits.startswith("086"):
                mobile_digits = mobile_digits[3:]
            elif mobile_digits.startswith("86") and len(mobile_digits) >= 13:
                mobile_digits = mobile_digits[2:]

            if len(mobile_digits) == 11 and mobile_digits.startswith("1"):
                normalized = f"+86 {mobile_digits}"
                is_cellphone = True
                priority = 1
                label = "Mobile"
                has_whatsapp = True

            candidates.append({
                "number": normalized,
                "label": label,
                "priority": priority,
                "is_cellphone": is_cellphone,
                "has_whatsapp": has_whatsapp,
                "contact_name": None,
                "is_personal": False,
            })

    candidates.sort(key=lambda x: (x["priority"], x["number"]))
    return candidates


def _infer_region_from_text(*texts: str) -> tuple[str, str]:
    joined = " ".join([_normalize_space(t) for t in texts if _normalize_space(t)]).strip()
    if not joined:
        return "", ""

    low = joined.lower()
    province = ""
    city = ""

    for city_name, mapped_province in CITY_TO_PROVINCE.items():
        if city_name in low:
            city = city_name.title()
            province = mapped_province
            break

    if not province:
        if "zhejiang" in low:
            province = "Zhejiang"
        elif "hebei" in low:
            province = "Hebei"
        elif "guangdong" in low:
            province = "Guangdong"
        elif "jiangsu" in low:
            province = "Jiangsu"
        elif "shandong" in low:
            province = "Shandong"

    return province, city


def _extract_address_and_postal(*texts: str) -> tuple[str, str]:
    for text in texts:
        lines = [x.strip() for x in (text or "").split("\n") if x.strip()]
        for line in lines:
            low = line.lower()
            if any(token in low for token in ["road", "district", "city", "province", "china", "united states", "drive"]):
                match = re.search(r"\b\d{5,6}\b", line)
                postal = match.group(0) if match else ""
                return line[:255], postal
    return "", ""


def _calc_export_signal_score(trade_parsed_pages: list[ParsedPage]) -> int:
    score = 0
    all_hits = set()

    for page in trade_parsed_pages:
        hits = getattr(page, "keyword_hits_json", None) or []
        for item in hits:
            if item:
                all_hits.add(str(item).lower())

    score += min(len(all_hits) * 10, 100)

    if "manufacturer" in all_hits or "factory" in all_hits:
        score += 20
    if "export" in all_hits or "exporter" in all_hits or "global" in all_hits or "worldwide" in all_hits:
        score += 20
    if "oem" in all_hits or "odm" in all_hits:
        score += 10
    if "supplier" in all_hits:
        score += 10

    return min(score, 100)


def _merge_contacts(company, trade_parsed_pages: list[ParsedPage]) -> list[dict]:
    existing = getattr(company, "contacts", None)
    if isinstance(existing, list) and existing:
        return existing
    return []


def merge_company_by_domain(db: Session, domain: str) -> dict:
    trade_raw_pages = db.query(RawPage).filter(RawPage.domain == domain).all()
    if not trade_raw_pages:
        raise ValueError("No raw pages found for this domain")

    raw_page_ids = [page.id for page in trade_raw_pages]

    trade_parsed_pages = (
        db.query(ParsedPage)
        .filter(ParsedPage.raw_page_id.in_(raw_page_ids))
        .all()
    )
    if not trade_parsed_pages:
        raise ValueError("No parsed pages found for this domain")

    page_priority = {"about": 1, "home": 2, "contact": 3, "product": 4, "other": 5, "blog": 6}
    trade_parsed_pages = sorted(trade_parsed_pages, key=lambda x: page_priority.get(x.page_type or "other", 99))

    company_name, company_name_source, company_name_needs_cleanup = _pick_best_company_name(trade_parsed_pages, domain=domain)
    about_summary = _pick_about_summary(trade_parsed_pages)
    emails = _pick_emails(trade_parsed_pages, domain=domain)
    phones = _build_phone_array(trade_parsed_pages)
    export_signal_score = _calc_export_signal_score(trade_parsed_pages)

    primary_email = emails[0]["email"] if emails else None
    primary_phone = phones[0]["number"] if phones else None

    official_site_url = ""
    for page in trade_raw_pages:
        if page.url:
            official_site_url = page.url
            break

    province, city = _infer_region_from_text(
        about_summary,
        company_name,
        official_site_url,
    )
    address_line, postal_code = _extract_address_and_postal(about_summary)

    company = db.query(CompanyProfile).filter(CompanyProfile.domain == domain).first()

    if not company:
        company = CompanyProfile(domain=domain)
        db.add(company)

    company.company_name = company_name or company.company_name or _domain_fallback_name(domain)
    company.company_name_source = company_name_source
    company.company_name_needs_cleanup = company_name_needs_cleanup

    company.official_site_url = official_site_url or company.official_site_url
    company.source_page_url = official_site_url or getattr(company, "source_page_url", None)

    company.contact_email = primary_email or None
    company.contact_phone = primary_phone or company.contact_phone

    # 新结构
    company.emails = emails if emails else None
    company.phones = phones if phones else None
    company.contacts = _merge_contacts(company, trade_parsed_pages)

    if province:
        company.province = province
    if city:
        company.city = city
    if address_line:
        company.address_line = address_line
    if postal_code:
        company.postal_code = postal_code

    company.about_summary = about_summary or company.about_summary
    company.export_signal_score = export_signal_score
    company.priority_score = export_signal_score
    company.trigger_deep_scrape = 1 if export_signal_score > 80 and not primary_email else 0

    db.commit()
    db.refresh(company)

    return {
        "id": company.id,
        "domain": company.domain,
        "company_name": company.company_name,
        "company_name_source": getattr(company, "company_name_source", None),
        "company_name_needs_cleanup": getattr(company, "company_name_needs_cleanup", 0),
        "contact_email": company.contact_email,
        "contact_phone": company.contact_phone,
        "emails": getattr(company, "emails", None),
        "phones": getattr(company, "phones", None),
        "contacts": getattr(company, "contacts", None),
        "province": getattr(company, "province", None),
        "city": getattr(company, "city", None),
        "address_line": getattr(company, "address_line", None),
        "postal_code": getattr(company, "postal_code", None),
        "export_signal_score": company.export_signal_score,
        "priority_score": company.priority_score,
        "trigger_deep_scrape": getattr(company, "trigger_deep_scrape", 0),
    }