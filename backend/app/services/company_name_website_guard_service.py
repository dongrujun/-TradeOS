from __future__ import annotations

import re
import ssl
import socket
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.company_name_guard_service import (
    clean_spaces,
    strip_page_prefix,
    split_title_candidates,
    score_company_name,
)


STRICT_LEGAL_SIGNALS = [
    "co., ltd", "co ltd", "co.,ltd", "co., limited", "company limited",
    "ltd", "limited", "corporation", "corp", "inc", "llc"
]

PAGE_WORDS = {
    "contact", "contact us", "about", "about us", "home", "products",
    "product", "news", "blog", "catalog", "company profile", "profile"
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
}


def normalize_url(value: str | None) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("//"):
        value = "https:" + value
    if not value.startswith("http://") and not value.startswith("https://"):
        value = "https://" + value
    return value


def root_domain(value: str | None) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        value = urlparse(value).netloc.lower()
    value = value.split("/")[0].split(":")[0]
    if value.startswith("www."):
        value = value[4:]
    return value


def has_strict_legal_signal(value: str) -> bool:
    low = (value or "").lower()
    return any(x in low for x in STRICT_LEGAL_SIGNALS)


def bad_page_name(value: str) -> bool:
    low = clean_spaces(value).lower()
    return (not low) or low in PAGE_WORDS or len(low) <= 2


def looks_like_noise(value: str) -> bool:
    text = clean_spaces(value)
    low = text.lower()

    if not text:
        return True

    if len(text) > 120:
        return True

    noise_phrases = [
        "welcome to", "products include", "our products", "main products",
        "specialized in", "we are", "leading manufacturer of",
        "corrosion resistance", "long-term durability", "high-end appearance"
    ]

    return any(x in low for x in noise_phrases)


class WebsiteCompanyNameParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_title = False
        self.in_h1 = False
        self.in_h2 = False
        self.in_footer = False
        self.skip = False

        self.title_parts = []
        self.h1_parts = []
        self.h2_parts = []
        self.footer_parts = []
        self.body_parts = []
        self.meta = []
        self.logo_alts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attr = {k.lower(): (v or "") for k, v in attrs}

        if tag in {"script", "style", "noscript"}:
            self.skip = True

        if tag == "title":
            self.in_title = True

        if tag == "h1":
            self.in_h1 = True

        if tag == "h2":
            self.in_h2 = True

        if tag == "footer":
            self.in_footer = True

        if tag == "meta":
            key = (attr.get("name") or attr.get("property") or "").lower()
            content = attr.get("content") or ""

            if key in {
                "description", "keywords", "og:title", "og:site_name",
                "twitter:title", "twitter:description"
            }:
                self.meta.append((key, clean_spaces(content)))

        if tag == "img":
            alt = clean_spaces(attr.get("alt") or "")
            src = (attr.get("src") or "").lower()
            cls = (attr.get("class") or "").lower()

            if alt and ("logo" in src or "logo" in cls or has_strict_legal_signal(alt)):
                self.logo_alts.append(alt)

    def handle_endtag(self, tag):
        tag = tag.lower()

        if tag in {"script", "style", "noscript"}:
            self.skip = False

        if tag == "title":
            self.in_title = False

        if tag == "h1":
            self.in_h1 = False

        if tag == "h2":
            self.in_h2 = False

        if tag == "footer":
            self.in_footer = False

    def handle_data(self, data):
        if self.skip:
            return

        text = clean_spaces(data)
        if not text:
            return

        if self.in_title:
            self.title_parts.append(text)

        if self.in_h1:
            self.h1_parts.append(text)

        if self.in_h2:
            self.h2_parts.append(text)

        if self.in_footer:
            self.footer_parts.append(text)

        if len(self.body_parts) < 1200:
            self.body_parts.append(text)


def fetch_html(url: str, timeout: int = 12) -> tuple[str, str]:
    url = normalize_url(url)

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    req = Request(url, headers=HEADERS)

    try:
        with urlopen(req, timeout=timeout, context=ctx) as resp:
            final_url = resp.geturl()
            raw = resp.read(600000)
            html = raw.decode("utf-8", errors="ignore")
            return final_url, html
    except Exception as e:
        return url, ""


