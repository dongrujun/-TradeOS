from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.customer import Customer


def normalize_domain(value: str | None) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""

    if value.startswith("http://") or value.startswith("https://"):
        value = urlparse(value).netloc.lower()

    value = value.split("/")[0].strip()
    value = value.replace("www.", "")
    return value


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value or default)
    except Exception:
        return default


def get_dataforseo_auth() -> tuple[str, str]:
    login = os.getenv("DATAFORSEO_LOGIN", "").strip()
    password = os.getenv("DATAFORSEO_PASSWORD", "").strip()

    if not login or not password:
        raise ValueError("DATAFORSEO_LOGIN or DATAFORSEO_PASSWORD is missing")

    return login, password


def post_dataforseo(path: str, task: dict[str, Any]) -> dict[str, Any]:
    login, password = get_dataforseo_auth()
    base_url = os.getenv("DATAFORSEO_BASE_URL", "https://api.dataforseo.com").rstrip("/")
    timeout = safe_int(os.getenv("DATAFORSEO_TIMEOUT"), 45)

    url = base_url + path

    with httpx.Client(timeout=timeout) as client:
        resp = client.post(
            url,
            auth=(login, password),
            headers={"Content-Type": "application/json"},
            json=[task],
        )
        resp.raise_for_status()
        data = resp.json()

    status_code = safe_int(data.get("status_code"))
    if status_code and status_code != 20000:
        raise ValueError(
            f"DataForSEO error: status_code={status_code}, "
            f"message={data.get('status_message')}"
        )

    return data


