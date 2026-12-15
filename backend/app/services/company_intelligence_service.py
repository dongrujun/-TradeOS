from __future__ import annotations

import json
import os
import re
from datetime import datetime, date
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.services.official_site_guard_service import apply_official_site_guard_for_customer

try:
    from app.services.marketing_signal_service import check_domain_marketing_signals
except Exception:
    check_domain_marketing_signals = None


def _json_default(obj):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    return str(obj)


def dumps_json(data: Any) -> str:
    return json.dumps(data or {}, ensure_ascii=False, default=_json_default)


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value or default)
    except Exception:
        return default


def normalize_domain(value: str | None) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""

    if value.startswith("http://") or value.startswith("https://"):
        value = urlparse(value).netloc.lower()

    value = value.split("/")[0].replace("www.", "").strip()
    return value


def normalize_url(value: str | None) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if not value.startswith("http://") and not value.startswith("https://"):
        value = "https://" + value
    return value


def extract_title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
    if not m:
        return ""
    return re.sub(r"\s+", " ", m.group(1)).strip()[:300]


def extract_meta_description(html: str) -> str:
    html = html or ""
    patterns = [
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
        r'<meta[^>]+content=["\'](.*?)["\'][^>]+name=["\']description["\']',
    ]
    for p in patterns:
        m = re.search(p, html, re.I | re.S)
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip()[:500]
    return ""


def extract_emails(text_value: str) -> list[str]:
    emails = re.findall(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text_value or "")
    result = []
    seen = set()

    for e in emails:
        key = e.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(e)

    return result[:10]


def extract_whatsapp(text_value: str) -> list[str]:
    text_value = text_value or ""
    patterns = [
        r"wa\.me/[0-9+]+",
        r"api\.whatsapp\.com/send\?phone=[0-9+]+",
        r"whatsapp[:：\s]+[+0-9\-\s]{6,}",
    ]

    hits = []
    for p in patterns:
        hits.extend(re.findall(p, text_value, re.I))

    return list(dict.fromkeys([x.strip() for x in hits if x.strip()]))[:10]


def extract_company_name_from_title(title: str, domain: str) -> str:
    title = (title or "").strip()
    if not title:
        return domain

    for sep in ["|", "-", "–", "—", "_"]:
        if sep in title:
            part = title.split(sep)[0].strip()
            if 2 <= len(part) <= 120:
                return part

    return title[:120]


def check_website_info(domain: str, website: str | None = None) -> dict[str, Any]:
    domain = normalize_domain(domain or website)
    url = normalize_url(website or domain)

    result = {
        "success": False,
        "domain": domain,
        "url": url,
        "title": "",
        "meta_description": "",
        "has_form": False,
        "has_inquiry_words": False,
        "has_whatsapp": False,
        "emails": [],
        "whatsapp_hits": [],
        "signals": [],
        "error": None,
    }

    if not url:
        result["error"] = "empty website"
        return result

    try:
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            resp = client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 company-intelligence-bot"},
            )

        html = resp.text or ""
        low = html.lower()

        plain = re.sub(r"<[^>]+>", " ", html)
        plain = re.sub(r"\s+", " ", plain)

        inquiry_words = [
            "get quote", "send inquiry", "request a quote", "request quote",
            "contact supplier", "rfq", "free sample", "download catalog",
            "whatsapp", "contact us", "inquiry"
        ]

        emails = extract_emails(html + " " + plain)
        whatsapp_hits = extract_whatsapp(html + " " + plain)

        signals = []

        has_form = "<form" in low
        has_inquiry_words = any(w in low for w in inquiry_words)
        has_whatsapp = bool(whatsapp_hits) or "whatsapp" in low

        if has_form:
            signals.append("官网存在表单")
        if has_inquiry_words:
            signals.append("官网存在询盘转化词")
        if has_whatsapp:
            signals.append("官网存在 WhatsApp 信号")
        if emails:
            signals.append("官网提取到邮箱")
        if any(x in low for x in ["manufacturer", "supplier", "factory", "exporter", "oem", "odm"]):
            signals.append("官网存在外贸供应商信号")
        if any(x in low for x in ["catalog", "certificate", "certification", "quality control"]):
            signals.append("官网存在目录/认证/质量信号")

        result.update({
            "success": True,
            "final_url": str(resp.url),
            "status_code": resp.status_code,
            "title": extract_title(html),
            "meta_description": extract_meta_description(html),
            "has_form": has_form,
            "has_inquiry_words": has_inquiry_words,
            "has_whatsapp": has_whatsapp,
            "emails": emails,
            "whatsapp_hits": whatsapp_hits,
            "signals": signals,
        })

        return result

    except Exception as e:
        result["error"] = str(e)
        return result


def check_marketing_signals(domain: str, company_name: str | None = None) -> dict[str, Any]:
    if check_domain_marketing_signals is None:
        return {
            "domain": domain,
            "summary": {
                "score_delta": 0,
                "tags": [],
                "reasons": ["marketing_signal_service 不可用"],
                "pain_point": "",
            },
            "google_ads": {
                "success": False,
                "has_ads": False,
                "ads_count": 0,
                "error": "marketing_signal_service unavailable",
            },
            "business_listing": {
                "success": False,
                "has_listing": False,
                "listing_count": 0,
                "error": "marketing_signal_service unavailable",
            },
        }

    return check_domain_marketing_signals(domain=domain, company_name=company_name)


def check_customs_placeholder(company_name: str | None) -> dict[str, Any]:
    return {
        "success": False,
        "enabled": False,
        "company_name": company_name,
        "provider": "importyeti/apify",
        "token_ready": bool(os.getenv("APIFY_TOKEN", "").strip()),
        "actor_id": os.getenv("IMPORTYETI_ACTOR_ID", "").strip(),
        "message": "本版先不自动执行海关查询，已预留 customs_info_json；下一步再接 ImportYeti / 海关 Actor。",
    }