LEGAL_NAME_PATTERN = re.compile(
    r"""
    ([A-Z][A-Za-z0-9&.,'\-()\s]{2,90}?
    (?:
        Co\.?\s*,?\s*Ltd\.?
        |Co\.?\s*Ltd\.?
        |Co\.?\s*,?\s*Limited
        |Company\s+Limited
        |Ltd\.?
        |Limited
        |Corporation
        |Corp\.?
        |Inc\.?
        |LLC
    ))
    """,
    re.I | re.X,
)


def extract_legal_name_candidates(text: str, source: str) -> list[dict[str, Any]]:
    result = []
    text = clean_spaces(text)

    for m in LEGAL_NAME_PATTERN.finditer(text):
        name = clean_spaces(m.group(1))
        name = strip_page_prefix(name)

        if looks_like_noise(name):
            continue

        if not has_strict_legal_signal(name):
            continue

        result.append({
            "source": source,
            "name": name,
            "evidence": text[:220],
        })

    return result


def score_website_candidate(name: str, source: str, domain: str) -> tuple[int, list[str]]:
    name = strip_page_prefix(clean_spaces(name))
    notes = []

    if bad_page_name(name) or looks_like_noise(name):
        return 0, ["bad_or_noise_name"]

    base_score, base_notes = score_company_name(name)
    notes.extend(base_notes)

    if has_strict_legal_signal(name):
        base_score += 25
        notes.append("strict_legal_signal")

    if source.startswith("website.regex"):
        base_score += 15
        notes.append("from_website_legal_pattern")

    if source in {"website.title", "website.og_site_name", "website.logo_alt"}:
        base_score += 6
        notes.append("from_high_value_html_field")

    d = root_domain(domain)
    domain_token = d.split(".")[0] if d else ""
    if domain_token and domain_token.replace("-", "")[:5] in name.lower().replace("-", "").replace(" ", ""):
        base_score += 5
        notes.append("domain_token_match")

    base_score = max(0, min(100, base_score))
    return base_score, notes


def extract_company_name_from_website(url: str, domain: str = "") -> dict[str, Any]:
    final_url, html = fetch_html(url)

    if not html:
        return {
            "success": False,
            "final_url": final_url,
            "best_name": "",
            "confidence": 0,
            "status": "needs_manual_review",
            "source": "",
            "evidence": "",
            "candidates": [],
            "notes": "homepage_fetch_failed",
        }

    parser = WebsiteCompanyNameParser()
    try:
        parser.feed(html)
    except Exception:
        pass

    title = clean_spaces(" ".join(parser.title_parts))
    h1 = clean_spaces(" ".join(parser.h1_parts[:3]))
    h2 = clean_spaces(" ".join(parser.h2_parts[:5]))
    footer = clean_spaces(" ".join(parser.footer_parts[:80]))
    body = clean_spaces(" ".join(parser.body_parts[:1000]))

    candidates = []

    for key, content in parser.meta:
        if content:
            source = "website." + key.replace(":", "_")
            for item in split_title_candidates(content):
                candidates.append({
                    "source": source,
                    "name": item,
                    "evidence": content[:220],
                })

    if title:
        for item in split_title_candidates(title):
            candidates.append({
                "source": "website.title",
                "name": item,
                "evidence": title[:220],
            })

    if h1:
        for item in split_title_candidates(h1):
            candidates.append({
                "source": "website.h1",
                "name": item,
                "evidence": h1[:220],
            })

    if h2:
        for item in split_title_candidates(h2):
            candidates.append({
                "source": "website.h2",
                "name": item,
                "evidence": h2[:220],
            })

    for alt in parser.logo_alts[:10]:
        candidates.append({
            "source": "website.logo_alt",
            "name": alt,
            "evidence": alt[:220],
        })

    # 正文 / footer 中提取法律公司名，这是最重要的官网证据
    for source, text in [
        ("website.regex_title", title),
        ("website.regex_meta", " ".join([x[1] for x in parser.meta])),
        ("website.regex_h1h2", h1 + " " + h2),
        ("website.regex_footer", footer),
        ("website.regex_body", body[:50000]),
    ]:
        candidates.extend(extract_legal_name_candidates(text, source))

    scored = []

    for c in candidates:
        name = strip_page_prefix(clean_spaces(c.get("name") or ""))

        # 标题切分后再二次评分
        for part in split_title_candidates(name):
            part = strip_page_prefix(part)

            score, notes = score_website_candidate(part, c["source"], domain or final_url)

            if score <= 0:
                continue

            scored.append({
                "name": part,
                "source": c["source"],
                "score": score,
                "notes": notes,
                "evidence": c.get("evidence") or "",
            })

    # 去重，保留最高分
    dedup = {}
    for item in scored:
        key = item["name"].lower().strip()
        if key not in dedup or item["score"] > dedup[key]["score"]:
            dedup[key] = item

    scored = sorted(dedup.values(), key=lambda x: x["score"], reverse=True)

    if not scored:
        return {
            "success": True,
            "final_url": final_url,
            "best_name": "",
            "confidence": 0,
            "status": "needs_manual_review",
            "source": "",
            "evidence": "",
            "candidates": [],
            "notes": "no_usable_website_company_name",
        }

    best = scored[0]

    # 海关查询必须更严格：必须有 Co., Ltd / Limited / Inc 等法律信号
    if best["score"] >= 85 and has_strict_legal_signal(best["name"]):
        status = "customs_ready"
    elif best["score"] >= 65:
        status = "usable_but_review"
    else:
        status = "needs_manual_review"

    return {
        "success": True,
        "final_url": final_url,
        "best_name": best["name"],
        "confidence": best["score"],
        "status": status,
        "source": best["source"],
        "evidence": best.get("evidence") or "",
        "candidates": scored[:10],
        "notes": ",".join(best.get("notes") or []),
    }