def extract_items(data: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    for task in data.get("tasks", []) or []:
        for result in task.get("result", []) or []:
            if not isinstance(result, dict):
                continue

            result_items = result.get("items")
            if isinstance(result_items, list):
                items.extend([x for x in result_items if isinstance(x, dict)])
            elif result:
                items.append(result)

    return items


def compact_raw(data: dict[str, Any], max_items: int = 5) -> dict[str, Any]:
    return {
        "version": data.get("version"),
        "status_code": data.get("status_code"),
        "status_message": data.get("status_message"),
        "cost": data.get("cost"),
        "tasks_count": data.get("tasks_count"),
        "tasks_error": data.get("tasks_error"),
        "items_preview": extract_items(data)[:max_items],
    }


def check_google_ads_by_domain(domain: str) -> dict[str, Any]:
    domain = normalize_domain(domain)

    if not domain:
        return {
            "success": False,
            "domain": "",
            "has_ads": False,
            "ads_count": 0,
            "error": "domain is empty",
        }

    task: dict[str, Any] = {
        "target": domain,
        "platform": os.getenv("DATAFORSEO_ADS_PLATFORM", "google_search"),
        "language_code": os.getenv("DATAFORSEO_LANGUAGE_CODE", "en"),
        "depth": safe_int(os.getenv("DATAFORSEO_ADS_DEPTH"), 40),
    }

    location_code = os.getenv("DATAFORSEO_ADS_LOCATION_CODE", "").strip()
    if location_code:
        task["location_code"] = safe_int(location_code)

    try:
        data = post_dataforseo(
            "/v3/serp/google/ads_search/live/advanced",
            task,
        )
        items = extract_items(data)

        return {
            "success": True,
            "domain": domain,
            "has_ads": len(items) > 0,
            "ads_count": len(items),
            "items": items[:10],
            "raw": compact_raw(data),
        }

    except Exception as e:
        return {
            "success": False,
            "domain": domain,
            "has_ads": False,
            "ads_count": 0,
            "error": str(e),
        }


def check_business_listing_by_domain(domain: str, company_name: str | None = None) -> dict[str, Any]:
    domain = normalize_domain(domain)

    if not domain:
        return {
            "success": False,
            "domain": "",
            "has_listing": False,
            "listing_count": 0,
            "error": "domain is empty",
        }

    limit = safe_int(os.getenv("DATAFORSEO_BUSINESS_LISTINGS_LIMIT"), 3)

    task: dict[str, Any] = {
        "filters": [["domain", "=", domain]],
        "limit": limit,
    }

    try:
        data = post_dataforseo(
            "/v3/business_data/business_listings/search/live",
            task,
        )
        items = extract_items(data)

        # 兜底：有些 Business Listing 不一定按 domain 精准命中，尝试公司名弱查询
        if not items and company_name:
            fallback_task: dict[str, Any] = {
                "description": company_name[:255],
                "limit": limit,
            }
            fallback_data = post_dataforseo(
                "/v3/business_data/business_listings/search/live",
                fallback_task,
            )
            fallback_items = extract_items(fallback_data)

            matched = [
                x for x in fallback_items
                if normalize_domain(x.get("domain") or x.get("url")) == domain
            ]

            items = matched or fallback_items[:1]
            data = fallback_data

        return {
            "success": True,
            "domain": domain,
            "has_listing": len(items) > 0,
            "listing_count": len(items),
            "items": items[:5],
            "raw": compact_raw(data),
        }

    except Exception as e:
        return {
            "success": False,
            "domain": domain,
            "has_listing": False,
            "listing_count": 0,
            "error": str(e),
        }


def normalize_tags(tags: Any) -> list[str]:
    if not tags:
        return []

    if isinstance(tags, list):
        return [str(x).strip() for x in tags if str(x).strip()]

    if isinstance(tags, str):
        return [x.strip() for x in re.split(r"[,，;；\n]", tags) if x.strip()]

    return []


def merge_tags(existing: Any, additions: list[str]) -> list[str]:
    result: list[str] = []
    seen = set()

    for tag in normalize_tags(existing) + additions:
        tag = str(tag).strip()
        if not tag:
            continue

        key = tag.lower()
        if key in seen:
            continue

        seen.add(key)
        result.append(tag)

    return result


def listing_has_phone(item: dict[str, Any]) -> bool:
    if item.get("phone"):
        return True

    contact_info = item.get("contact_info")
    if isinstance(contact_info, dict):
        return bool(contact_info.get("phone") or contact_info.get("phones"))

    return False


def listing_has_address(item: dict[str, Any]) -> bool:
    return bool(item.get("address") or item.get("address_info"))


def listing_votes(item: dict[str, Any]) -> int:
    rating = item.get("rating")
    if isinstance(rating, dict):
        return safe_int(rating.get("votes_count"))
    return 0


def build_marketing_signal_summary(
    google_ads: dict[str, Any],
    business_listing: dict[str, Any],
) -> dict[str, Any]:
    tags: list[str] = []
    reasons: list[str] = []
    score_delta = 0

    if google_ads.get("has_ads"):
        ads_count = safe_int(google_ads.get("ads_count"))
        tags.extend(["Google Ads投放痕迹", "高获客预算", "海外流量获客"])
        reasons.append(f"Google Ads Transparency 命中 {ads_count} 条广告记录")
        score_delta += 30

    listing_items = business_listing.get("items") or []
    first_listing = listing_items[0] if listing_items else {}

    if business_listing.get("has_listing"):
        tags.extend(["Google商业实体", "企业实体可验证"])
        reasons.append("Business Listings 命中企业实体")
        score_delta += 15

        if listing_has_phone(first_listing):
            tags.append("有公开电话")
            score_delta += 10

        if listing_has_address(first_listing):
            tags.append("有公开地址")
            score_delta += 5

        if first_listing.get("is_claimed") is True:
            tags.append("Google地图已认领")
            score_delta += 5

        if listing_votes(first_listing) > 0:
            tags.append("有地图评价")
            score_delta += 5

    if google_ads.get("has_ads"):
        pain_point = (
            "该企业已有 Google Ads 投放痕迹，说明正在为海外流量付费；"
            "适合切入“把广告/SEO带来的被动询盘，升级为AI主动客户池和销售跟进系统”。"
        )
    elif business_listing.get("has_listing"):
        pain_point = (
            "该企业存在可验证商业实体和公开联系方式，适合进入销售触达池；"
            "可从“官网获客动作是否沉淀为客户资产”角度切入。"
        )
    else:
        pain_point = "暂未发现强营销投放信号，建议作为普通客户低成本邮件触达。"

    if not reasons:
        reasons.append("暂未命中 Google Ads 或 Business Listings 明确信号")

    return {
        "score_delta": min(score_delta, 60),
        "tags": tags,
        "reasons": reasons,
        "pain_point": pain_point,
    }


def check_domain_marketing_signals(domain: str, company_name: str | None = None) -> dict[str, Any]:
    clean_domain = normalize_domain(domain)

    google_ads = check_google_ads_by_domain(clean_domain)
    business_listing = check_business_listing_by_domain(clean_domain, company_name)
    summary = build_marketing_signal_summary(google_ads, business_listing)

    return {
        "domain": clean_domain,
        "summary": summary,
        "google_ads": google_ads,
        "business_listing": business_listing,
    }


def enrich_customer_marketing_signals(
    db: Session,
    customer_id: int,
    save: bool = True,
) -> dict[str, Any]:
    customer = db.query(Customer).filter(Customer.id == customer_id).first()

    if not customer:
        raise ValueError(f"customer not found: {customer_id}")

    domain = normalize_domain(customer.domain or customer.website)

    if not domain:
        raise ValueError(f"customer has no domain or website: {customer_id}")

    result = check_domain_marketing_signals(
        domain=domain,
        company_name=customer.company_name,
    )

    summary = result["summary"]

    if save:
        old_tags = normalize_tags(customer.tags)
        already_has_signal = any(
            x in old_tags
            for x in ["Google Ads投放痕迹", "Google商业实体"]
        )

        customer.tags = merge_tags(old_tags, summary["tags"])

        base_score = safe_int(customer.score)
        if not already_has_signal:
            customer.score = min(100, base_score + safe_int(summary["score_delta"]))
        else:
            customer.score = base_score

        old_pain = (customer.pain_points or "").strip()
        new_pain = summary["pain_point"]
        if new_pain and new_pain not in old_pain:
            customer.pain_points = (
                old_pain + "\n" + new_pain
            ).strip() if old_pain else new_pain

        signal_line = "【营销信号】" + "；".join(summary["reasons"])
        old_remark = (customer.remark or "").strip()
        if signal_line not in old_remark:
            customer.remark = (
                old_remark + "\n" + signal_line
            ).strip() if old_remark else signal_line

        db.add(customer)
        db.commit()
        db.refresh(customer)

    result["customer"] = {
        "id": customer.id,
        "company_name": customer.company_name,
        "domain": customer.domain,
        "website": customer.website,
        "score": customer.score,
        "tags": customer.tags,
        "pain_points": customer.pain_points,
        "remark": customer.remark,
    }
    result["saved"] = save

    return result


def batch_enrich_recent_customers(
    db: Session,
    limit: int = 10,
    only_without_signal: bool = True,
) -> list[dict[str, Any]]:
    q = db.query(Customer).filter(
        or_(
            Customer.domain.isnot(None),
            Customer.website.isnot(None),
        )
    ).order_by(Customer.id.desc())

    rows = q.limit(limit * 3 if only_without_signal else limit).all()

    targets: list[Customer] = []

    for c in rows:
        if only_without_signal:
            tags_text = " ".join(normalize_tags(c.tags))
            if "Google Ads投放痕迹" in tags_text or "Google商业实体" in tags_text:
                continue

        targets.append(c)

        if len(targets) >= limit:
            break

    results: list[dict[str, Any]] = []

    for c in targets:
        try:
            item = enrich_customer_marketing_signals(db=db, customer_id=c.id, save=True)
            item["success"] = True
            results.append(item)
        except Exception as e:
            results.append({
                "success": False,
                "customer_id": c.id,
                "company_name": c.company_name,
                "domain": c.domain,
                "website": c.website,
                "error": str(e),
            })

    return results