def build_score(
    website_info: dict[str, Any],
    marketing_info: dict[str, Any],
    customs_info: dict[str, Any],
) -> dict[str, Any]:
    website_score = 0
    sem_score = 0
    entity_score = 0
    customs_score = 0

    if website_info.get("success"):
        website_score += 10
    if website_info.get("has_form"):
        website_score += 15
    if website_info.get("has_inquiry_words"):
        website_score += 15
    if website_info.get("has_whatsapp"):
        website_score += 10
    if website_info.get("emails"):
        website_score += 10
    if "官网存在外贸供应商信号" in (website_info.get("signals") or []):
        website_score += 15
    if "官网存在目录/认证/质量信号" in (website_info.get("signals") or []):
        website_score += 5

    google_ads = marketing_info.get("google_ads") or {}
    business_listing = marketing_info.get("business_listing") or {}

    if google_ads.get("has_ads"):
        sem_score += 30
        if safe_int(google_ads.get("ads_count")) >= 10:
            sem_score += 10

    if business_listing.get("has_listing"):
        entity_score += 15
        items = business_listing.get("items") or []
        first = items[0] if items else {}

        if first.get("phone"):
            entity_score += 10
        if first.get("address") or first.get("address_info"):
            entity_score += 5
        if first.get("is_claimed") is True:
            entity_score += 5

    if customs_info.get("success"):
        customs_score += 25

    total = min(100, website_score + sem_score + entity_score + customs_score)

    if total >= 85:
        level = "A类｜强销售对象"
    elif total >= 70:
        level = "B类｜重点开发"
    elif total >= 50:
        level = "C类｜普通触达"
    else:
        level = "D类｜低优先级"

    return {
        "intelligence_score": total,
        "lead_level": level,
        "website_score": website_score,
        "sem_score": sem_score,
        "entity_score": entity_score,
        "customs_score": customs_score,
    }


def build_text_summary(
    company_name: str | None,
    domain: str,
    website_info: dict[str, Any],
    marketing_info: dict[str, Any],
    customs_info: dict[str, Any],
    score: dict[str, Any],
) -> dict[str, str]:
    title = website_info.get("title") or ""
    name = company_name or extract_company_name_from_title(title, domain)

    website_parts = []
    if website_info.get("success"):
        website_parts.append("官网可访问")
    if title:
        website_parts.append(f"标题：{title}")
    if website_info.get("signals"):
        website_parts.append("官网信号：" + "、".join(website_info.get("signals") or []))

    website_summary = "；".join(website_parts) or "官网信息暂未成功提取。"

    google_ads = marketing_info.get("google_ads") or {}
    business_listing = marketing_info.get("business_listing") or {}

    if google_ads.get("has_ads"):
        sem_summary = f"发现 Google Ads 投放痕迹，广告记录约 {google_ads.get('ads_count', 0)} 条。"
    else:
        sem_summary = "暂未发现 Google Ads 明确信号。"

    if business_listing.get("has_listing"):
        entity_summary = f"Business Listings 命中企业实体，记录数 {business_listing.get('listing_count', 0)}。"
    else:
        entity_summary = "暂未发现 Business Listings 明确企业实体。"

    customs_summary = customs_info.get("message") or "海关数据暂未查询。"

    if google_ads.get("has_ads"):
        pain = (
            f"{name} 已有 Google Ads 投放痕迹，说明正在为海外流量付费；"
            "但广告和 SEO 本质仍偏被动获客，适合切入 AI 主动客户池系统。"
        )
        sales_angle = "你们已经在买海外流量，我们可以帮你把流量升级成可沉淀、可跟进、可分配的客户资产。"
    elif website_info.get("has_form") or website_info.get("has_inquiry_words"):
        pain = (
            f"{name} 官网已有询盘入口，说明具备外贸获客基础；"
            "但目前更像是在等客户提交表单，缺少主动发现海外下游采购的能力。"
        )
        sales_angle = "你们已经有官网和询盘入口，下一步应该从等询盘升级为主动挖客户。"
    else:
        pain = f"{name} 当前公开获客信号有限，建议先低成本触达，验证是否有外贸获客需求。"
        sales_angle = "我们可以先帮你们做一版海外客户池样本，判断产品是否适合主动获客。"

    return {
        "website_summary": website_summary,
        "sem_summary": sem_summary,
        "entity_summary": entity_summary,
        "customs_summary": customs_summary,
        "pain_points": pain,
        "sales_angle": sales_angle,
        "next_action": "建议优先生成定制开发信，并由销售结合官网与广告信号进行触达。",
    }


def create_pending_company_intelligence_report(
    db: Session,
    *,
    task_id: int | None,
    discovered_website_id: int | None,
    company_name: str | None,
    domain: str,
    candidate_url: str | None,
    website: str | None,
    source_engine: str | None = None,
) -> int | None:
    domain = normalize_domain(domain or candidate_url or website)
    website = website or normalize_url(candidate_url or domain)

    if not domain:
        return None

    exists = None
    if discovered_website_id:
        exists = db.execute(text("""
            SELECT TOP 1 id FROM company_intelligence_reports
            WHERE discovered_website_id=:discovered_website_id
            
        """), {"discovered_website_id": discovered_website_id}).mappings().first()

    params = {
        "task_id": task_id,
        "discovered_website_id": discovered_website_id,
        "company_name": company_name,
        "domain": domain,
        "candidate_url": candidate_url,
        "website": website,
        "source_engine": source_engine,
    }

    if exists:
        report_id = exists["id"]
        params["id"] = report_id
        db.execute(text("""
            UPDATE company_intelligence_reports
            SET task_id=:task_id,
                company_name=COALESCE(:company_name, company_name),
                domain=:domain,
                candidate_url=:candidate_url,
                website=:website,
                source_engine=:source_engine,
                report_status=CASE WHEN report_status='success' THEN 'success' ELSE 'pending' END,
                updated_at=GETDATE()
            WHERE id=:id
        """), params)
    else:
        db.execute(text("""
            INSERT INTO company_intelligence_reports (
                task_id, discovered_website_id, company_name, domain,
                candidate_url, website, source_engine, report_status
            ) VALUES (
                :task_id, :discovered_website_id, :company_name, :domain,
                :candidate_url, :website, :source_engine, 'pending'
            )
        """), params)
        report_id = db.execute(text("SELECT LAST_INSERT_ID() AS id")).mappings().first()["id"]

    db.commit()
    return int(report_id)