def apply_website_company_name_guard_for_customer(
    db: Session,
    customer_id: int,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1
            c.id,
            c.company_name,
            c.company_name_normalized,
            c.customs_query_name,
            c.company_name_confidence,
            c.company_name_guard_status,
            c.website,
            c.domain,
            c.root_domain,
            c.source_page_url,
            cp.company_name AS profile_company_name,
            cp.official_site_url AS profile_official_site_url,
            cp.domain AS profile_domain
        FROM trade_customers c
        LEFT JOIN trade_company_profiles cp ON cp.id = c.company_profile_id
        WHERE c.id=:id
        
    """), {"id": customer_id}).mappings().first()

    if not row:
        raise ValueError(f"customer not found: {customer_id}")

    row = dict(row)

    current_status = row.get("company_name_guard_status") or ""
    current_conf = int(row.get("company_name_confidence") or 0)
    current_customs = row.get("customs_query_name") or ""

    # 默认不覆盖已高置信 customs_ready，除非 force=True
    if (
        not force
        and current_status == "customs_ready"
        and current_customs
        and current_conf >= 85
    ):
        return {
            "customer_id": customer_id,
            "skipped": True,
            "reason": "already_customs_ready",
            "customs_query_name": current_customs,
            "confidence": current_conf,
            "status": current_status,
        }

    website = (
        row.get("website")
        or row.get("profile_official_site_url")
        or row.get("source_page_url")
        or row.get("domain")
        or row.get("profile_domain")
    )

    domain = row.get("root_domain") or row.get("domain") or row.get("profile_domain") or website

    website_result = extract_company_name_from_website(website, domain)

    best_name = website_result.get("best_name") or ""
    status = website_result.get("status") or "needs_manual_review"
    confidence = int(website_result.get("confidence") or 0)

    # 如果官网没有找到严格公司名，不瞎补；保留原状但标记需要复核
    if not best_name:
        update = {
            "company_name_raw": row.get("company_name") or "",
            "company_name_normalized": row.get("company_name_normalized") or row.get("company_name") or "",
            "customs_query_name": current_customs if current_status == "customs_ready" else "",
            "company_name_confidence": max(current_conf, confidence),
            "company_name_source": "website.no_evidence",
            "company_name_guard_status": current_status if current_status == "customs_ready" else "needs_manual_review",
            "company_name_guard_notes": website_result.get("notes") or "website_no_company_name_evidence",
        }
    else:
        update = {
            "company_name_raw": row.get("company_name") or "",
            "company_name_normalized": best_name,
            "customs_query_name": best_name if status in {"customs_ready", "usable_but_review"} else "",
            "company_name_confidence": confidence,
            "company_name_source": website_result.get("source") or "website",
            "company_name_guard_status": status,
            "company_name_guard_notes": (
                f"{website_result.get('notes') or ''}; "
                f"evidence={website_result.get('evidence') or ''}"
            )[:1800],
        }

    result = {
        "customer_id": customer_id,
        "website": website,
        "domain": domain,
        "current_name": row.get("company_name"),
        "current_customs_query_name": current_customs,
        "website_result": website_result,
        "update": update,
        "dry_run": dry_run,
    }

    if dry_run:
        return result

    db.execute(text("""
        UPDATE trade_customers
        SET company_name_raw = COALESCE(NULLIF(company_name_raw, ''), :company_name_raw),
            company_name_normalized = :company_name_normalized,
            customs_query_name = :customs_query_name,
            company_name_confidence = :company_name_confidence,
            company_name_source = :company_name_source,
            company_name_guard_status = :company_name_guard_status,
            company_name_guard_notes = :company_name_guard_notes,
            updated_at = GETDATE()
        WHERE id=:id
    """), {
        "id": customer_id,
        **update,
    })
    db.commit()

    return result


# ===== STRICT_CUSTOMS_NAME_OVERRIDE_V2 START =====
# 说明：
# 重新定义同名函数，覆盖上方旧版本。
# 只允许写入明确法律公司名；SEO标题、产品标题、电话、平台尾巴全部拒绝。

_STRICT_PLATFORM_DOMAINS = [
    "all.biz", "bizearch.com", "chinagoods.com", "imexbb.com",
    "tradekorea.com", "tradekey.com", "made-in-china.com",
    "alibaba.com", "globalsources.com"
]

_STRICT_LEGAL_RE = re.compile(
    r"(co\.?\s*,?\s*ltd\.?|co\.?\s*ltd\.?|co\.?\s*,?\s*limited|company\s+limited|ltd\.?|limited|corp\.?|corporation|inc\.?|llc)",
    re.I
)

_STRICT_LEGAL_NAME_RE = re.compile(
    r"([A-Z][A-Za-z0-9&().,'\-/\s]{1,90}?\b(?:Co\.?\s*,?\s*Ltd\.?|Co\.?\s*Ltd\.?|Co\.?\s*,?\s*Limited|Company\s+Limited|Ltd\.?|Limited|Corporation|Corp\.?|Inc\.?|LLC))",
    re.I
)

_STRICT_BAD_PHRASES = [
    "manufacturer", "supplier", "factory", "professional", "high quality",
    "products", "product", "gate valve", "ball valve", "check valve",
    "globe valve", "industrial valve", "auto parts", "home,", "contact",
    "about us", "china stainless", "trusted", "is situated", "your professional",
    "quality auto parts", "premium automotive", "wire cloth", "beautiful gold coast",
    "price inc", "delivering roll goods", "room ", "email", "tel:"
]


def _strict_norm_domain(v: str | None) -> str:
    v = (v or "").strip().lower()
    v = v.replace("https://", "").replace("http://", "")
    v = v.split("/")[0].split(":")[0]
    if v.startswith("www."):
        v = v[4:]
    return v


def _strict_is_platform_domain(domain: str | None) -> bool:
    d = _strict_norm_domain(domain)
    return any(d == bad or d.endswith("." + bad) for bad in _STRICT_PLATFORM_DOMAINS)


def _strict_clean_name(v: str | None) -> str:
    v = (v or "").strip()
    v = re.sub(r"\s+", " ", v)
    v = re.sub(r"^[a-zA-Z\s]+--\s*", "", v)
    v = re.sub(r"^(home|contact|about)\s*[,:\-|]\s*", "", v, flags=re.I)
    v = re.sub(r"\s*\+?\d[\d\s().-]{5,}.*$", "", v)
    v = re.sub(r"\s+-\s*China\s*$", "", v, flags=re.I)
    v = re.sub(r",\s*China,\s*ALL\.BIZ.*$", "", v, flags=re.I)
    v = re.sub(r"\s*\(\d+\s*stores?\).*$", "", v, flags=re.I)
    v = v.strip(" -_|,.;:/\\")
    return v


def _strict_is_safe_company_name(name: str | None, domain: str | None = "") -> bool:
    name = _strict_clean_name(name)
    low = name.lower()

    if not name:
        return False
    if len(name) > 90:
        return False
    if not _STRICT_LEGAL_RE.search(name):
        return False
    if "|" in name or "--" in name:
        return False
    if re.search(r"\+?\d[\d\s().-]{5,}", name):
        return False
    if "www." in low or "http" in low or "@" in low:
        return False
    if _strict_is_platform_domain(domain):
        return False
    if len(name.split()) > 10:
        return False

    if any(x in low for x in _STRICT_BAD_PHRASES):
        if "manufacturing co" not in low:
            return False

    return True


def _strict_extract_safe_legal_name(text: str | None, domain: str | None = "") -> str:
    text = _strict_clean_name(text)
    candidates = []

    for m in _STRICT_LEGAL_NAME_RE.finditer(text):
        candidates.append(_strict_clean_name(m.group(1)))

    for part in re.split(r"\||--| - |_", text):
        part = _strict_clean_name(part)
        if part:
            candidates.append(part)

    seen = set()
    for c in candidates:
        k = c.lower()
        if k in seen:
            continue
        seen.add(k)
        if _strict_is_safe_company_name(c, domain):
            return c

    return ""


def apply_website_company_name_guard_for_customer(
    db: Session,
    customer_id: int,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1
            c.id,
            c.company_name,
            c.company_name_normalized,
            c.customs_query_name,
            c.company_name_confidence,
            c.company_name_guard_status,
            c.website,
            c.domain,
            c.root_domain,
            c.source_page_url,
            cp.company_name AS profile_company_name,
            cp.official_site_url AS profile_official_site_url,
            cp.domain AS profile_domain
        FROM trade_customers c
        LEFT JOIN trade_company_profiles cp ON cp.id = c.company_profile_id
        WHERE c.id=:id
        
    """), {"id": customer_id}).mappings().first()

    if not row:
        raise ValueError(f"customer not found: {customer_id}")

    row = dict(row)

    current_status = row.get("company_name_guard_status") or ""
    current_conf = int(row.get("company_name_confidence") or 0)
    current_customs = row.get("customs_query_name") or ""

    domain = (
        row.get("root_domain")
        or row.get("domain")
        or row.get("profile_domain")
        or row.get("website")
        or row.get("profile_official_site_url")
    )

    if (
        not force
        and current_status == "customs_ready"
        and _strict_is_safe_company_name(current_customs, domain)
        and current_conf >= 85
    ):
        return {
            "customer_id": customer_id,
            "skipped": True,
            "reason": "already_safe_customs_ready",
            "customs_query_name": current_customs,
            "confidence": current_conf,
            "status": current_status,
        }

    website = (
        row.get("website")
        or row.get("profile_official_site_url")
        or row.get("source_page_url")
        or row.get("domain")
        or row.get("profile_domain")
    )

    website_result = extract_company_name_from_website(website, domain)
    best_name = website_result.get("best_name") or ""

    final_name = ""

    # 1. 原始 company_name 如果本身是严格法律公司名，优先用原始字段
    if _strict_is_safe_company_name(row.get("company_name"), domain):
        final_name = _strict_clean_name(row.get("company_name"))

    # 2. 官网 best_name 中抽取严格公司名
    if not final_name:
        final_name = _strict_extract_safe_legal_name(best_name, domain)

    # 3. 官网 top candidates 中继续找
    if not final_name:
        for c in website_result.get("candidates") or []:
            final_name = _strict_extract_safe_legal_name(c.get("name"), domain)
            if final_name:
                break

    if final_name:
        update = {
            "company_name_raw": row.get("company_name") or "",
            "company_name_normalized": final_name,
            "customs_query_name": final_name,
            "company_name_confidence": 100,
            "company_name_source": "website.strict_or_original",
            "company_name_guard_status": "customs_ready",
            "company_name_guard_notes": (
                f"strict_customs_name; website_source={website_result.get('source') or ''}; "
                f"evidence={website_result.get('evidence') or ''}"
            )[:1800],
        }
    else:
        update = {
            "company_name_raw": row.get("company_name") or "",
            "company_name_normalized": row.get("company_name") or "",
            "customs_query_name": "",
            "company_name_confidence": 0,
            "company_name_source": "website.strict_no_safe_legal_name",
            "company_name_guard_status": "needs_manual_review",
            "company_name_guard_notes": (
                f"strict_rejected; candidate={best_name}; "
                f"website_source={website_result.get('source') or ''}; "
                f"evidence={website_result.get('evidence') or ''}"
            )[:1800],
        }

    result = {
        "customer_id": customer_id,
        "website": website,
        "domain": domain,
        "current_name": row.get("company_name"),
        "current_customs_query_name": current_customs,
        "website_result": website_result,
        "update": update,
        "dry_run": dry_run,
    }

    if dry_run:
        return result

    db.execute(text("""
        UPDATE trade_customers
        SET company_name_raw = COALESCE(NULLIF(company_name_raw, ''), :company_name_raw),
            company_name_normalized = :company_name_normalized,
            customs_query_name = :customs_query_name,
            company_name_confidence = :company_name_confidence,
            company_name_source = :company_name_source,
            company_name_guard_status = :company_name_guard_status,
            company_name_guard_notes = :company_name_guard_notes,
            updated_at = GETDATE()
        WHERE id=:id
    """), {
        "id": customer_id,
        **update,
    })
    db.commit()

    return result

