from __future__ import annotations
import os

import asyncio
import json
import re
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models.raw_page import RawPage
from app.models.parsed_page import ParsedPage

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


FREE_EMAIL_DOMAINS = {
    "qq.com", "163.com", "126.com", "vip.163.com", "gmail.com",
    "hotmail.com", "outlook.com", "yahoo.com", "foxmail.com",
    "yeah.net", "live.com", "msn.com", "sina.com"
}

BAD_EMAIL_DOMAINS = {
    "example.com", "test.com", "demo.com", "sample.com"
}

GENERIC_COMPANY_WORDS = {
    "manufacturer", "manufacturers", "supplier", "suppliers",
    "factory", "wholesale", "buy", "custom", "parts", "machining",
    "machined", "stamping", "metal", "cnc", "precision", "industrial",
    "products", "product", "service", "services"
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

PHONE_CANDIDATE_REGEX = re.compile(r"(\+?\d[\d\-\s()]{6,}\d)")
MOBILE_REGEX = re.compile(r"^(?:\+?86|086|86)?1[3-9]\d{9}$")


def _normalize_space(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _extract_domain(url: str) -> str:
    return urlparse(url).netloc.lower().replace("www.", "").strip()


def _domain_core(url_or_domain: str) -> str:
    host = _extract_domain(url_or_domain) if "://" in (url_or_domain or "") else (url_or_domain or "").lower().replace("www.", "")
    return host.split(".")[0] if host else ""


def _clean_company_candidate(text: str | None) -> str:
    text = _normalize_space(text)
    if not text:
        return ""

    for prefix in ["About - ", "About Us - ", "Contact - ", "Home - ", "Welcome to "]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()

    text = re.sub(r"\s+\|\s+.*$", "", text).strip()
    text = re.sub(r"^[>\-|:•\s]+", "", text)
    text = re.sub(r"[>\-|:•\s]+$", "", text)
    return text[:255]


def _generic_word_count(name: str) -> int:
    words = re.findall(r"[A-Za-z0-9&.\-]+", name.lower())
    return sum(1 for w in words if w in GENERIC_COMPANY_WORDS)


def _looks_like_legal_name(name: str) -> bool:
    low = name.lower()
    return any(x in low for x in [
        "co., ltd", "co ltd", "limited", "inc", "corp", "llc", "group", "company"
    ])


def _company_name_needs_cleanup(name: str | None) -> bool:
    name = _clean_company_candidate(name)
    if not name:
        return True
    if _generic_word_count(name) > 2 and not _looks_like_legal_name(name):
        return True
    if len(name.split()) > 10 and not _looks_like_legal_name(name):
        return True
    return False


def _extract_title_and_meta(html: str) -> tuple[str | None, str | None]:
    soup = BeautifulSoup(html or "", "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else None

    meta_description = None
    node = soup.find("meta", attrs={"name": "description"})
    if node and node.get("content"):
        meta_description = _normalize_space(node.get("content"))

    return title, meta_description


def _extract_from_og_site_name(soup: BeautifulSoup) -> str | None:
    node = soup.find("meta", attrs={"property": "og:site_name"})
    if node and node.get("content"):
        value = _clean_company_candidate(node["content"])
        return value or None
    return None


def _extract_from_copyright(soup: BeautifulSoup) -> str | None:
    text = soup.get_text("\n", strip=True)
    patterns = [
        r"Copyright\s*(?:©)?\s*\d{0,4}\s*[-–]?\s*\d{0,4}\s*([A-Z][A-Za-z0-9&.,\-\s]{2,100}?(?:Co\.,?\s*Ltd\.?|Company Limited|Limited|Inc\.?|Corp\.?|LLC|Group))",
        r"©\s*([A-Z][A-Za-z0-9&.,\-\s]{2,100}?(?:Co\.,?\s*Ltd\.?|Company Limited|Limited|Inc\.?|Corp\.?|LLC|Group))",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            value = _clean_company_candidate(match.group(1))
            if value:
                return value
    return None


def _extract_company_name(soup: BeautifulSoup, title: str | None, url: str) -> tuple[str | None, str | None, bool]:
    og_name = _extract_from_og_site_name(soup)
    if og_name:
        return og_name, "Metadata", _company_name_needs_cleanup(og_name)

    copyright_name = _extract_from_copyright(soup)
    if copyright_name:
        return copyright_name, "Copyright", _company_name_needs_cleanup(copyright_name)

    title_candidate = _clean_company_candidate(title)
    if title_candidate:
        return title_candidate, "Title", _company_name_needs_cleanup(title_candidate)

    fallback = _domain_core(url).replace("-", " ").replace("_", " ").strip()
    fallback = " ".join(x.capitalize() for x in fallback.split()) if fallback else ""
    return fallback or None, "Domain", _company_name_needs_cleanup(fallback)


def _clean_html_to_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return _normalize_space(soup.get_text("\n", strip=True))


def _extract_all_emails(text: str, domain: str) -> list[dict[str, Any]]:
    matches = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text or "", re.I)
    seen = set()
    results = []
    site_core = domain.split(".")[0] if domain else ""

    for email in matches:
        email = email.strip().lower()
        if email in seen:
            continue
        seen.add(email)

        if "@" not in email:
            continue

        local, email_domain = email.split("@", 1)

        if email_domain in BAD_EMAIL_DOMAINS:
            continue
        if local in {"example", "test", "demo", "sample"}:
            continue

        score = 0
        email_type = "public"

        if site_core and site_core in email_domain:
            score += 100
            email_type = "corporate"

        if email_domain not in FREE_EMAIL_DOMAINS:
            score += 40
            email_type = "corporate"
        else:
            score -= 10

        if local in {"info", "sales", "contact", "service", "office"}:
            score += 10
        else:
            score += 20

        results.append({
            "email": email,
            "type": email_type,
            "score": score,
            "is_primary": False,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    if results:
        results[0]["is_primary"] = True
    return results


def _extract_emails_plain(email_records: list[dict[str, Any]]) -> list[str]:
    return [x["email"] for x in email_records if x.get("email")]


def _digits_only(text: str | None) -> str:
    return re.sub(r"\D", "", text or "")


def _normalize_mobile_number(raw: str) -> str | None:
    raw = _normalize_space(raw)
    ds = _digits_only(raw)

    if ds.startswith("086"):
        ds = ds[3:]
    elif ds.startswith("86") and len(ds) >= 13:
        ds = ds[2:]

    if len(ds) == 11 and ds.startswith("1") and MOBILE_REGEX.match(ds):
        return f"+86 {ds}"

    compact = raw.replace(" ", "")
    if MOBILE_REGEX.match(compact):
        ds2 = _digits_only(compact)
        if ds2.startswith("086"):
            ds2 = ds2[3:]
        elif ds2.startswith("86") and len(ds2) >= 13:
            ds2 = ds2[2:]
        if len(ds2) == 11 and ds2.startswith("1"):
            return f"+86 {ds2}"

    return None


def _normalize_office_number(raw: str) -> str | None:
    raw = _normalize_space(raw)
    ds = _digits_only(raw)

    if _normalize_mobile_number(raw):
        return None

    if len(ds) in {10, 11, 12}:
        if ds.startswith("0"):
            ds = ds[1:]
            return f"+86 {ds}"
        if ds.startswith("86"):
            ds = ds[2:]
            return f"+86 {ds}"
        return f"+86 {ds}"

    return None


def _extract_phone_candidates(text: str) -> list[str]:
    matches = PHONE_CANDIDATE_REGEX.findall(text or "")
    seen = set()
    results: list[str] = []

    for item in matches:
        item = _normalize_space(item)
        if not item:
            continue

        key = _digits_only(item)
        if len(key) < 7 or len(key) > 16:
            continue

        if key in seen:
            continue
        seen.add(key)
        results.append(item)

    return results


def _build_phone_objects(text: str) -> list[dict[str, Any]]:
    candidates = _extract_phone_candidates(text)
    results = []
    seen = set()

    for raw in candidates:
        mobile = _normalize_mobile_number(raw)
        if mobile:
            if mobile in seen:
                continue
            seen.add(mobile)
            results.append({
                "number": mobile,
                "label": "Mobile",
                "priority": 1,
                "is_cellphone": True,
                "has_whatsapp": True,
                "contact_name": None,
                "is_personal": False,
            })
            continue

        office = _normalize_office_number(raw)
        if office:
            if office in seen:
                continue
            seen.add(office)
            results.append({
                "number": office,
                "label": "Office",
                "priority": 2,
                "is_cellphone": False,
                "has_whatsapp": False,
                "contact_name": None,
                "is_personal": False,
            })

    results.sort(key=lambda x: (x["priority"], x["number"]))
    return results


def _extract_phones_plain(phone_records: list[dict[str, Any]]) -> list[str]:
    return [x["number"] for x in phone_records if x.get("number")]


def _extract_social_links(html: str) -> dict[str, list[str]]:
    soup = BeautifulSoup(html or "", "html.parser")
    socials = {"linkedin": [], "facebook": [], "instagram": []}

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        low = href.lower()
        if "linkedin.com" in low:
            socials["linkedin"].append(href)
        elif "facebook.com" in low:
            socials["facebook"].append(href)
        elif "instagram.com" in low:
            socials["instagram"].append(href)

    return {k: list(dict.fromkeys(v)) for k, v in socials.items() if v}


def _detect_keyword_hits(text: str) -> list[str]:
    low = (text or "").lower()
    keywords = [
        "manufacturer", "factory", "supplier", "oem", "odm", "export",
        "worldwide", "global", "machining", "stamping", "casting", "forging"
    ]
    return [kw for kw in keywords if kw in low]


def _detect_page_type(url: str, text: str) -> str:
    low_url = (url or "").lower()
    low_text = (text or "").lower()

    if "/contact" in low_url or "contact us" in low_text:
        return "contact"
    if "/about" in low_url or "about us" in low_text:
        return "about"
    if "/product" in low_url or "/products" in low_url:
        return "product"
    return "home"


def _infer_city_province(text: str) -> tuple[str | None, str | None]:
    low = (text or "").lower()
    city_name = None
    province = None

    for city, mapped_province in CITY_TO_PROVINCE.items():
        if city in low:
            city_name = city.title()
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

    return city_name, province


def _extract_address(text: str) -> tuple[str | None, str | None]:
    lines = [_normalize_space(x) for x in (text or "").split("\n") if _normalize_space(x)]
    for line in lines:
        low = line.lower()
        if any(token in low for token in ["road", "district", "city", "province", "china", "united states", "drive"]):
            postal = None
            m = re.search(r"\b\d{5,6}\b", line)
            if m:
                postal = m.group(0)
            return line[:255], postal
    return None, None


def _resolve_ai_model(ai_model: str | None = None) -> str:
    return (
        (ai_model or "").strip()
        or os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
        or "deepseek-v4-flash"
    )


async def _extract_contacts_with_ai(ai_client, clean_text: str, ai_model: str | None = None) -> list[dict[str, Any]]:
    if ai_client is None:
        return []

    prompt = f"""
从下面网页文本中提取所有联系人（中英文名+职位）。

网页文本：
{clean_text[:12000]}

只返回 JSON：
{{
  "contacts": [
    {{
      "name_cn": "",
      "name_en": "",
      "role": ""
    }}
  ]
}}
"""
    resp = await ai_client.chat.completions.create(
        model=_resolve_ai_model(ai_model),
        temperature=0.2,
        messages=[
            {"role": "system", "content": "You are a structured contact extraction engine."},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    content = resp.choices[0].message.content or "{}"
    data = json.loads(content)
    return data.get("contacts", []) or []


async def _bind_contacts_to_phones_with_ai(
    ai_client,
    clean_text: str,
    contacts: list[dict[str, Any]],
    phones: list[dict[str, Any]],
    ai_model: str | None = None,
) -> list[dict[str, Any]]:
    if ai_client is None or not phones:
        return phones

    prompt = f"""
你是一个企业联系人识别助手。

已知联系人候选：
{json.dumps(contacts, ensure_ascii=False, indent=2)}

已知号码候选：
{json.dumps(phones, ensure_ascii=False, indent=2)}

网页文本：
{clean_text[:12000]}

请根据文本上下文，将号码与联系人对应。

只返回 JSON 对象：
{{
  "items": [
    {{
      "number": "+86 13812345678",
      "contact_name": "Zhang",
      "is_personal": true
    }}
  ]
}}

规则：
1. 不能新增不存在的号码
2. 不能编造联系人
3. 找不到对应关系就保留 contact_name 为空，is_personal = false
"""
    resp = await ai_client.chat.completions.create(
        model=_resolve_ai_model(ai_model),
        temperature=0.1,
        messages=[
            {"role": "system", "content": "You are a structured contact-phone binding engine."},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )

    content = resp.choices[0].message.content or "{}"
    data = json.loads(content)
    bindings = data.get("items", []) if isinstance(data, dict) else []

    bind_map = {}
    for item in bindings:
        number = item.get("number")
        if not number:
            continue
        bind_map[number] = {
            "contact_name": item.get("contact_name"),
            "is_personal": bool(item.get("is_personal", False)),
        }

    enriched = []
    for phone in phones:
        copied = dict(phone)
        binding = bind_map.get(phone["number"], {})
        copied["contact_name"] = binding.get("contact_name")
        copied["is_personal"] = binding.get("is_personal", False)

        if copied["is_personal"] and copied["is_cellphone"]:
            copied["priority"] = 1
            copied["label"] = "Mobile"

        enriched.append(copied)

    enriched.sort(key=lambda x: (x["priority"], x["number"]))
    return enriched


async def _extract_business_with_ai(
    ai_client,
    clean_text: str,
    company_name: str | None,
    emails: list[dict[str, Any]],
    phones: list[dict[str, Any]],
    ai_model: str | None = None,
) -> dict[str, Any]:
    if ai_client is None:
        return {
            "industry": None,
            "main_products": [],
            "ai_summary": None,
            "score": 0,
            "priority": "low",
        }

    prompt = f"""
你是外贸客户业务建模助手。请基于网页文本理解企业业务。

已知：
- company_name: {company_name or ""}
- emails: {json.dumps(emails, ensure_ascii=False)}
- phones: {json.dumps(phones, ensure_ascii=False)}

网页文本：
{clean_text[:12000]}

只返回 JSON：
{{
  "industry": "",
  "main_products": [],
  "ai_summary": "",
  "score": 0,
  "priority": "low"
}}
"""
    resp = await ai_client.chat.completions.create(
        model=_resolve_ai_model(ai_model),
        temperature=0.2,
        messages=[
            {"role": "system", "content": "You are a structured B2B enrichment engine."},
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
    )
    content = resp.choices[0].message.content or "{}"
    return json.loads(content)


async def _parse_html_async(html: str, url: str, ai_client=None, ai_model: str | None = None) -> dict[str, Any]:
    soup = BeautifulSoup(html or "", "html.parser")
    title, meta_description = _extract_title_and_meta(html)

    clean_text = _clean_html_to_text(html)
    domain = _extract_domain(url)

    company_name, company_name_source, needs_cleanup = _extract_company_name(
        soup=soup,
        title=title,
        url=url,
    )

    city_name, province = _infer_city_province(clean_text)
    address_line, postal_code = _extract_address(clean_text)

    emails = _extract_all_emails(clean_text, domain)
    primary_email = next((x["email"] for x in emails if x["is_primary"]), None)

    phones = _build_phone_objects(clean_text)
    contacts = await _extract_contacts_with_ai(ai_client, clean_text, ai_model=ai_model)

    phones = await _bind_contacts_to_phones_with_ai(
        ai_client=ai_client,
        clean_text=clean_text,
        contacts=contacts,
        phones=phones,
        ai_model=ai_model,
    )
    phones.sort(key=lambda x: (x["priority"], x["number"]))
    primary_phone = phones[0]["number"] if phones else None

    ai_result = await _extract_business_with_ai(
        ai_client=ai_client,
        clean_text=clean_text,
        company_name=company_name,
        emails=emails,
        phones=phones,
        ai_model=ai_model,
    )

    industry = ai_result.get("industry")
    main_products = ai_result.get("main_products", []) or []
    ai_summary = ai_result.get("ai_summary")
    score = int(ai_result.get("score") or 0)
    priority = ai_result.get("priority") or "low"

    trigger_deep_scrape = 1 if score > 80 and len(emails) == 0 else 0

    return {
        "title": title,
        "meta_description": meta_description,
        "clean_text": clean_text,
        "page_type": _detect_page_type(url, clean_text),
        "emails_json": _extract_emails_plain(emails),
        "phones_json": _extract_phones_plain(phones),
        "socials_json": _extract_social_links(html),
        "keyword_hits_json": _detect_keyword_hits(clean_text),

        "company_name": company_name,
        "company_name_source": company_name_source,
        "company_name_needs_cleanup": 1 if needs_cleanup else 0,
        "contacts": contacts,
        "phones": phones,
        "emails": emails,
        "primary_email": primary_email,
        "primary_phone": primary_phone,
        "country": "China" if "china" in clean_text.lower() else None,
        "province": province,
        "city_name": city_name,
        "address_line": address_line,
        "postal_code": postal_code,
        "industry": industry,
        "main_products": main_products,
        "ai_summary": ai_summary,
        "score": score,
        "priority": priority,
        "trigger_deep_scrape": trigger_deep_scrape,
    }


def parse_raw_page_and_save(db: Session, raw_page_id: int, ai_client=None, ai_model: str | None = None) -> dict:
    raw_page = db.query(RawPage).filter(RawPage.id == raw_page_id).first()
    if not raw_page:
        raise ValueError("Raw page not found")

    html = raw_page.raw_html or ""
    parsed = asyncio.run(
        _parse_html_async(html=html, url=raw_page.url, ai_client=ai_client, ai_model=ai_model)
    )

    parsed_page = ParsedPage(
        raw_page_id=raw_page.id,
        page_type=parsed["page_type"],
        title=parsed["title"],
        meta_description=parsed["meta_description"],
        clean_text=parsed["clean_text"][:50000],
        emails_json=parsed["emails_json"],
        phones_json=parsed["phones_json"],
        socials_json=parsed["socials_json"],
        keyword_hits_json=parsed["keyword_hits_json"],
    )

    db.add(parsed_page)
    db.commit()
    db.refresh(parsed_page)

    return {
        "id": parsed_page.id,
        "raw_page_id": parsed_page.raw_page_id,
        "page_type": parsed_page.page_type,
        "title": parsed_page.title,
        "emails": parsed_page.emails_json,
        "phones": parsed_page.phones_json,
        "keyword_hits": parsed_page.keyword_hits_json,

        "company_name": parsed["company_name"],
        "company_name_source": parsed["company_name_source"],
        "company_name_needs_cleanup": parsed["company_name_needs_cleanup"],
        "contacts": parsed["contacts"],
        "phones_full": parsed["phones"],
        "emails_full": parsed["emails"],
        "primary_email": parsed["primary_email"],
        "primary_phone": parsed["primary_phone"],
        "province": parsed["province"],
        "city_name": parsed["city_name"],
        "address_line": parsed["address_line"],
        "postal_code": parsed["postal_code"],
        "industry": parsed["industry"],
        "main_products": parsed["main_products"],
        "ai_summary": parsed["ai_summary"],
        "score": parsed["score"],
        "priority": parsed["priority"],
        "trigger_deep_scrape": parsed["trigger_deep_scrape"],
    }