def run_company_intelligence_for_discovered_website(
    db: Session,
    *,
    task_id: int | None,
    discovered_website_id: int | None,
    company_name: str | None,
    domain: str,
    candidate_url: str | None,
    website: str | None = None,
    source_engine: str | None = None,
    include_customs: bool = False,
) -> dict[str, Any]:
    domain = normalize_domain(domain or candidate_url or website)
    website = website or normalize_url(candidate_url or domain)

    report_id = create_pending_company_intelligence_report(
        db,
        task_id=task_id,
        discovered_website_id=discovered_website_id,
        company_name=company_name,
        domain=domain,
        candidate_url=candidate_url,
        website=website,
        source_engine=source_engine,
    )

    try:
        website_info = check_website_info(domain=domain, website=website)
        inferred_name = company_name or extract_company_name_from_title(website_info.get("title") or "", domain)

        marketing_info = check_marketing_signals(domain=domain, company_name=inferred_name)

        customs_info = check_customs_placeholder(inferred_name) if include_customs else {
            "success": False,
            "enabled": False,
            "message": "本次未启用海关数据查询。",
        }

        score = build_score(website_info, marketing_info, customs_info)
        texts = build_text_summary(inferred_name, domain, website_info, marketing_info, customs_info, score)

        raw = {
            "task_id": task_id,
            "discovered_website_id": discovered_website_id,
            "company_name": inferred_name,
            "domain": domain,
            "candidate_url": candidate_url,
            "website": website,
            "score": score,
            "texts": texts,
            "website_info": website_info,
            "marketing_info": marketing_info,
            "customs_info": customs_info,
        }

        db.execute(text("""
            UPDATE company_intelligence_reports
            SET company_name=:company_name,
                domain=:domain,
                candidate_url=:candidate_url,
                website=:website,
                source_engine=:source_engine,
                report_status='success',
                error_message=NULL,
                intelligence_score=:intelligence_score,
                lead_level=:lead_level,
                website_score=:website_score,
                sem_score=:sem_score,
                customs_score=:customs_score,
                entity_score=:entity_score,
                website_summary=:website_summary,
                sem_summary=:sem_summary,
                customs_summary=:customs_summary,
                entity_summary=:entity_summary,
                sales_angle=:sales_angle,
                pain_points=:pain_points,
                next_action=:next_action,
                website_info_json=:website_info_json,
                sem_info_json=:sem_info_json,
                business_listing_json=:business_listing_json,
                customs_info_json=:customs_info_json,
                raw_json=:raw_json,
                updated_at=GETDATE()
            WHERE id=:id
        """), {
            "id": report_id,
            "company_name": inferred_name,
            "domain": domain,
            "candidate_url": candidate_url,
            "website": website,
            "source_engine": source_engine,
            "intelligence_score": score["intelligence_score"],
            "lead_level": score["lead_level"],
            "website_score": score["website_score"],
            "sem_score": score["sem_score"],
            "customs_score": score["customs_score"],
            "entity_score": score["entity_score"],
            "website_summary": texts["website_summary"],
            "sem_summary": texts["sem_summary"],
            "customs_summary": texts["customs_summary"],
            "entity_summary": texts["entity_summary"],
            "sales_angle": texts["sales_angle"],
            "pain_points": texts["pain_points"],
            "next_action": texts["next_action"],
            "website_info_json": dumps_json(website_info),
            "sem_info_json": dumps_json(marketing_info.get("google_ads") or {}),
            "business_listing_json": dumps_json(marketing_info.get("business_listing") or {}),
            "customs_info_json": dumps_json(customs_info),
            "raw_json": dumps_json(raw),
        })
        db.commit()

        try:
            quality_result = recompute_company_intelligence_report_quality(db, report_id)
            score = {
                "intelligence_score": quality_result.get("intelligence_score"),
                "lead_level": quality_result.get("lead_level"),
                "website_score": quality_result.get("website_score"),
                "sem_score": quality_result.get("sem_score"),
                "entity_score": quality_result.get("entity_score"),
                "customs_score": quality_result.get("customs_score"),
            }
            texts["sem_summary"] = quality_result.get("ads_strength") or texts.get("sem_summary")
        except Exception as _quality_error:
            print(f"[company-intelligence] recompute quality failed: {_quality_error}")

        return {
            "success": True,
            "report_id": report_id,
            "domain": domain,
            "score": score,
            "texts": texts,
        }

    except Exception as e:
        db.execute(text("""
            UPDATE company_intelligence_reports
            SET report_status='failed',
                error_message=:error_message,
                updated_at=GETDATE()
            WHERE id=:id
        """), {
            "id": report_id,
            "error_message": str(e)[:2000],
        })
        db.commit()

        return {
            "success": False,
            "report_id": report_id,
            "domain": domain,
            "error": str(e),
        }


def list_company_intelligence_by_task(db: Session, task_id: int, limit: int = 200, offset: int = 0) -> dict[str, Any]:
    rows = db.execute(text("""
        SELECT
            dw.id AS discovered_website_id,
            dw.task_id,
            dw.candidate_url,
            dw.domain,
            dw.title,
            dw.is_selected,
            dw.confidence_score,
            dw.source_engine,
            r.id AS report_id,
            r.report_status,
            r.error_message,
            r.company_name,
            r.website,
            r.intelligence_score,
            r.lead_level,
            r.website_score,
            r.sem_score,
            r.customs_score,
            r.entity_score,
            r.site_type,
            r.is_official_site,
            r.ads_strength,
            r.google_ads_found,
            r.google_ads_count,
            r.google_ads_verified_count,
            r.google_ads_advertiser_count,
            r.google_ads_first_shown,
            r.google_ads_last_shown,
            r.google_ads_advertisers,
            r.website_summary,
            r.sem_summary,
            r.customs_summary,
            r.entity_summary,
            r.sales_angle,
            r.pain_points,
            r.next_action,
            r.updated_at AS report_updated_at
        FROM trade_discovered_websites dw
        LEFT JOIN company_intelligence_reports r
          ON r.discovered_website_id = dw.id
        WHERE dw.task_id=:task_id
        ORDER BY
          COALESCE(r.is_official_site, 0) DESC,
          COALESCE(r.google_ads_found, 0) DESC,
          COALESCE(r.google_ads_count, 0) DESC,
          COALESCE(r.google_ads_last_shown, '') DESC,
          COALESCE(r.intelligence_score, 0) DESC,
          dw.confidence_score DESC,
          dw.id DESC
        OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
    """), {
        "task_id": task_id,
        "limit": limit,
        "offset": offset,
    }).mappings().all()

    total = db.execute(text("""
        SELECT COUNT(*) AS c
        FROM trade_discovered_websites
        WHERE task_id=:task_id
    """), {"task_id": task_id}).mappings().first()["c"]

    return {
        "task_id": task_id,
        "total": int(total or 0),
        "list": [dict(r) for r in rows],
        "limit": limit,
        "offset": offset,
    }


# ===== ADS_FOCUSED_QUALITY_RECOMPUTE_V1 START =====

def _ci_load_json(value):
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value)
    except Exception:
        return {"_raw": value}