# ===== STRICT_CUSTOMS_NAME_OVERRIDE_V2 END =====


# ===== ULTRA_STRICT_CUSTOMS_NAME_OVERRIDE_V3 START =====
# 目标：
# - 海关查询名只允许“真实法律公司名”
# - 禁止把 SEO 标题 / 产品名 / 价格句子 / Inc 片段写入 customs_query_name
# - 优先保留原始 company_name 中已经可靠的法律公司名

_ULTRA_PLATFORM_DOMAINS = [
    "all.biz", "bizearch.com", "chinagoods.com", "imexbb.com",
    "tradekorea.com", "tradekey.com", "made-in-china.com",
    "alibaba.com", "globalsources.com", "elementor.cloud"
]

# 海关查询名主后缀：以中国/外贸企业常见法律名为主
_ULTRA_STRONG_LEGAL_RE = re.compile(
    r"(co\.?\s*,?\s*ltd\.?|co\.?\s*ltd\.?|co\.?\s*,?\s*limited|company\s+limited|corp\.?\s*ltd\.?|corporation|ltd\.?|limited)",
    re.I
)

# 注意：这里故意不把 Inc / LLC 作为普通正文提取条件，避免 not inc / price inc / Inconel 误抓
_ULTRA_LEGAL_NAME_RE = re.compile(
    r"([A-Z][A-Za-z0-9&().,'\-/\s]{1,90}?\b(?:Co\.?\s*,?\s*Ltd\.?|Co\.?\s*Ltd\.?|Co\.?\s*,?\s*Limited|Company\s+Limited|Corp\.?\s*Ltd\.?|Corporation|Ltd\.?|Limited))",
    re.I
)

