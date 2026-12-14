from __future__ import annotations

from typing import Any
from urllib.parse import urlparse
from sqlalchemy import text
from sqlalchemy.orm import Session


PLATFORM_DOMAINS = [
    "alibaba.com",
    "made-in-china.com",
    "globalsources.com",
    "tradekey.com",
    "tradebig.com",
    "tradekorea.com",
    "imexbb.com",
    "chinagoods.com",
    "fobshanghai.com",
    "patsnap.com",
    "linked-reality.com",
    "exportgenius.in",
    "86exporter.com",
]


CONTACT_MARKERS = [
    "contact", "contact-us", "contactus", "contacts", "inquiry", "enquiry",
    "about", "about-us", "aboutus", "company", "profile",
    "product", "products", "catalog", "category", "news", "blog"
]


def normalize_input_url(value: str | None) -> str:
    value = (value or "").strip()
    if not value:
        return ""

    if value.startswith("//"):
        value = "https:" + value

    if not value.startswith("http://") and not value.startswith("https://"):
        value = "https://" + value

    return value


def normalize_root_domain(value: str | None) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""

    if value.startswith("http://") or value.startswith("https://"):
        parsed = urlparse(value)
        value = parsed.netloc.lower()

    value = value.split("/")[0].split(":")[0].strip()

    if value.startswith("www."):
        value = value[4:]

    return value


def is_platform_domain(domain: str | None) -> bool:
    d = normalize_root_domain(domain)
    if not d:
        return False

    return any(d == bad or d.endswith("." + bad) for bad in PLATFORM_DOMAINS)


def classify_source_page_type(url: str | None, domain: str | None = None) -> str:
    url = normalize_input_url(url)
    parsed = urlparse(url)
    path = (parsed.path or "").strip("/").lower()

    d = normalize_root_domain(domain or parsed.netloc)

    if is_platform_domain(d):
        return "platform"

    if not path:
        return "homepage"

    if any(x in path for x in ["contact", "contact-us", "contactus", "contacts", "inquiry", "enquiry"]):
        return "contact"

    if any(x in path for x in ["about", "about-us", "aboutus", "company", "profile"]):
        return "about"

    if any(x in path for x in ["product", "products", "catalog", "category"]):
        return "product"

    if any(x in path for x in ["news", "blog", "article"]):
        return "content"

    return "other"


def canonicalize_official_site(source_url: str | None, fallback_domain: str | None = None) -> dict[str, Any]:
    """
    守卫2：
    - contact/about/product 页面回推官网首页
    - 平台页不回推到平台首页，避免把 tradekey.com 当成企业官网
    - source_page_url 保留原始页面
    """
    raw = (source_url or fallback_domain or "").strip()
    normalized_url = normalize_input_url(raw)

    parsed = urlparse(normalized_url)
    host = parsed.netloc.lower().split("@")[-1].split(":")[0]
    root_domain = normalize_root_domain(host or fallback_domain)

    if not host and root_domain:
        host = root_domain
        normalized_url = f"https://{host}"

    page_type = classify_source_page_type(normalized_url, root_domain)
    platform = is_platform_domain(root_domain)

    if platform:
        official_site_url = normalized_url
        is_official_site = 0
        guard_status = "platform_page_preserved"
    else:
        scheme = parsed.scheme or "https"
        netloc = parsed.netloc or host or root_domain
        official_site_url = f"{scheme}://{netloc}".rstrip("/")
        is_official_site = 1
        guard_status = "official_homepage_canonicalized"

    return {
        "source_page_url": normalized_url,
        "official_site_url": official_site_url,
        "root_domain": root_domain,
        "domain": root_domain,
        "source_page_type": page_type,
        "is_platform_domain": platform,
        "is_official_site": is_official_site,
        "website_guard_status": guard_status,
    }


def apply_official_site_guard_for_profile(db: Session, company_profile_id: int) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1 id, domain, root_domain, official_site_url, source_page_url
        FROM trade_company_profiles
        WHERE id=:id
        
    """), {"id": company_profile_id}).mappings().first()

    if not row:
        raise ValueError(f"company_profile not found: {company_profile_id}")

    row = dict(row)

    source = (
        row.get("source_page_url")
        or row.get("official_site_url")
        or row.get("domain")
        or row.get("root_domain")
    )

    guard = canonicalize_official_site(source, row.get("domain") or row.get("root_domain"))

    # 如果规范化后的 domain 已被其他 profile 占用，不强行覆盖 domain，避免 uniq_domain 冲突。
    conflict = db.execute(text("""
        SELECT TOP 1 id
        FROM trade_company_profiles
        WHERE domain=:domain
          AND id<>:id
        
    """), {
        "domain": guard["domain"],
        "id": company_profile_id,
    }).mappings().first()

    if conflict:
        db.execute(text("""
            UPDATE trade_company_profiles
            SET source_page_url = COALESCE(NULLIF(source_page_url, ''), :source_page_url),
                official_site_url = :official_site_url,
                root_domain = :root_domain,
                source_page_type = :source_page_type,
                is_official_site = :is_official_site,
                website_guard_status = 'domain_conflict_preserved',
                updated_at = GETDATE()
            WHERE id=:id
        """), {
            "id": company_profile_id,
            **guard,
        })
        db.commit()

        guard["website_guard_status"] = "domain_conflict_preserved"
        guard["conflict_profile_id"] = conflict["id"]
        return guard

    db.execute(text("""
        UPDATE trade_company_profiles
        SET source_page_url = COALESCE(NULLIF(source_page_url, ''), :source_page_url),
            official_site_url = :official_site_url,
            domain = :domain,
            root_domain = :root_domain,
            source_page_type = :source_page_type,
            is_official_site = :is_official_site,
            website_guard_status = :website_guard_status,
            updated_at = GETDATE()
        WHERE id=:id
    """), {
        "id": company_profile_id,
        **guard,
    })
    db.commit()

    return guard


def apply_official_site_guard_for_customer(db: Session, customer_id: int) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1 id, domain, root_domain, website, source_page_url
        FROM trade_customers
        WHERE id=:id
        
    """), {"id": customer_id}).mappings().first()

    if not row:
        raise ValueError(f"customer not found: {customer_id}")

    row = dict(row)

    source = (
        row.get("source_page_url")
        or row.get("website")
        or row.get("domain")
        or row.get("root_domain")
    )

    guard = canonicalize_official_site(source, row.get("domain") or row.get("root_domain"))

    db.execute(text("""
        UPDATE trade_customers
        SET source_page_url = COALESCE(NULLIF(source_page_url, ''), :source_page_url),
            website = :official_site_url,
            domain = :domain,
            root_domain = :root_domain,
            source_page_type = :source_page_type,
            is_official_site = :is_official_site,
            website_guard_status = :website_guard_status,
            updated_at = GETDATE()
        WHERE id=:id
    """), {
        "id": customer_id,
        **guard,
    })
    db.commit()

    return guard