def classify_site_type_for_intelligence(domain: str, candidate_url: str | None = None) -> dict[str, Any]:
    d = normalize_domain(domain)
    u = (candidate_url or "").lower()

    platform_domains = [
        "alibaba.com", "made-in-china.com", "globalsources.com", "tradekey.com",
        "tradebig.com", "tradekorea.com", "imexbb.com", "chinagoods.com",
        "86exporter.com", "fobshanghai.com", "exportgenius.in", "patsnap.com",
        "freeservers.com", "50webs.com", "tradejob.net"
    ]

    forum_or_directory = [
        "bbs.", "forum", "directory", "supplier-list", "company-list"
    ]

    if any(d == x or d.endswith("." + x) for x in platform_domains):
        return {
            "site_type": "b2b_platform_or_directory",
            "is_official_site": 0,
            "score_cap": 49,
            "reason": "平台页/目录页，不按企业独立官网评估",
        }

    if any(x in d or x in u for x in forum_or_directory):
        return {
            "site_type": "forum_or_directory",
            "is_official_site": 0,
            "score_cap": 49,
            "reason": "论坛/目录页，不按企业独立官网评估",
        }

    if d.count(".") >= 2:
        # en.xxx.com / ru.xxx.com 这类保留，但 chinagoods/tradekorea 等上面已拦截
        return {
            "site_type": "subdomain_official_possible",
            "is_official_site": 1,
            "score_cap": 85,
            "reason": "子域名官网，保留但最高不直接满分",
        }

    return {
        "site_type": "independent_official_site",
        "is_official_site": 1,
        "score_cap": 100,
        "reason": "疑似企业独立官网",
    }


def extract_google_ads_metrics_for_intelligence(sem_info: dict[str, Any]) -> dict[str, Any]:
    items = sem_info.get("items") or []

    advertisers = []
    advertiser_ids = set()
    verified_count = 0
    first_dates = []
    last_dates = []
    creatives = []

    for item in items:
        advertiser_id = item.get("advertiser_id")
        title = item.get("title")
        creative_id = item.get("creative_id")

        if advertiser_id:
            advertiser_ids.add(str(advertiser_id))

        if title and title not in advertisers:
            advertisers.append(title)

        if item.get("verified") is True:
            verified_count += 1

        if item.get("first_shown"):
            first_dates.append(str(item.get("first_shown")))

        if item.get("last_shown"):
            last_dates.append(str(item.get("last_shown")))

        creatives.append({
            "advertiser_id": advertiser_id,
            "creative_id": creative_id,
            "title": title,
            "verified": item.get("verified"),
            "format": item.get("format"),
            "first_shown": item.get("first_shown"),
            "last_shown": item.get("last_shown"),
            "url": item.get("url"),
            "preview_image": item.get("preview_image"),
        })

    ads_count = safe_int(sem_info.get("ads_count"))
    if not ads_count:
        ads_count = len(items)

    if ads_count <= 0:
        strength = "无广告信号"
    elif ads_count == 1:
        strength = "弱广告痕迹"
    elif ads_count <= 4:
        strength = "轻度投放"
    elif ads_count <= 14:
        strength = "持续投放"
    elif ads_count <= 29:
        strength = "强投放"
    else:
        strength = "高预算投放"

    return {
        "google_ads_found": 1 if sem_info.get("has_ads") else 0,
        "google_ads_count": ads_count,
        "google_ads_verified_count": verified_count,
        "google_ads_advertiser_count": len(advertiser_ids) or len(advertisers),
        "google_ads_first_shown": min(first_dates) if first_dates else None,
        "google_ads_last_shown": max(last_dates) if last_dates else None,
        "google_ads_advertisers": advertisers[:20],
        "google_ads_creatives": creatives[:30],
        "ads_strength": strength,
    }