_ULTRA_REJECT_PHRASES = [
    "manufacturer", "supplier", "factory", "professional", "high quality",
    "products", "product", "gate valve", "ball valve", "check valve",
    "globe valve", "industrial valve", "auto parts", "home,", "contact",
    "about us", "china stainless", "trusted", "is situated", "your professional",
    "quality auto parts", "premium automotive", "wire cloth", "beautiful gold coast",
    "price", "cost", "vessel", "not inc", "include", "until the vessel",
    "delivering roll goods", "room ", "email", "tel:", "whatsapp",
    "all.biz", "store", "stores", "category product"
]

_ULTRA_ALLOWED_WITH_MANUFACTURING = [
    "manufacturing co", "manufacturer co", "factory co"
]


def _ultra_norm_domain(v: str | None) -> str:
    v = (v or "").strip().lower()
    v = v.replace("https://", "").replace("http://", "")
    v = v.split("/")[0].split(":")[0]
    if v.startswith("www."):
        v = v[4:]
    return v


def _ultra_is_platform_domain(domain: str | None) -> bool:
    d = _ultra_norm_domain(domain)
    return any(d == bad or d.endswith("." + bad) for bad in _ULTRA_PLATFORM_DOMAINS)


def _ultra_clean_name(v: str | None) -> str:
    v = (v or "").strip()
    v = re.sub(r"\s+", " ", v)

    # 去掉 SEO 前缀
    v = re.sub(r"^[a-zA-Z\s]+--\s*", "", v)
    v = re.sub(r"^(home|contact|about|company profile)\s*[,:\-|]\s*", "", v, flags=re.I)

    # 去掉电话、邮箱、平台尾巴
    v = re.sub(r"\s*\+?\d[\d\s().-]{5,}.*$", "", v)
    v = re.sub(r"\s+-\s*China\s*$", "", v, flags=re.I)
    v = re.sub(r",\s*China,\s*ALL\.BIZ.*$", "", v, flags=re.I)
    v = re.sub(r"\s*\(\d+\s*stores?\).*$", "", v, flags=re.I)

    # 去掉明显乱码括号
    v = re.sub(r"\([^A-Za-z0-9]{2,}.*?\)", "", v)

    # 标准化 Co,Ltd 写法
    v = re.sub(r"\bCo\s*,\s*Ltd\b", "Co., Ltd", v, flags=re.I)
    v = re.sub(r"\bCo\s*\.\s*,\s*Ltd\b", "Co., Ltd", v, flags=re.I)
    v = re.sub(r"\bCO\s*,\s*LTD\b", "CO., LTD", v, flags=re.I)

    v = v.strip(" -_|,.;:/\\")
    return v


def _ultra_has_strong_legal(v: str | None) -> bool:
    return bool(_ULTRA_STRONG_LEGAL_RE.search(v or ""))


def _ultra_is_safe_company_name(name: str | None, domain: str | None = "") -> bool:
    name = _ultra_clean_name(name)
    low = name.lower()

    if not name:
        return False

    if _ultra_is_platform_domain(domain):
        return False

    if len(name) < 5 or len(name) > 90:
        return False

    if not _ultra_has_strong_legal(name):
        return False

    if "|" in name or "--" in name or "http" in low or "www." in low or "@" in low:
        return False

    if re.search(r"\+?\d[\d\s().-]{5,}", name):
        return False

    if len(name.split()) > 10:
        return False

    # 小写句子片段直接拒绝
    if name[:1].islower():
        return False

    # Inc/LLC 片段不作为安全名
    if re.search(r"\binc\.?$|\bllc\.?$", low) and not re.search(r"\bco\.?\s*,?\s*ltd\b|\bltd\b|\blimited\b", low):
        return False

    # SEO/产品标题拒绝；Manufacturing Co., Ltd 这种保留
    if any(x in low for x in _ULTRA_REJECT_PHRASES):
        if not any(ok in low for ok in _ULTRA_ALLOWED_WITH_MANUFACTURING):
            return False

    return True