def recompute_company_intelligence_report_quality(db: Session, report_id: int) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1 *
        FROM company_intelligence_reports
        WHERE id=:id
        
    """), {"id": report_id}).mappings().first()

    if not row:
        raise ValueError(f"company_intelligence_report not found: {report_id}")

    row = dict(row)

    domain = row.get("domain")
    candidate_url = row.get("candidate_url") or row.get("website")

    website_info = _ci_load_json(row.get("website_info_json"))
    sem_info = _ci_load_json(row.get("sem_info_json"))
    listing_info = _ci_load_json(row.get("business_listing_json"))
    customs_info = _ci_load_json(row.get("customs_info_json"))

    site = classify_site_type_for_intelligence(domain, candidate_url)
    ads = extract_google_ads_metrics_for_intelligence(sem_info)

    # 官网只做辅助判断，询盘词不再加核心分
    website_score = 0
    if website_info.get("success"):
        website_score += 6
    if website_info.get("emails"):
        website_score += 5
    if website_info.get("has_whatsapp"):
        website_score += 5
    if website_info.get("has_form"):
        website_score += 4

    signals = website_info.get("signals") or []
    if "官网存在外贸供应商信号" in signals:
        website_score += 7
    if "官网存在目录/认证/质量信号" in signals:
        website_score += 3

    # 广告是核心
    ads_count = ads["google_ads_count"]
    sem_score = 0
    if ads_count == 1:
        sem_score = 12
    elif 2 <= ads_count <= 4:
        sem_score = 22
    elif 5 <= ads_count <= 14:
        sem_score = 38
    elif 15 <= ads_count <= 29:
        sem_score = 52
    elif ads_count >= 30:
        sem_score = 65

    # 实体只做真实性辅助，并且必须 domain 精准一致才给实体分
    entity_score = 0
    listing_items = listing_info.get("items") or []
    exact_listing = None
    for item in listing_items:
        item_domain = normalize_domain(item.get("domain") or item.get("url"))
        if item_domain and item_domain == normalize_domain(domain):
            exact_listing = item
            break

    if exact_listing:
        entity_score += 6
        if exact_listing.get("phone"):
            entity_score += 3
        if exact_listing.get("address") or exact_listing.get("address_info"):
            entity_score += 3
        if exact_listing.get("is_claimed") is True:
            entity_score += 2

    customs_score = 25 if customs_info.get("success") else 0

    raw_score = website_score + sem_score + entity_score + customs_score
    intelligence_score = min(site["score_cap"], min(100, raw_score))

    # 分层围绕广告数量，而不是官网成熟度
    if site["is_official_site"] == 0:
        if ads_count >= 15:
            lead_level = "C类｜平台广告线索｜非目标官网"
        else:
            lead_level = "D类｜非独立官网"
    elif ads_count >= 30:
        lead_level = "A类｜高预算广告投放对象"
    elif ads_count >= 15:
        lead_level = "A类｜强广告投放对象"
    elif ads_count >= 5:
        lead_level = "B类｜持续投放重点开发"
    elif ads_count >= 2:
        lead_level = "C类｜轻度投放观察"
    elif ads_count >= 1:
        lead_level = "C类｜弱广告痕迹"
    else:
        lead_level = "D类｜无明确广告信号"

    # 公司名兜底清洗：避免 Contact Us / About Us / OEM 这类页面标题污染公司名
    bad_names = {"contact us", "about us", "oem", "home", "products", "factory"}
    current_name = (row.get("company_name") or "").strip()
    advertisers_for_name = ads.get("google_ads_advertisers") or []

    if (not current_name) or current_name.lower() in bad_names or len(current_name) <= 3:
        if advertisers_for_name:
            current_name = advertisers_for_name[0]
        elif website_info.get("title"):
            current_name = extract_company_name_from_title(website_info.get("title") or "", domain)
        else:
            current_name = domain

    if ads_count >= 15:
        sem_summary = (
            f"Google Ads 强投放：检测到约 {ads_count} 条广告记录，"
            f"广告主约 {ads['google_ads_advertiser_count']} 个，"
            f"样本已验证广告 {ads['google_ads_verified_count']} 条，"
            f"最近展示时间：{ads['google_ads_last_shown'] or '未知'}。"
        )
        sales_angle = "你们已经持续投入 Google Ads 获客，我们可以帮你把广告流量沉淀成可追踪、可分配、可持续跟进的主动客户池。"
    elif ads_count >= 5:
        sem_summary = (
            f"Google Ads 持续投放：检测到约 {ads_count} 条广告记录，"
            f"最近展示时间：{ads['google_ads_last_shown'] or '未知'}。"
        )
        sales_angle = "你们已经有持续广告投放动作，可以进一步把被动询盘升级为主动获客系统。"
    elif ads_count >= 1:
        sem_summary = (
            f"Google Ads 弱广告痕迹：检测到约 {ads_count} 条广告记录，"
            f"最近展示时间：{ads['google_ads_last_shown'] or '未知'}。"
        )
        sales_angle = "检测到少量广告投放痕迹，可用低成本方式验证其外贸获客需求。"
    else:
        sem_summary = "暂未发现 Google Ads 明确投放记录。"
        sales_angle = "暂未发现广告投放信号，建议作为普通线索低成本触达。"

    if site["is_official_site"] == 0:
        pain_points = f"该结果属于{site['reason']}；不建议作为独立官网强销售对象，可作为补充线索参考。"
    elif ads_count >= 5:
        pain_points = "该企业存在明确 Google Ads 投放动作，说明正在为海外流量付费；核心切入点应围绕广告流量沉淀、客户池跟进和主动获客效率。"
    elif ads_count >= 1:
        pain_points = "该企业存在少量 Google Ads 痕迹，说明可能尝试过海外付费获客；适合用轻量案例或样本客户池切入。"
    else:
        pain_points = "暂未发现明确广告投放信号，不宜作为高优先级销售对象。"

    next_action = "优先查看 Google Ads 数量、最近展示时间和广告主信息，再决定是否电话/邮件组合触达。"

    db.execute(text("""
        UPDATE company_intelligence_reports
        SET company_name=:company_name,
            site_type=:site_type,
            is_official_site=:is_official_site,
            ads_strength=:ads_strength,
            intelligence_score=:intelligence_score,
            lead_level=:lead_level,
            website_score=:website_score,
            sem_score=:sem_score,
            entity_score=:entity_score,
            customs_score=:customs_score,
            google_ads_found=:google_ads_found,
            google_ads_count=:google_ads_count,
            google_ads_verified_count=:google_ads_verified_count,
            google_ads_advertiser_count=:google_ads_advertiser_count,
            google_ads_first_shown=:google_ads_first_shown,
            google_ads_last_shown=:google_ads_last_shown,
            google_ads_advertisers=:google_ads_advertisers,
            google_ads_creatives=:google_ads_creatives,
            sem_summary=:sem_summary,
            sales_angle=:sales_angle,
            pain_points=:pain_points,
            next_action=:next_action,
            updated_at=GETDATE()
        WHERE id=:id
    """), {
        "id": report_id,
        "company_name": current_name,
        "site_type": site["site_type"],
        "is_official_site": site["is_official_site"],
        "ads_strength": ads["ads_strength"],
        "intelligence_score": intelligence_score,
        "lead_level": lead_level,
        "website_score": website_score,
        "sem_score": sem_score,
        "entity_score": entity_score,
        "customs_score": customs_score,
        "google_ads_found": ads["google_ads_found"],
        "google_ads_count": ads["google_ads_count"],
        "google_ads_verified_count": ads["google_ads_verified_count"],
        "google_ads_advertiser_count": ads["google_ads_advertiser_count"],
        "google_ads_first_shown": ads["google_ads_first_shown"],
        "google_ads_last_shown": ads["google_ads_last_shown"],
        "google_ads_advertisers": dumps_json(ads["google_ads_advertisers"]),
        "google_ads_creatives": dumps_json(ads["google_ads_creatives"]),
        "sem_summary": sem_summary,
        "sales_angle": sales_angle,
        "pain_points": pain_points,
        "next_action": next_action,
    })
    db.commit()

    return {
        "report_id": report_id,
        "domain": domain,
        "site_type": site["site_type"],
        "ads_count": ads_count,
        "ads_strength": ads["ads_strength"],
        "intelligence_score": intelligence_score,
        "lead_level": lead_level,
        "website_score": website_score,
        "sem_score": sem_score,
        "entity_score": entity_score,
        "customs_score": customs_score,
    }

# ===== ADS_FOCUSED_QUALITY_RECOMPUTE_V1 END =====


# ===== CUSTOMER_AFTER_AI_ENRICH_INTELLIGENCE_V1 START =====

def run_company_intelligence_for_customer_after_enrich(
    db: Session,
    *,
    customer_id: int,
    include_customs: bool = False,
) -> dict[str, Any]:
    """
    正确主链路：
    AI 富化 company_profile
    -> build_customer_from_company 落 trade_customers
    -> 基于 trade_customers 中的公司名、官网、域名、联系方式再查广告/SEM
    """
    # 守卫2：广告背调前，强制把 contact/about/product 页面回推为官网首页。
    try:
        apply_official_site_guard_for_customer(db, customer_id)
    except Exception as guard_error:
        print(f"[official-site-guard] customer guard failed customer_id={customer_id}: {guard_error}")
    row = db.execute(text("""
        SELECT TOP 1
            c.id AS customer_id,
            c.company_profile_id,
            c.company_name,
            c.website,
            c.domain,
            c.source_page_url,
            c.industry,
            c.main_products,
            c.ai_summary,
            c.email,
            c.phone,
            c.whatsapp,
            cp.official_site_url,
            cp.domain AS profile_domain,
            cp.company_name AS profile_company_name
        FROM trade_customers c
        LEFT JOIN trade_company_profiles cp ON cp.id = c.company_profile_id
        WHERE c.id=:customer_id
        
    """), {"customer_id": customer_id}).mappings().first()

    if not row:
        raise ValueError(f"customer not found: {customer_id}")

    row = dict(row)

    website = (
        row.get("website")
        or row.get("official_site_url")
        or row.get("source_page_url")
        or ""
    )

    domain = normalize_domain(
        row.get("domain")
        or row.get("profile_domain")
        or website
    )

    if not domain:
        raise ValueError(f"customer has no domain/website: {customer_id}")

    company_name = (
        row.get("company_name")
        or row.get("profile_company_name")
        or domain
    )

    website = normalize_url(website or domain)

    exists = db.execute(text("""
        SELECT TOP 1 id
        FROM company_intelligence_reports
        WHERE customer_id=:customer_id
        
    """), {"customer_id": customer_id}).mappings().first()

    params = {
        "customer_id": row.get("customer_id"),
        "company_profile_id": row.get("company_profile_id"),
        "company_name": company_name,
        "domain": domain,
        "candidate_url": row.get("source_page_url") or website,
        "website": website,
        "source_engine": "customer_after_ai_enrich",
    }

    if exists:
        report_id = int(exists["id"])
        params["id"] = report_id
        db.execute(text("""
            UPDATE company_intelligence_reports
            SET company_profile_id=:company_profile_id,
                company_name=:company_name,
                domain=:domain,
                candidate_url=:candidate_url,
                website=:website,
                source_engine=:source_engine,
                report_status='running',
                error_message=NULL,
                updated_at=GETDATE()
            WHERE id=:id
        """), params)
    else:
        db.execute(text("""
            INSERT INTO company_intelligence_reports (
                customer_id, company_profile_id, company_name, domain,
                candidate_url, website, source_engine, report_status
            ) VALUES (
                :customer_id, :company_profile_id, :company_name, :domain,
                :candidate_url, :website, :source_engine, 'running'
            )
        """), params)
        report_id = int(db.execute(text("SELECT LAST_INSERT_ID() AS id")).mappings().first()["id"])

    db.commit()

    try:
        website_info = check_website_info(domain=domain, website=website)

        inferred_name = company_name
        if (not inferred_name) or inferred_name.lower() in {"contact us", "about us", "home", "products"}:
            inferred_name = extract_company_name_from_title(website_info.get("title") or "", domain)

        marketing_info = check_marketing_signals(domain=domain, company_name=inferred_name)

        customs_info = check_customs_placeholder(inferred_name) if include_customs else {
            "success": False,
            "enabled": False,
            "message": "本次未启用海关数据查询。",
        }

        score = build_score(website_info, marketing_info, customs_info)
        texts = build_text_summary(inferred_name, domain, website_info, marketing_info, customs_info, score)

        raw = {
            "customer": row,
            "company_name": inferred_name,
            "domain": domain,
            "website": website,
            "score": score,
            "texts": texts,
            "website_info": website_info,
            "marketing_info": marketing_info,
            "customs_info": customs_info,
        }

        db.execute(text("""
            UPDATE company_intelligence_reports
            SET company_name=:company_name,
                domain=:domain,
                website=:website,
                report_status='success',
                error_message=NULL,
                intelligence_score=:intelligence_score,
                lead_level=:lead_level,
                website_score=:website_score,
                sem_score=:sem_score,
                customs_score=:customs_score,
                entity_score=:entity_score,
                website_summary=:website_summary,
                sem_summary=:sem_summary,
                customs_summary=:customs_summary,
                entity_summary=:entity_summary,
                sales_angle=:sales_angle,
                pain_points=:pain_points,
                next_action=:next_action,
                website_info_json=:website_info_json,
                sem_info_json=:sem_info_json,
                business_listing_json=:business_listing_json,
                customs_info_json=:customs_info_json,
                raw_json=:raw_json,
                updated_at=GETDATE()
            WHERE id=:id
        """), {
            "id": report_id,
            "company_name": inferred_name,
            "domain": domain,
            "website": website,
            "intelligence_score": score["intelligence_score"],
            "lead_level": score["lead_level"],
            "website_score": score["website_score"],
            "sem_score": score["sem_score"],
            "customs_score": score["customs_score"],
            "entity_score": score["entity_score"],
            "website_summary": texts["website_summary"],
            "sem_summary": texts["sem_summary"],
            "customs_summary": texts["customs_summary"],
            "entity_summary": texts["entity_summary"],
            "sales_angle": texts["sales_angle"],
            "pain_points": texts["pain_points"],
            "next_action": texts["next_action"],
            "website_info_json": dumps_json(website_info),
            "sem_info_json": dumps_json(marketing_info.get("google_ads") or {}),
            "business_listing_json": dumps_json(marketing_info.get("business_listing") or {}),
            "customs_info_json": dumps_json(customs_info),
            "raw_json": dumps_json(raw),
        })
        db.commit()

        # 用广告优先评分重新规整，不重新请求外部 API
        try:
            quality = recompute_company_intelligence_report_quality(db, report_id)
        except Exception as quality_error:
            quality = {
                "error": str(quality_error),
                "intelligence_score": score["intelligence_score"],
                "lead_level": score["lead_level"],
            }

        return {
            "success": True,
            "report_id": report_id,
            "customer_id": customer_id,
            "company_profile_id": row.get("company_profile_id"),
            "domain": domain,
            "company_name": inferred_name,
            "quality": quality,
        }

    except Exception as e:
        db.execute(text("""
            UPDATE company_intelligence_reports
            SET report_status='failed',
                error_message=:error_message,
                updated_at=GETDATE()
            WHERE id=:id
        """), {"id": report_id, "error_message": str(e)[:2000]})
        db.commit()

        return {
            "success": False,
            "report_id": report_id,
            "customer_id": customer_id,
            "domain": domain,
            "error": str(e),
        }

# ===== CUSTOMER_AFTER_AI_ENRICH_INTELLIGENCE_V1 END =====


# ===== WEBSITE_TO_ENRICHED_CUSTOMER_INTELLIGENCE_V1 START =====

def run_company_intelligence_by_website_after_enrich(
    db: Session,
    *,
    website: str,
    include_customs: bool = False,
) -> dict[str, Any]:
    """
    前端只传 website。
    后端自动按 domain 反查：
    1. 优先找 trade_customers
    2. 找不到再找 trade_company_profiles
    3. 如果 company_profile 存在，先 build_customer_from_company，再查广告背调
    4. 如果都没有，返回 needs_enrich，不直接查广告，避免跳过 AI 富化链路
    """
    from app.services.customer_build_service import build_customer_from_company

    raw_website = (website or "").strip()
    domain = normalize_domain(raw_website)

    if not domain:
        raise ValueError("website/domain is empty")

    like_domain = f"%{domain}%"

    # 1. 优先查已经正式入库的 trade_customers
    customer = db.execute(text("""
        SELECT TOP 1
            c.id,
            c.company_profile_id,
            c.company_name,
            c.domain,
            c.website
        FROM trade_customers c
        LEFT JOIN trade_company_profiles cp ON cp.id = c.company_profile_id
        WHERE
            c.domain = :domain
            OR REPLACE(REPLACE(REPLACE(c.website, 'https://', ''), 'http://', ''), 'www.', '') LIKE :like_domain
            OR cp.domain = :domain
            OR REPLACE(REPLACE(REPLACE(cp.official_site_url, 'https://', ''), 'http://', ''), 'www.', '') LIKE :like_domain
        ORDER BY c.id DESC
        
    """), {
        "domain": domain,
        "like_domain": like_domain,
    }).mappings().first()

    if customer:
        result = run_company_intelligence_for_customer_after_enrich(
            db,
            customer_id=int(customer["id"]),
            include_customs=include_customs,
        )
        result["resolve_mode"] = "customer_found_by_website"
        result["input_website"] = raw_website
        return result

    # 2. 再查 AI 富化后的 trade_company_profiles
    profile = db.execute(text("""
        SELECT TOP 1
            id,
            company_name,
            domain,
            official_site_url,
            source_page_url,
            ai_summary,
            main_products,
            contact_email,
            contact_phone,
            whatsapp
        FROM trade_company_profiles
        WHERE
            domain = :domain
            OR REPLACE(REPLACE(REPLACE(official_site_url, 'https://', ''), 'http://', ''), 'www.', '') LIKE :like_domain
            OR REPLACE(REPLACE(REPLACE(source_page_url, 'https://', ''), 'http://', ''), 'www.', '') LIKE :like_domain
        ORDER BY id DESC
        
    """), {
        "domain": domain,
        "like_domain": like_domain,
    }).mappings().first()

    if profile:
        # 说明已经 AI 富化，但可能还没有 trade_customers 记录；先正式入客户池，再背调
        build_result = build_customer_from_company(
            db=db,
            company_profile_id=int(profile["id"]),
        )

        # 尝试从 build_result 取 customer_id；不稳定就从库里反查
        customer_id = None
        if isinstance(build_result, dict):
            customer_id = (
                build_result.get("customer_id")
                or build_result.get("id")
            )

            data = build_result.get("data")
            if not customer_id and isinstance(data, dict):
                customer_id = data.get("id") or data.get("customer_id")

        if not customer_id:
            row = db.execute(text("""
                SELECT TOP 1 id
                FROM trade_customers
                WHERE company_profile_id=:company_profile_id
                ORDER BY id DESC
                
            """), {"company_profile_id": int(profile["id"])}).mappings().first()

            customer_id = row["id"] if row else None

        if not customer_id:
            raise ValueError(f"company_profile found but customer build failed: profile_id={profile['id']}")

        result = run_company_intelligence_for_customer_after_enrich(
            db,
            customer_id=int(customer_id),
            include_customs=include_customs,
        )
        result["resolve_mode"] = "company_profile_found_then_build_customer"
        result["input_website"] = raw_website
        result["company_profile_id"] = int(profile["id"])
        return result

    # 3. 都没有：不直接查广告，避免绕过 AI 富化逻辑
    return {
        "success": False,
        "status": "needs_enrich",
        "input_website": raw_website,
        "domain": domain,
        "message": "该网站还没有经过 AI 富化并入库。请先让发现链路解析官网、AI 富化 company_profile，再执行广告背调。",
    }

# ===== WEBSITE_TO_ENRICHED_CUSTOMER_INTELLIGENCE_V1 END =====


# ===== COMPANY_INTELLIGENCE_SUMMARY_API_V1 START =====

def _ci_safe_json(value):
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    try:
        return json.loads(value)
    except Exception:
        return {}


def _ci_safe_json_list(value):
    if not value:
        return []
    if isinstance(value, list):
        return value
    try:
        data = json.loads(value)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def normalize_business_listing_for_display(listing_info: dict[str, Any]) -> dict[str, Any]:
    """
    修正 DataForSEO Business Listings 返回包装层导致的误判：
    有些返回是 [{total_count:0,count:0,items:null}]，这不应该算 has_listing=true。
    """
    if not listing_info:
        return {
            "has_listing": False,
            "listing_count": 0,
            "items": [],
        }

    raw_items = listing_info.get("items") or []
    final_items = []

    for item in raw_items:
        if not isinstance(item, dict):
            continue

        nested = item.get("items")
        if isinstance(nested, list):
            for n in nested:
                if isinstance(n, dict):
                    final_items.append(n)
        elif item.get("title") or item.get("domain") or item.get("phone") or item.get("address"):
            final_items.append(item)

    return {
        "has_listing": len(final_items) > 0,
        "listing_count": len(final_items),
        "items": final_items[:10],
        "raw_status": (listing_info.get("raw") or {}).get("status_code") if isinstance(listing_info.get("raw"), dict) else None,
        "raw_cost": (listing_info.get("raw") or {}).get("cost") if isinstance(listing_info.get("raw"), dict) else None,
    }


def get_company_intelligence_summary_by_website(db: Session, website: str) -> dict[str, Any] | None:
    domain = normalize_domain(website)

    row = db.execute(text("""
        SELECT TOP 1 *
        FROM company_intelligence_reports
        WHERE domain=:domain
           OR REPLACE(REPLACE(REPLACE(website, 'https://', ''), 'http://', ''), 'www.', '') LIKE :like_domain
           OR REPLACE(REPLACE(REPLACE(candidate_url, 'https://', ''), 'http://', ''), 'www.', '') LIKE :like_domain
        ORDER BY updated_at DESC, id DESC
        
    """), {
        "domain": domain,
        "like_domain": f"%{domain}%",
    }).mappings().first()

    if not row:
        return None

    row = dict(row)

    website_info = _ci_safe_json(row.get("website_info_json"))
    sem_info = _ci_safe_json(row.get("sem_info_json"))
    listing_info = _ci_safe_json(row.get("business_listing_json"))
    customs_info = _ci_safe_json(row.get("customs_info_json"))
    advertisers = _ci_safe_json_list(row.get("google_ads_advertisers"))
    creatives = _ci_safe_json_list(row.get("google_ads_creatives"))

    listing = normalize_business_listing_for_display(listing_info)

    ads_count = int(row.get("google_ads_count") or 0)
    ads_strength = row.get("ads_strength") or "无广告信号"

    if ads_count >= 30:
        priority = "高优先级"
    elif ads_count >= 15:
        priority = "高优先级"
    elif ads_count >= 5:
        priority = "重点跟进"
    elif ads_count >= 1:
        priority = "观察触达"
    else:
        priority = "低成本触达"

    return {
        "report": {
            "id": row.get("id"),
            "report_status": row.get("report_status"),
            "customer_id": row.get("customer_id"),
            "company_profile_id": row.get("company_profile_id"),
            "domain": row.get("domain"),
            "website": row.get("website"),
            "source_engine": row.get("source_engine"),
            "updated_at": row.get("updated_at").isoformat() if row.get("updated_at") else None,
        },
        "company": {
            "company_name": row.get("company_name"),
            "domain": row.get("domain"),
            "website": row.get("website"),
            "site_type": row.get("site_type"),
            "is_official_site": bool(row.get("is_official_site")),
        },
        "ads": {
            "found": bool(row.get("google_ads_found")),
            "count": ads_count,
            "strength": ads_strength,
            "priority": priority,
            "lead_level": row.get("lead_level"),
            "advertiser_count": int(row.get("google_ads_advertiser_count") or 0),
            "verified_sample_count": int(row.get("google_ads_verified_count") or 0),
            "first_shown": row.get("google_ads_first_shown"),
            "last_shown": row.get("google_ads_last_shown"),
            "advertisers": advertisers,
            "creatives": creatives[:10],
        },
        "website_evidence": {
            "title": website_info.get("title"),
            "meta_description": website_info.get("meta_description"),
            "final_url": website_info.get("final_url"),
            "status_code": website_info.get("status_code"),
            "emails": website_info.get("emails") or [],
            "whatsapp_hits": website_info.get("whatsapp_hits") or [],
            "has_form": website_info.get("has_form"),
            "has_whatsapp": website_info.get("has_whatsapp"),
            "signals": website_info.get("signals") or [],
        },
        "business_entity": {
            "has_listing": listing["has_listing"],
            "listing_count": listing["listing_count"],
            "items": listing["items"],
            "raw_status": listing["raw_status"],
            "raw_cost": listing["raw_cost"],
        },
        "customs": {
            "enabled": bool(customs_info.get("enabled")),
            "success": bool(customs_info.get("success")),
            "message": customs_info.get("message"),
        },
        "score": {
            "total": int(row.get("intelligence_score") or 0),
            "website_score": int(row.get("website_score") or 0),
            "sem_score": int(row.get("sem_score") or 0),
            "entity_score": int(row.get("entity_score") or 0),
            "customs_score": int(row.get("customs_score") or 0),
        },
        "sales": {
            "sales_angle": row.get("sales_angle"),
            "pain_points": row.get("pain_points"),
            "next_action": row.get("next_action"),
            "summary": row.get("sem_summary"),
        },
    }

# ===== COMPANY_INTELLIGENCE_SUMMARY_API_V1 END =====


# ===== CUSTOMER_ID_INTELLIGENCE_SUMMARY_V1 START =====

def get_company_intelligence_summary_by_customer_id(db: Session, customer_id: int) -> dict[str, Any] | None:
    row = db.execute(text("""
        SELECT TOP 1 *
        FROM company_intelligence_reports
        WHERE customer_id=:customer_id
        ORDER BY updated_at DESC, id DESC
        
    """), {"customer_id": customer_id}).mappings().first()

    if not row:
        return None

    row = dict(row)

    website_info = _ci_safe_json(row.get("website_info_json"))
    listing_info = _ci_safe_json(row.get("business_listing_json"))
    customs_info = _ci_safe_json(row.get("customs_info_json"))
    advertisers = _ci_safe_json_list(row.get("google_ads_advertisers"))
    creatives = _ci_safe_json_list(row.get("google_ads_creatives"))

    listing = normalize_business_listing_for_display(listing_info)

    ads_count = int(row.get("google_ads_count") or 0)
    ads_strength = row.get("ads_strength") or "无广告信号"

    if ads_count >= 15:
        priority = "高优先级"
    elif ads_count >= 5:
        priority = "重点跟进"
    elif ads_count >= 1:
        priority = "观察触达"
    else:
        priority = "低成本触达"

    return {
        "match_mode": "customer_id",
        "report": {
            "id": row.get("id"),
            "report_status": row.get("report_status"),
            "customer_id": row.get("customer_id"),
            "company_profile_id": row.get("company_profile_id"),
            "domain": row.get("domain"),
            "website": row.get("website"),
            "source_engine": row.get("source_engine"),
            "updated_at": row.get("updated_at").isoformat() if row.get("updated_at") else None,
        },
        "company": {
            "company_name": row.get("company_name"),
            "domain": row.get("domain"),
            "website": row.get("website"),
            "site_type": row.get("site_type"),
            "is_official_site": bool(row.get("is_official_site")),
        },
        "ads": {
            "found": bool(row.get("google_ads_found")),
            "count": ads_count,
            "strength": ads_strength,
            "priority": priority,
            "lead_level": row.get("lead_level"),
            "advertiser_count": int(row.get("google_ads_advertiser_count") or 0),
            "verified_sample_count": int(row.get("google_ads_verified_count") or 0),
            "first_shown": row.get("google_ads_first_shown"),
            "last_shown": row.get("google_ads_last_shown"),
            "advertisers": advertisers,
            "creatives": creatives[:10],
        },
        "website_evidence": {
            "title": website_info.get("title"),
            "meta_description": website_info.get("meta_description"),
            "final_url": website_info.get("final_url"),
            "status_code": website_info.get("status_code"),
            "emails": website_info.get("emails") or [],
            "whatsapp_hits": website_info.get("whatsapp_hits") or [],
            "has_form": website_info.get("has_form"),
            "has_whatsapp": website_info.get("has_whatsapp"),
            "signals": website_info.get("signals") or [],
        },
        "business_entity": {
            "has_listing": listing["has_listing"],
            "listing_count": listing["listing_count"],
            "items": listing["items"],
            "raw_status": listing["raw_status"],
            "raw_cost": listing["raw_cost"],
        },
        "customs": {
            "enabled": bool(customs_info.get("enabled")),
            "success": bool(customs_info.get("success")),
            "message": customs_info.get("message"),
        },
        "score": {
            "total": int(row.get("intelligence_score") or 0),
            "website_score": int(row.get("website_score") or 0),
            "sem_score": int(row.get("sem_score") or 0),
            "entity_score": int(row.get("entity_score") or 0),
            "customs_score": int(row.get("customs_score") or 0),
        },
        "sales": {
            "sales_angle": row.get("sales_angle"),
            "pain_points": row.get("pain_points"),
            "next_action": row.get("next_action"),
            "summary": row.get("sem_summary"),
        },
    }

# ===== CUSTOMER_ID_INTELLIGENCE_SUMMARY_V1 END =====