def _ultra_extract_safe_name(text: str | None, domain: str | None = "") -> str:
    text = _ultra_clean_name(text)
    candidates = []

    for m in _ULTRA_LEGAL_NAME_RE.finditer(text):
        candidates.append(_ultra_clean_name(m.group(1)))

    for part in re.split(r"\||--| - |_", text):
        part = _ultra_clean_name(part)
        if part:
            candidates.append(part)

    seen = set()
    for c in candidates:
        k = c.lower()
        if k in seen:
            continue
        seen.add(k)
        if _ultra_is_safe_company_name(c, domain):
            return c

    return ""


def apply_website_company_name_guard_for_customer(
    db: Session,
    customer_id: int,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1
            c.id,
            c.company_name,
            c.company_name_normalized,
            c.customs_query_name,
            c.company_name_confidence,
            c.company_name_guard_status,
            c.website,
            c.domain,
            c.root_domain,
            c.source_page_url,
            cp.company_name AS profile_company_name,
            cp.official_site_url AS profile_official_site_url,
            cp.domain AS profile_domain
        FROM trade_customers c
        LEFT JOIN trade_company_profiles cp ON cp.id = c.company_profile_id
        WHERE c.id=:id
        
    """), {"id": customer_id}).mappings().first()

    if not row:
        raise ValueError(f"customer not found: {customer_id}")

    row = dict(row)

    domain = (
        row.get("root_domain")
        or row.get("domain")
        or row.get("profile_domain")
        or row.get("website")
        or row.get("profile_official_site_url")
    )

    current_status = row.get("company_name_guard_status") or ""
    current_conf = int(row.get("company_name_confidence") or 0)
    current_customs = row.get("customs_query_name") or ""

    if (
        not force
        and current_status == "customs_ready"
        and current_conf >= 85
        and _ultra_is_safe_company_name(current_customs, domain)
    ):
        return {
            "customer_id": customer_id,
            "skipped": True,
            "reason": "already_ultra_safe_customs_ready",
            "customs_query_name": current_customs,
            "confidence": current_conf,
            "status": current_status,
        }

    website = (
        row.get("website")
        or row.get("profile_official_site_url")
        or row.get("source_page_url")
        or row.get("domain")
        or row.get("profile_domain")
    )

    website_result = extract_company_name_from_website(website, domain)
    best_name = website_result.get("best_name") or ""

    final_name = ""

    # 1. 原始 customer.company_name 可靠时，优先用原始名，不被 SEO 标题覆盖
    if _ultra_is_safe_company_name(row.get("company_name"), domain):
        final_name = _ultra_clean_name(row.get("company_name"))

    # 2. profile.company_name 可靠时作为第二优先级
    if not final_name and _ultra_is_safe_company_name(row.get("profile_company_name"), domain):
        final_name = _ultra_clean_name(row.get("profile_company_name"))

    # 3. 从官网 best_name 中抽取严格法律公司名
    if not final_name:
        final_name = _ultra_extract_safe_name(best_name, domain)

    # 4. 从 top candidates 中抽取
    if not final_name:
        for c in website_result.get("candidates") or []:
            final_name = _ultra_extract_safe_name(c.get("name"), domain)
            if final_name:
                break

    if final_name:
        update = {
            "company_name_raw": row.get("company_name") or "",
            "company_name_normalized": final_name,
            "customs_query_name": final_name,
            "company_name_confidence": 100,
            "company_name_source": "website.ultra_strict_or_original",
            "company_name_guard_status": "customs_ready",
            "company_name_guard_notes": (
                f"ultra_strict_customs_name; website_source={website_result.get('source') or ''}; "
                f"candidate={best_name}; evidence={website_result.get('evidence') or ''}"
            )[:1800],
        }
    else:
        update = {
            "company_name_raw": row.get("company_name") or "",
            "company_name_normalized": row.get("company_name") or "",
            "customs_query_name": "",
            "company_name_confidence": 0,
            "company_name_source": "website.ultra_strict_no_safe_legal_name",
            "company_name_guard_status": "needs_manual_review",
            "company_name_guard_notes": (
                f"ultra_strict_rejected; candidate={best_name}; "
                f"website_source={website_result.get('source') or ''}; "
                f"evidence={website_result.get('evidence') or ''}"
            )[:1800],
        }

    result = {
        "customer_id": customer_id,
        "website": website,
        "domain": domain,
        "current_name": row.get("company_name"),
        "current_customs_query_name": current_customs,
        "website_result": website_result,
        "update": update,
        "dry_run": dry_run,
    }

    if dry_run:
        return result

    db.execute(text("""
        UPDATE trade_customers
        SET company_name_raw = COALESCE(NULLIF(company_name_raw, ''), :company_name_raw),
            company_name_normalized = :company_name_normalized,
            customs_query_name = :customs_query_name,
            company_name_confidence = :company_name_confidence,
            company_name_source = :company_name_source,
            company_name_guard_status = :company_name_guard_status,
            company_name_guard_notes = :company_name_guard_notes,
            updated_at = GETDATE()
        WHERE id=:id
    """), {
        "id": customer_id,
        **update,
    })
    db.commit()

    return result

# ===== ULTRA_STRICT_CUSTOMS_NAME_OVERRIDE_V3 END =====
