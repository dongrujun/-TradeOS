from __future__ import annotations

import json
from html import unescape
import os
import re
import time
from typing import Any
from urllib.parse import quote_plus, urlparse, parse_qs, unquote

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.discovery_task import DiscoveryTask
from app.models.discovered_website import DiscoveredWebsite
from app.services.company_intelligence_service import create_pending_company_intelligence_report, run_company_intelligence_for_discovered_website

try:
    from openai import OpenAI
except Exception:  # pragma: no cover
    OpenAI = None


# Always excluded (directories / social / content farms). Not toggled by settings.
DIRECTORY_PLATFORM_DOMAINS = [
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "youtube.com",
    "x.com",
    "twitter.com",
    "goldsupplier.com",
    "ecvv.com",
    "tradewheel.com",
    "exporthub.com",
    "tradeindia.com",
    "go4worldbusiness.com",
    "volza.com",
    "freshdi.com",
    "eximpedia.app",
    "chinafastenerinfo.net",
    "dpes.com.cn",
    "b2bage.com",
    "manufacturer.com",
    "supplierss.com",
    "esources.co.uk",
    "kompass.com",
    "listcompany.org",
    "exportersindia.com",
    "tradeford.com",
    "hktdc.com",
    "yellowpages.com",
    "yellowpages.cn",
    "blogspot.com",
    "wordpress.com",
    "medium.com",
    "substack.com",
    "wixsite.com",
    "thomasnet.com",
]

# Marketplace / ecommerce — excluded by default; allowed when include_ecommerce=True.
ECOMMERCE_PLATFORM_DOMAINS = [
    "alibaba.com",
    "made-in-china.com",
    "madeinchina.com",
    "1688.com",
    "globalsources.com",
    "amazon.com",
    "amazon.co.uk",
    "amazon.de",
    "amazon.ca",
    "amazon.com.au",
    "ebay.com",
    "ebay.co.uk",
    "dhgate.com",
    "shopify.com",
    "myshopify.com",
    "etsy.com",
    "shopee.com",
    "lazada.com",
    "walmart.com",
    "aliexpress.com",
]

PLATFORM_DOMAINS = list(dict.fromkeys(DIRECTORY_PLATFORM_DOMAINS + ECOMMERCE_PLATFORM_DOMAINS))

BLOCKED_FILE_EXTENSIONS = [
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".zip",
    ".rar",
    ".7z",
    ".txt",
    ".csv",
]

BLOCKED_URL_PATTERNS = [
    "/blog/",
    "/news/",
    "/article/",
    "/articles/",
    "/search/",
    "/tag/",
    "/tags/",
    "/category/",
    "/categories/",
    "/top-",
    "/compare",
    "/journal/",
    "/publication/",
    "/research/",
    "/download",
    "/downloads",
    "/exhibition",
    "/events/",
    "/event/",
    "/list",
]

ALLOWED_COMPANY_PATH_PATTERNS = [
    "/",
    "/about",
    "/about-us",
    "/aboutus",
    "/contact",
    "/contact-us",
    "/contactus",
    "/company",
    "/company-profile",
    "/profile",
    "/products",
    "/product",
    "/service",
    "/services",
]

BLOCKED_DOMAIN_KEYWORDS = [
    ".gov",
    ".edu",
    ".org",
    "springer",
    "wiley",
    "sciencedirect",
    "researchgate",
    "worldbank",
    "fao",
    "museum",
    "airbnb",
    "hkexnews",
    "openedition",
    "journals",
    "ipd.gov",
    "104.com.tw",
    "openknowledge",
    "aeroleads",
    "taitraesource",
    "brill",
    "cisg-online",
]

BLOCKED_TEXT_KEYWORDS = [
    "journal",
    "research",
    "paper",
    "publication",
    "conference",
    "annual report",
    "case study",
    "museum",
    "trade report",
    "news release",
    "proceedings",
    "airbnb",
    "search for cases",
]

SERVICE_SITE_SIGNALS = [
    "inspection company",
    "inspection service",
    "product inspection",
    "quality inspection",
    "sourcing service",
    "buying agent",
    "procurement service",
    "compliance service",
    "verification service",
]

CONTACT_HINTS = [
    "email",
    "e-mail",
    "tel",
    "phone",
    "mobile",
    "whatsapp",
    "wechat",
    "contact us",
    "联系我们",
    "电话",
    "邮箱",
]

PRODUCTION_OR_SUPPLY_SIGNALS = [
    "manufacturer",
    "factory",
    "supplier",
    "exporter",
    "export company",
    "trading company",
    "foreign trade company",
    "china supplier",
    "chinese manufacturer",
    "oem",
    "odm",
    "custom manufacturer",
    "oem",
    "odm",
    "workshop",
    "customized",
    "production",
]

BUYER_ROLE_SIGNALS = [
    "distributor",
    "importer",
    "wholesaler",
    "retailer",
    "dealer",
    "reseller",
    "stockist",
    "procurement",
    "purchasing",
    "buyer",
    "brand owner",
    "retail chain",
    "engineering company",
    "contractor",
    "integrator",
    "hospital",
    "clinic",
    "manufacturer",
    "production line",
    "our facilities",
    "our factories",
]

TRADE_OR_BUSINESS_SIGNALS = [
    "export",
    "solution",
    "service",
    "contact us",
    "inquiry",
    "product",
    "quality",
]

CONTACT_REGEXES = {
    "email": re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.I),
    "phone": re.compile(r"(?:\+?\d|\()[\d\-\s()]{6,}\d"),
    "whatsapp": re.compile(r"(?:whatsapp[^0-9]{0,20})((?:\+?\d|\()[\d\-\s()]{6,}\d)", re.I),
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    )
}

AI_REVIEW_SYSTEM_PROMPT = """
你是一个 B2B 外贸海外买家审核助手。

输入包含：用户要销售的产品/搜索要求、候选公司的搜索标题、描述、域名、URL、官网文本，以及已从页面抽取的 contacts（邮箱/电话/WhatsApp）。
你的任务是判断该公司是否可能是产品的买家、进口商、经销商、批发商、零售商、工程公司或终端使用企业，并且是否值得业务员马上跟进。

审核原则：
1. `pass=true`：业务匹配，且至少有一类可触达联系方式（邮箱、电话或 WhatsApp）。没有联系方式时必须 `pass=false`。
2. `pass=false`：明显是目录、媒体、招聘、平台、无关服务商、同类出口竞争对手，或完全找不到可触达联系方式。
3. 不要求官网明确写“正在采购”；可以基于其产品线、应用场景、渠道角色或生产业务判断潜在匹配。
4. score 表示“可马上跟进的有效潜客”可能性，0-100。无联系方式时 score 不得超过 35。
5. reason 必须说明匹配依据，并点明联系方式是否可用。

只返回 JSON：
{
  "pass": true,
  "score": 82,
  "buyer_type": "distributor",
  "fit_evidence": ["官网证据1", "官网证据2"],
  "reason": "简短判断"
}
""".strip()


def extract_domain(url: str) -> str:
    try:
        parsed = urlparse(url)
        return parsed.netloc.lower().replace("www.", "")
    except Exception:
        return ""


def extract_path(url: str) -> str:
    try:
        parsed = urlparse(url)
        return (parsed.path or "/").lower()
    except Exception:
        return "/"


def is_ecommerce_domain(domain: str) -> bool:
    domain = (domain or "").lower()
    if not domain:
        return False
    return any(item in domain for item in ECOMMERCE_PLATFORM_DOMAINS)


def is_platform_domain(domain: str, include_ecommerce: bool = False) -> bool:
    domain = (domain or "").lower()
    if not domain:
        return False

    if any(item in domain for item in DIRECTORY_PLATFORM_DOMAINS):
        return True
    if not include_ecommerce and any(item in domain for item in ECOMMERCE_PLATFORM_DOMAINS):
        return True

    fuzzy_bad_keywords = [
        "yellowpages",
        "directory",
        "directories",
    ]
    if not include_ecommerce:
        fuzzy_bad_keywords.append("marketplace")
    return any(k in domain for k in fuzzy_bad_keywords)


def is_blocked_file_url(url: str) -> bool:
    low = (url or "").lower().split("?")[0]
    return any(low.endswith(ext) for ext in BLOCKED_FILE_EXTENSIONS)


def is_non_homepage_url(url: str) -> bool:
    low = (url or "").lower()
    return any(p in low for p in BLOCKED_URL_PATTERNS)


def is_homepage_like(url: str) -> bool:
    try:
        parsed = urlparse(url)
        path = parsed.path or "/"
        return path in ["", "/"]
    except Exception:
        return False


def is_contact_or_about_url(url: str) -> bool:
    low = (url or "").lower()
    good_patterns = [
        "/contact",
        "/contact-us",
        "/contactus",
        "/about",
        "/about-us",
        "/aboutus",
        "/company",
        "/company-profile",
        "/profile",
    ]
    return any(p in low for p in good_patterns)


def is_allowed_company_url(url: str, include_ecommerce: bool = False) -> bool:
    low = (url or "").lower()
    domain = extract_domain(low)

    if any(p in low for p in BLOCKED_URL_PATTERNS):
        # Ecommerce listing pages often have /dp/ /item/ etc.; allow when opted in.
        if not (include_ecommerce and is_ecommerce_domain(domain)):
            return False

    parsed = urlparse(low)
    path = parsed.path or "/"

    if include_ecommerce and is_ecommerce_domain(domain):
        return True

    if path == "/":
        return True

    return any(path.startswith(p) for p in ALLOWED_COMPANY_PATH_PATTERNS if p != "/")


def is_bad_site_type(
    domain: str,
    title: str = "",
    description: str = "",
    include_ecommerce: bool = False,
) -> bool:
    low_domain = (domain or "").lower()
    text = f"{title} {description}".lower()

    if any(k in low_domain for k in BLOCKED_DOMAIN_KEYWORDS):
        return True

    if any(k in text for k in BLOCKED_TEXT_KEYWORDS):
        return True

    blog_hosts = ["blogspot", "wordpress", "medium", "substack"]
    if not include_ecommerce:
        blog_hosts.append("myshopify")
    if any(k in low_domain for k in blog_hosts):
        return True

    if any(k in text for k in SERVICE_SITE_SIGNALS):
        return True

    return False


def looks_like_independent_site(domain: str, include_ecommerce: bool = False) -> bool:
    domain = (domain or "").lower()

    if not domain:
        return False
    # Ecommerce marketplace listings are allowed only when opted in.
    if include_ecommerce and is_ecommerce_domain(domain):
        return True
    if is_platform_domain(domain, include_ecommerce=include_ecommerce):
        return False
    if is_bad_site_type(domain, include_ecommerce=include_ecommerce):
        return False

    parts = domain.split(".")
    if len(parts) >= 4:
        return False

    return True


def has_contact_hint(title: str, description: str, url: str) -> bool:
    text = f"{title} {description} {url}".lower()
    return any(k in text for k in CONTACT_HINTS) or is_contact_or_about_url(url)


def score_candidate(
    domain: str,
    keyword: str,
    title: str = "",
    description: str = "",
    url: str = "",
    global_rank: int | None = None,
) -> int:
    """Cheap pre-score before AI review. 2=strong buyer signal, 1=possible business match, 0=reject."""
    text_blob = f"{title} {description} {domain} {url}".lower()

    if any(signal in text_blob for signal in BUYER_ROLE_SIGNALS):
        return 2

    keyword_tokens = [
        token.lower()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", keyword or "")
        if not token.startswith("-")
        and token.lower() not in {
            "distributor", "importer", "wholesaler", "buyer", "manufacturer",
            "company", "contact", "website", "united", "china"
        }
    ]
    product_overlap = any(token in text_blob for token in keyword_tokens[:10])
    business_signal = any(signal in text_blob for signal in TRADE_OR_BUSINESS_SIGNALS)

    if product_overlap and (business_signal or has_contact_hint(title, description, url)):
        return 1
    if product_overlap:
        return 1
    return 0


def create_discovery_task(
    db: Session,
    keyword: str,
    country: str | None = None,
    source_engine: str = "brightdata",
    start_index: int = 0,
) -> dict:
    keyword = (keyword or "").strip()
    if len(keyword) > 250:
        keyword = keyword[:250].rstrip()

    task = DiscoveryTask(
        keyword=keyword,
        country=country,
        source_engine=source_engine,
        status="pending",
    )

    if hasattr(task, "start_index"):
        task.start_index = start_index
    if hasattr(task, "progress"):
        task.progress = 0

    db.add(task)
    db.commit()
    db.refresh(task)

    return {
        "id": task.id,
        "keyword": task.keyword,
        "country": task.country,
        "source_engine": task.source_engine,
        "status": task.status,
        "start_index": getattr(task, "start_index", start_index),
        "progress": getattr(task, "progress", 0),
    }


def build_google_queries(
    keyword: str,
    country: str | None = None,
    include_ecommerce: bool = False,
) -> list[str]:
    """Expand one buyer-oriented plan into a small, controlled set of Google queries."""
    raw = re.sub(r"\s+", " ", (keyword or "").strip())
    if not raw:
        return []

    default_negatives = [
        "-directory", "-jobs", "-careers", "-wikipedia", "-news",
    ]
    if not include_ecommerce:
        default_negatives = [
            "-alibaba", "-made-in-china", "-globalsources", "-amazon", "-ebay",
            "-marketplace", "-shopify", "-etsy", "-shopee", "-lazada",
        ] + default_negatives

    positive_tokens: list[str] = []
    negatives: list[str] = []
    for token in raw.split():
        if token.startswith("-"):
            negatives.append(token)
        else:
            positive_tokens.append(token)
    negatives = list(dict.fromkeys(negatives or default_negatives))
    # When ecommerce is on, strip marketplace negatives even if user/default carried them.
    if include_ecommerce:
        ecommerce_neg = {
            "-alibaba", "-made-in-china", "-globalsources", "-amazon", "-ebay",
            "-marketplace", "-shopify", "-etsy", "-shopee", "-lazada", "-dhgate",
        }
        negatives = [n for n in negatives if n.lower() not in ecommerce_neg]
    positive_base = re.sub(r"\s+", " ", " ".join(positive_tokens)).strip()

    buyer_roles = [
        "distributor", "importer", "wholesaler", "dealer",
        "buyer", "retailer", "end user", "engineering company",
    ]
    role_pattern = re.compile(
        r"\b(" + "|".join(re.escape(role) for role in sorted(buyer_roles, key=len, reverse=True)) + r")\b",
        flags=re.I,
    )
    product_base = re.sub(r"\s+", " ", role_pattern.sub(" ", positive_base)).strip()
    if country:
        product_base = re.sub(rf"\b{re.escape(country)}\b", " ", product_base, flags=re.I)
        product_base = re.sub(r"\s+", " ", product_base).strip()
    if not product_base:
        product_base = positive_base

    location = (country or "").strip()
    negative_suffix = " ".join(negatives)
    queries: list[str] = []
    seen: set[str] = set()

    def add(query: str) -> None:
        query = re.sub(r"\s+", " ", query).strip()
        if not query:
            return
        for negative in negatives:
            query = query.replace(negative, " ")
        query = re.sub(r"\s+", " ", query).strip()
        query = f"{query} {negative_suffix}".strip()
        key = query.lower()
        if key not in seen:
            seen.add(key)
            queries.append(query)

    prefix = f"{location} " if location else ""
    # Keep the user's original intent first.
    add(positive_base)
    add(f"{prefix}{product_base} distributor importer")
    add(f"{prefix}{product_base} wholesaler dealer")
    add(f"{prefix}{product_base} buyer procurement")
    add(f"{prefix}{product_base} company contact")
    add(f"{prefix}{product_base} end user manufacturer")

    if include_ecommerce:
        add(f"{prefix}{product_base} site:amazon.com")
        add(f"{prefix}{product_base} site:ebay.com store")
        add(f"{prefix}{product_base} site:etsy.com")
        add(f"{prefix}{product_base} shopify store")
        add(f"{prefix}{product_base} site:alibaba.com")

    return queries[: (10 if include_ecommerce else 6)]


def fetch_brightdata_search_json_by_query(query: str, start: int = 0) -> dict:
    from app.services.platform_serp_credentials import get_brightdata_auth

    api_key, zone = get_brightdata_auth()

    google_url = f"https://www.google.com/search?q={quote_plus(query)}&start={start}"

    payload = {
        "zone": zone,
        "url": google_url,
        "format": settings.BRIGHTDATA_FORMAT,
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    with httpx.Client(timeout=45, follow_redirects=True) as client:
        resp = client.post(
            "https://api.brightdata.com/request",
            json=payload,
            headers=headers,
        )
        resp.raise_for_status()

        raw_text = (resp.text or "").strip()
        content_type = (resp.headers.get("content-type") or "").lower()

        if not raw_text:
            raise ValueError("BrightData returned empty response")

        try:
            data = resp.json()
            if isinstance(data, dict):
                data["__content_type"] = content_type
                data["__raw_preview"] = raw_text[:500]
            return data
        except Exception:
            pass

        try:
            data = json.loads(raw_text)
            if isinstance(data, dict):
                data["__content_type"] = content_type
                data["__raw_preview"] = raw_text[:500]
            return data
        except Exception:
            preview = raw_text[:500].replace("\n", " ").replace("\r", " ")
            return {
                "html": raw_text,
                "__content_type": content_type,
                "__raw_preview": preview,
            }


def fetch_dataforseo_organic_by_query(
    query: str,
    start: int = 0,
    location_name: str | None = None,
) -> dict:
    """Google Organic Live Advanced → same shape Bright Data extractors accept."""
    from app.services.marketing_signal_service import post_dataforseo, safe_int

    depth = max(10, min(100, start + 10))
    task: dict[str, Any] = {
        "keyword": query,
        "language_code": os.getenv("DATAFORSEO_LANGUAGE_CODE", "en").strip() or "en",
        "depth": depth,
    }
    loc = (location_name or os.getenv("DATAFORSEO_LOCATION_NAME", "") or "").strip()
    if loc:
        task["location_name"] = loc
    else:
        task["location_code"] = safe_int(os.getenv("DATAFORSEO_LOCATION_CODE"), 2840)  # USA

    data = post_dataforseo("/v3/serp/google/organic/live/advanced", task)
    organic: list[dict[str, Any]] = []
    for task_item in data.get("tasks", []) or []:
        for result in task_item.get("result", []) or []:
            if not isinstance(result, dict):
                continue
            for item in result.get("items") or []:
                if not isinstance(item, dict):
                    continue
                item_type = str(item.get("type") or "").lower()
                if item_type and item_type not in ("organic", "organic_search"):
                    # Keep items that still look like organic results
                    if not (item.get("url") or item.get("link")):
                        continue
                url = item.get("url") or item.get("link") or ""
                if not url:
                    continue
                rank_group = safe_int(item.get("rank_group"), 0)
                rank_absolute = safe_int(item.get("rank_absolute"), 0)
                # Pagination: Bright Data uses start=0,10,20…; DFS returns one depth batch
                page_rank = rank_absolute or rank_group
                if start and page_rank and page_rank <= start:
                    continue
                organic.append(
                    {
                        "link": url,
                        "title": item.get("title") or "",
                        "description": item.get("description")
                        or item.get("snippet")
                        or "",
                        "global_rank": item.get("rank_absolute") or item.get("rank_group"),
                    }
                )
    return {"organic": organic, "__engine": "dataforseo", "__raw_status": data.get("status_code")}


def extract_candidates_from_serp(data: dict) -> list[dict]:
    """Unified candidate extraction for Bright Data / DataForSEO payloads."""
    return extract_candidates_from_brightdata_json(data)


def fetch_serp_candidates_by_query(
    engine: str,
    query: str,
    start: int = 0,
    location_name: str | None = None,
) -> list[dict]:
    eng = (engine or "").strip().lower()
    if eng == "dataforseo":
        data = fetch_dataforseo_organic_by_query(query=query, start=start, location_name=location_name)
        return extract_candidates_from_serp(data)
    if eng == "brightdata":
        data = fetch_brightdata_search_json_by_query(query=query, start=start)
        return extract_candidates_from_serp(data)
    raise ValueError(f"unsupported search engine: {engine}")


def _normalize_google_result_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if url.startswith("/url?"):
        parsed = urlparse(url)
        q = parse_qs(parsed.query).get("q") or []
        if q:
            return unquote(q[0])
    if url.startswith("http"):
        return url
    return ""


def _extract_candidates_from_html(html: str) -> list[dict]:
    results = []
    seen = set()
    html = html or ""
    pattern = re.compile(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
    for href, anchor_html in pattern.findall(html):
        url = _normalize_google_result_url(unescape(href))
        if not url or is_blocked_file_url(url):
            continue
        domain = extract_domain(url)
        if not domain or domain in seen or is_platform_domain(domain):
            continue
        title = re.sub(r"<[^>]+>", " ", unescape(anchor_html or ""))
        title = re.sub(r"\s+", " ", title).strip()
        seen.add(domain)
        results.append({
            "url": url,
            "title": title,
            "description": "",
            "global_rank": None,
        })
        if len(results) >= 50:
            break
    return results


def _collect_candidate_nodes(obj: Any, out: list[dict]) -> None:
    if isinstance(obj, dict):
        url = obj.get("link") or obj.get("url") or obj.get("href") or ""
        title = obj.get("title") or obj.get("name") or obj.get("headline") or ""
        description = obj.get("description") or obj.get("snippet") or obj.get("text") or ""
        if isinstance(url, str) and url:
            out.append({
                "url": url,
                "title": title if isinstance(title, str) else "",
                "description": description if isinstance(description, str) else "",
                "global_rank": obj.get("global_rank"),
            })
        for value in obj.values():
            _collect_candidate_nodes(value, out)
    elif isinstance(obj, list):
        for item in obj:
            _collect_candidate_nodes(item, out)

def extract_candidates_from_brightdata_json(data: dict) -> list[dict]:
    results = []
    seen = set()

    raw_candidates: list[dict] = []

    organic_results = data.get("organic", []) if isinstance(data, dict) else []
    if organic_results:
        for item in organic_results:
            if isinstance(item, dict):
                raw_candidates.append({
                    "url": item.get("link", ""),
                    "title": item.get("title", "") or "",
                    "description": item.get("description", "") or "",
                    "global_rank": item.get("global_rank"),
                })

    if not raw_candidates and isinstance(data, dict):
        _collect_candidate_nodes(data.get("organic_results") or data.get("results") or data, raw_candidates)

    if not raw_candidates and isinstance(data, dict) and data.get("html"):
        raw_candidates = _extract_candidates_from_html(data.get("html") or "")

    for item in raw_candidates:
        url = _normalize_google_result_url(item.get("url", ""))
        title = item.get("title", "") or ""
        description = item.get("description", "") or ""
        global_rank = item.get("global_rank")

        if not url:
            continue
        if is_blocked_file_url(url):
            continue

        domain = extract_domain(url)
        if not domain:
            continue
        if domain in seen:
            continue
        seen.add(domain)

        results.append({
            "url": url,
            "title": title,
            "description": description,
            "global_rank": global_rank,
        })

    return results


def _strip_html_to_text(html: str, max_chars: int = 8000) -> str:
    text = re.sub(r"<script[\s\S]*?</script>", " ", html or "", flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def _extract_contact_details_from_text(text: str) -> dict[str, list[str]]:
    text = text or ""
    emails = list(dict.fromkeys(CONTACT_REGEXES["email"].findall(text)))
    # Drop obvious non-contact emails
    emails = [
        e
        for e in emails
        if not re.search(r"\.(png|jpg|jpeg|gif|svg|css|js)$", e, re.I)
        and not e.lower().endswith(("@example.com", "@sentry.io", "@wixpress.com"))
    ]
    phones = list(dict.fromkeys([x.strip() for x in CONTACT_REGEXES["phone"].findall(text)]))
    whatsapp_matches = CONTACT_REGEXES["whatsapp"].findall(text)
    whatsapp = list(dict.fromkeys([x.strip() for x in whatsapp_matches]))

    return {
        "emails": emails[:10],
        "phones": phones[:10],
        "whatsapp": whatsapp[:10],
    }


def _merge_contacts(*parts: dict[str, list[str]]) -> dict[str, list[str]]:
    out = {"emails": [], "phones": [], "whatsapp": []}
    for part in parts:
        if not part:
            continue
        for key in out:
            for item in part.get(key) or []:
                if item and item not in out[key]:
                    out[key].append(item)
    for key in out:
        out[key] = out[key][:10]
    return out


def _has_reachable_contact(contacts: dict[str, list[str]] | None) -> bool:
    c = contacts or {}
    return bool(c.get("emails") or c.get("phones") or c.get("whatsapp"))


def _contact_page_urls(base_url: str) -> list[str]:
    try:
        parsed = urlparse(base_url)
        if not parsed.scheme or not parsed.netloc:
            return []
        root = f"{parsed.scheme}://{parsed.netloc}"
    except Exception:
        return []
    paths = (
        "/contact",
        "/contact-us",
        "/contactus",
        "/about",
        "/about-us",
        "/aboutus",
        "/company",
    )
    urls = []
    for path in paths:
        full = root + path
        if full.rstrip("/") != (base_url or "").rstrip("/"):
            urls.append(full)
    return urls


def _fetch_lightweight_page_text(url: str, timeout: int = 12) -> tuple[str, dict[str, list[str]]]:
    """Fetch homepage + common contact/about pages until contacts appear."""
    texts: list[str] = []
    contacts: dict[str, list[str]] = {"emails": [], "phones": [], "whatsapp": []}
    try:
        with httpx.Client(
            headers=DEFAULT_HEADERS,
            timeout=timeout,
            follow_redirects=True,
            verify=False,
        ) as client:
            for target in [url] + _contact_page_urls(url):
                try:
                    resp = client.get(target)
                    if resp.status_code != 200:
                        continue
                    text = _strip_html_to_text(resp.text or "")
                    if text:
                        texts.append(text)
                    contacts = _merge_contacts(contacts, _extract_contact_details_from_text(text))
                    if _has_reachable_contact(contacts):
                        break
                except Exception:
                    continue
    except Exception:
        return " ".join(texts)[:8000], contacts
    return " ".join(texts)[:8000], contacts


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


def _normalize_ai_review_result(data: dict[str, Any]) -> dict[str, Any]:
    passed = bool(data.get("pass", False))
    reason = str(data.get("reason", "")).strip()
    try:
        score = int(data.get("score", 100))
    except Exception:
        score = 100
    score = max(0, min(score, 100))
    fit_evidence = data.get("fit_evidence") if isinstance(data.get("fit_evidence"), list) else []
    return {
        "pass": passed,
        "score": score,
        "buyer_type": str(data.get("buyer_type") or "").strip(),
        "fit_evidence": [str(x).strip() for x in fit_evidence if str(x).strip()][:5],
        "reason": reason,
    }


def _build_ai_review_user_prompt(
    keyword: str,
    url: str,
    domain: str,
    title: str,
    description: str,
    page_text: str,
    contacts: dict[str, list[str]],
) -> str:
    payload = {
        "keyword": keyword,
        "candidate_url": url,
        "domain": domain,
        "title": title,
        "description": description,
        "contacts": contacts,
        "page_text_preview": page_text[:5000] if page_text else "",
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _run_ai_review_for_candidate(
    keyword: str,
    url: str,
    domain: str,
    title: str,
    description: str,
    fetch_page_text: bool = True,
) -> dict[str, Any]:
    page_text, contacts = _fetch_lightweight_page_text(url) if fetch_page_text else ("", {"emails": [], "phones": [], "whatsapp": []})

    user_prompt = _build_ai_review_user_prompt(
        keyword=keyword,
        url=url,
        domain=domain,
        title=title,
        description=description,
        page_text=page_text,
        contacts=contacts,
    )

    messages = [
        {"role": "system", "content": AI_REVIEW_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    try:
        from app.services.erp_llm import resolve_llm_endpoint, chat_completions as erp_chat

        erp = resolve_llm_endpoint()
    except Exception:
        erp = None

    try:
        if erp:
            raw = erp_chat(messages=messages, temperature=0.1)
            choices = raw.get("choices") or []
            content = ((choices[0].get("message") or {}).get("content") if choices else None) or "{}"
        else:
            api_key = settings.DEEPSEEK_API_KEY
            if not api_key or OpenAI is None:
                reachable = _has_reachable_contact(contacts)
                return {
                    "pass": reachable,
                    "score": 65 if reachable else 30,
                    "reason": "ai_skipped_no_client_or_key",
                    "skipped": True,
                    "contacts": contacts,
                }
            client = OpenAI(api_key=api_key, base_url=settings.DEEPSEEK_BASE_URL)
            resp = client.chat.completions.create(
                model=settings.DEEPSEEK_MODEL,
                temperature=0.1,
                messages=messages,
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content or "{}"
        data = _safe_json_loads(content)
        normalized = _normalize_ai_review_result(data)
        normalized["skipped"] = False
        normalized["contacts"] = contacts
        return normalized
    except Exception as e:
        return {
            "pass": True,
            "score": 55,
            "reason": f"ai_error:{e}",
            "skipped": True,
            "contacts": contacts,
        }


def _clamp_budget(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except Exception:
        number = default
    return max(minimum, min(maximum, number))


def run_discovery_task(db: Session, task_id: int, requirements: dict | None = None) -> dict:
    """Run a budgeted overseas-buyer discovery task."""
    task = db.query(DiscoveryTask).filter(DiscoveryTask.id == task_id).first()
    if not task:
        raise ValueError("Discovery task not found")

    from app.services.discovery_settings_service import (
        engine_has_platform_key,
        get_discovery_settings,
        merge_requirements_with_settings,
        resolve_engine_chain,
    )

    try:
        discovery_cfg = get_discovery_settings(db)
    except Exception:
        discovery_cfg = None

    requirements = merge_requirements_with_settings(requirements or {}, discovery_cfg)
    use_ai_review = bool(requirements.get("use_ai_review", True))
    ai_review_fetch_text = bool(requirements.get("ai_review_fetch_text", True))
    include_ecommerce = bool(requirements.get("include_ecommerce", False))
    from app.services.customs_buyer_discovery_service import normalize_customs_markets

    customs_markets = normalize_customs_markets(requirements.get("customs_markets"))
    if not customs_markets and requirements.get("include_customs"):
        customs_markets = ["us"]
    include_customs = bool(customs_markets)

    target_count = _clamp_budget(requirements.get("target_count"), 30, 5, 200)
    max_candidates = _clamp_budget(requirements.get("max_candidates"), max(80, target_count * 4), 20, 500)
    max_total_pages = _clamp_budget(requirements.get("max_search_pages"), 12, 1, 80)
    max_ai_reviews = _clamp_budget(requirements.get("max_ai_reviews"), max(30, target_count * 2), 0, 300)
    max_queries = _clamp_budget(
        requirements.get("max_queries"),
        10 if include_ecommerce else 6,
        1,
        12,
    )
    max_duration_seconds = _clamp_budget(requirements.get("max_duration_seconds"), 600, 60, 1800)
    max_consecutive_empty_pages = 3

    engine_chain = resolve_engine_chain(discovery_cfg)
    # Prefer task.source_engine if still in chain; otherwise enterprise primary
    preferred = str(getattr(task, "source_engine", "") or "").strip().lower()
    if preferred in engine_chain:
        engine_chain = [preferred] + [e for e in engine_chain if e != preferred]
    # Drop engines without platform keys early, but keep message clear
    usable = [e for e in engine_chain if engine_has_platform_key(e)]
    skipped_no_key = [e for e in engine_chain if e not in usable]

    task_start = time.time()
    if hasattr(task, "status"):
        task.status = "running"
    if hasattr(task, "current_step"):
        task.current_step = "searching"
    if hasattr(task, "progress_percent"):
        task.progress_percent = 5
    if hasattr(task, "latest_message"):
        eng_hint = usable[0] if usable else (engine_chain[0] if engine_chain else "none")
        mode_bits = []
        if include_ecommerce:
            mode_bits.append("电商")
        if include_customs:
            mode_bits.append("海关")
        mode_hint = ("含" + "+".join(mode_bits)) if mode_bits else "仅独立站"
        task.latest_message = (
            f"开始寻找海外买家，目标 {target_count} 家（引擎 {eng_hint} · {mode_hint}）"
        )
    if hasattr(task, "total_found"):
        task.total_found = 0
    db.commit()

    if not usable:
        reason_parts = []
        if skipped_no_key:
            reason_parts.append(
                "平台未配置密钥: " + ",".join(skipped_no_key)
            )
        if not engine_chain:
            reason_parts.append("企业未启用任何搜索链路")
        detail = "；".join(reason_parts) or "无可用搜索链路"
        if hasattr(task, "status"):
            task.status = "failed"
        if hasattr(task, "current_step"):
            task.current_step = "search_failed"
        if hasattr(task, "error_message"):
            task.error_message = detail
        if hasattr(task, "latest_message"):
            task.latest_message = f"搜索失败：{detail}"
        db.commit()
        raise ValueError(detail)

    billing_enabled = True
    if isinstance(discovery_cfg, dict) and "billing_enabled" in discovery_cfg:
        billing_enabled = bool(discovery_cfg.get("billing_enabled", True))

    from app.services.discovery_billing_service import (
        DiscoveryBillingError,
        assert_can_search_one_page,
        charge_serp_page,
    )
    from app.core.request_context import get_company_code

    company_code = (get_company_code() or "").strip()
    billed_pages = 0
    billing_stopped = False

    if billing_enabled:
        try:
            wallet = assert_can_search_one_page(company_code)
            if hasattr(task, "latest_message"):
                avail = wallet.get("availableMinor")
                per = wallet.get("perCallYuan")
                task.latest_message = (
                    f"AI余额可用 {int(avail or 0) / 100:.2f} 元，"
                    f"搜索单价约 {float(per or 0):.2f} 元/页；开始搜索"
                )
            db.commit()
        except DiscoveryBillingError as exc:
            detail = f"AI余额不足或计费未就绪：{exc.message}"
            if hasattr(task, "status"):
                task.status = "failed"
            if hasattr(task, "current_step"):
                task.current_step = "billing_failed"
            if hasattr(task, "error_message"):
                task.error_message = detail
            if hasattr(task, "latest_message"):
                task.latest_message = f"搜索失败：{detail}"
            db.commit()
            raise ValueError(detail) from exc

    try:
        candidates: list[dict[str, Any]] = []
        global_seen_domains: set[str] = set()
        total_pages_scanned = 0
        queries = build_google_queries(
            task.keyword,
            task.country,
            include_ecommerce=include_ecommerce,
        )[:max_queries]
        base_start_index = int(getattr(task, "start_index", 0) or 0)
        active_engine = usable[0]
        engine_errors: list[str] = []
        location_name = (getattr(task, "country", None) or "") or None

        def _search_pages_with_engine(engine: str) -> tuple[int, Exception | None]:
            nonlocal total_pages_scanned, active_engine, billed_pages, billing_stopped
            active_engine = engine
            if hasattr(task, "source_engine"):
                task.source_engine = engine
            if hasattr(task, "latest_message"):
                task.latest_message = f"使用搜索引擎 {engine} 寻找海外买家"
            db.commit()

            last_exc: Exception | None = None
            pages_before = total_pages_scanned
            got_any = False

            for query_index, query in enumerate(queries):
                if billing_stopped:
                    break
                if time.time() - task_start >= max_duration_seconds:
                    break
                if len(candidates) >= max_candidates or total_pages_scanned >= max_total_pages:
                    break

                consecutive_empty_pages = 0
                page_index = 0
                # DataForSEO returns a depth batch; one call ≈ one "page" of results
                max_pages_this_engine = max_total_pages
                while total_pages_scanned < max_pages_this_engine and len(candidates) < max_candidates:
                    if billing_stopped:
                        break
                    if time.time() - task_start >= max_duration_seconds:
                        break

                    start_index = base_start_index + page_index * 10
                    try:
                        page_candidates = fetch_serp_candidates_by_query(
                            engine=engine,
                            query=query,
                            start=start_index,
                            location_name=location_name,
                        )
                        total_pages_scanned += 1
                        last_exc = None
                    except Exception as exc:
                        last_exc = exc
                        if hasattr(task, "latest_message"):
                            task.latest_message = f"{engine} 搜索异常：{str(exc)[:160]}"
                        db.commit()
                        break

                    if billing_enabled:
                        try:
                            charge_serp_page(
                                task_id=task.id,
                                engine=engine,
                                page_index=total_pages_scanned,
                                company_code=company_code,
                                pages=1,
                            )
                            billed_pages += 1
                        except DiscoveryBillingError as bill_exc:
                            billing_stopped = True
                            last_exc = bill_exc
                            if hasattr(task, "latest_message"):
                                task.latest_message = (
                                    f"AI扣费中断：{bill_exc.message}；"
                                    f"已扣 {billed_pages} 页，停止继续搜索"
                                )
                            db.commit()
                            # Drop this unpaid page's candidates
                            page_candidates = []
                            break

                    new_count = 0
                    for item in page_candidates:
                        url = item.get("url", "")
                        domain = extract_domain(url)
                        title = item.get("title", "")
                        description = item.get("description", "")

                        if not domain or domain in global_seen_domains:
                            continue
                        if is_blocked_file_url(url) or is_bad_site_type(
                            domain, title, description, include_ecommerce=include_ecommerce
                        ):
                            continue
                        if is_platform_domain(domain, include_ecommerce=include_ecommerce):
                            continue
                        if not looks_like_independent_site(domain, include_ecommerce=include_ecommerce):
                            continue

                        global_seen_domains.add(domain)
                        candidates.append(item)
                        new_count += 1
                        got_any = True
                        if len(candidates) >= max_candidates:
                            break

                    consecutive_empty_pages = consecutive_empty_pages + 1 if new_count == 0 else 0
                    page_index += 1

                    if hasattr(task, "total_found"):
                        task.total_found = len(candidates)
                    if hasattr(task, "latest_message"):
                        task.latest_message = (
                            f"[{engine}] 搜索 {query_index + 1}/{len(queries)}，"
                            f"已扫描 {total_pages_scanned} 页（已扣费 {billed_pages}），"
                            f"候选站 {len(candidates)} 个"
                        )
                    if hasattr(task, "progress_percent"):
                        task.progress_percent = min(
                            50, 10 + int(total_pages_scanned / max(max_total_pages, 1) * 40)
                        )
                    db.commit()

                    if consecutive_empty_pages >= max_consecutive_empty_pages:
                        break
                    # DataForSEO: one depth call covers many ranks; avoid burning budget on start offsets
                    if engine == "dataforseo":
                        break

            pages_added = total_pages_scanned - pages_before
            if last_exc and pages_added == 0 and not got_any:
                return 0, last_exc
            return pages_added, last_exc if (pages_added == 0 and not got_any) else None

        for idx, engine in enumerate(usable):
            if billing_stopped:
                break
            pages_added, err = _search_pages_with_engine(engine)
            if isinstance(err, DiscoveryBillingError) or billing_stopped:
                engine_errors.append(f"billing: {err}")
                break
            if err is not None:
                engine_errors.append(f"{engine}: {err}")
                # Fail over to next engine when primary yields nothing / hard error
                if idx + 1 < len(usable) and len(candidates) == 0:
                    nxt = usable[idx + 1]
                    if hasattr(task, "latest_message"):
                        task.latest_message = (
                            f"{engine} 失败，切换备用链路 {nxt}："
                            f"{str(err)[:120]}"
                        )
                    db.commit()
                    continue
                if len(candidates) == 0 and idx + 1 >= len(usable):
                    break
            if len(candidates) > 0:
                break
            if pages_added == 0 and idx + 1 < len(usable):
                nxt = usable[idx + 1]
                if hasattr(task, "latest_message"):
                    task.latest_message = f"{engine} 无结果，切换备用链路 {nxt}"
                db.commit()
                continue
            break

        if not candidates and billing_stopped:
            detail = "；".join(engine_errors)[:400] or "AI余额不足，搜索已中止"
            if hasattr(task, "status"):
                task.status = "failed"
            if hasattr(task, "current_step"):
                task.current_step = "billing_failed"
            if hasattr(task, "error_message"):
                task.error_message = detail
            if hasattr(task, "latest_message"):
                task.latest_message = f"搜索失败：{detail}"
            db.commit()
            raise ValueError(detail)

        if not candidates and engine_errors:
            detail = "；".join(engine_errors)[:400]
            if hasattr(task, "status"):
                task.status = "failed"
            if hasattr(task, "current_step"):
                task.current_step = "search_failed"
            if hasattr(task, "error_message"):
                task.error_message = detail
            if hasattr(task, "latest_message"):
                task.latest_message = f"搜索失败：{detail}"
            db.commit()
            raise ValueError(detail)

        if hasattr(task, "source_engine"):
            task.source_engine = active_engine
        db.commit()

        customs_meta: dict[str, Any] = {"enabled": False, "count": 0, "message": ""}
        if include_customs:
            if hasattr(task, "latest_message"):
                task.latest_message = "正在查询海关进口商（ImportYeti）…"
            db.commit()
            from app.services.customs_buyer_discovery_service import discover_customs_buyers_for_task

            customs_result = discover_customs_buyers_for_task(
                keyword=str(task.keyword or ""),
                country=getattr(task, "country", None),
                markets=customs_markets,
                max_results=min(40, max(10, target_count)),
            )
            customs_meta = {
                "enabled": bool(customs_result.get("enabled")),
                "success": bool(customs_result.get("success")),
                "count": len(customs_result.get("candidates") or []),
                "message": customs_result.get("message") or "",
                "total_companies": customs_result.get("total_companies"),
            }
            # Prefer customs buyers first (proven importers).
            customs_items = list(customs_result.get("candidates") or [])
            candidates = customs_items + candidates
            if hasattr(task, "latest_message"):
                task.latest_message = (
                    f"海关：{customs_meta['message'] or ('0 家')}；"
                    f"继续审核候选（含搜索引擎）"
                )
            db.commit()

        saved_items: list[dict[str, Any]] = []
        seen_domains: set[str] = set()
        selected_count = 0
        ai_reviews_used = 0

        for index, item in enumerate(candidates):
            if time.time() - task_start >= max_duration_seconds:
                break
            if selected_count >= target_count:
                break

            url = item.get("url", "")
            title = item.get("title", "")
            description = item.get("description", "")
            global_rank = item.get("global_rank")
            domain = extract_domain(url)
            is_customs = str(item.get("source") or "") == "customs_importyeti"

            if not domain or domain in seen_domains:
                continue
            seen_domains.add(domain)
            if not is_customs and not is_allowed_company_url(
                url, include_ecommerce=include_ecommerce
            ):
                continue

            if is_customs:
                pre_score = 2
            else:
                pre_score = score_candidate(
                    domain=domain,
                    keyword=task.keyword,
                    title=title,
                    description=description,
                    url=url,
                    global_rank=global_rank,
                )
            if pre_score <= 0:
                continue

            ai_review_result = None
            is_selected = 1
            confidence_score = 88 if is_customs else (72 if pre_score == 1 else 82)
            contacts: dict[str, list[str]] = {"emails": [], "phones": [], "whatsapp": []}
            preset = item.get("contacts") if isinstance(item.get("contacts"), dict) else None
            if preset:
                contacts = _merge_contacts(contacts, preset)

            if is_customs and _has_reachable_contact(contacts):
                # Customs API already returned contact — skip AI spend.
                ai_review_result = {
                    "pass": True,
                    "score": confidence_score,
                    "buyer_type": "importer",
                    "reason": "customs_importer_with_contact",
                    "contacts": contacts,
                    "skipped": True,
                }
            elif use_ai_review and ai_reviews_used < max_ai_reviews:
                ai_review_result = _run_ai_review_for_candidate(
                    keyword=task.keyword,
                    url=url,
                    domain=domain,
                    title=title,
                    description=description,
                    fetch_page_text=ai_review_fetch_text and not is_customs,
                )
                ai_reviews_used += 1
                is_selected = 1 if ai_review_result.get("pass") else 0
                confidence_score = int(ai_review_result.get("score") or confidence_score)
                contacts = _merge_contacts(contacts, ai_review_result.get("contacts") or {})
                if is_customs:
                    # Proven importer: keep selected even if AI soft-fails, unless no contact later.
                    is_selected = 1
                    confidence_score = max(confidence_score, 75)
            elif ai_review_fetch_text and not is_customs:
                # No AI budget left: still scrape contact pages so we don't keep dead leads.
                _, scraped = _fetch_lightweight_page_text(url)
                contacts = _merge_contacts(contacts, scraped)
            elif is_customs and not _has_reachable_contact(contacts) and ai_review_fetch_text:
                _, scraped = _fetch_lightweight_page_text(url)
                contacts = _merge_contacts(contacts, scraped)

            # Contact-first gate (customs exception: keep importers that already have a real website).
            has_real_site = bool(domain) and ("importyeti.com" not in domain)
            if not _has_reachable_contact(contacts):
                if is_customs and has_real_site:
                    is_selected = 1
                    confidence_score = min(max(int(confidence_score or 0), 55), 70)
                    if ai_review_result is None:
                        ai_review_result = {
                            "pass": True,
                            "score": confidence_score,
                            "reason": "customs_importer_website_pending_contact",
                            "contacts": contacts,
                        }
                else:
                    is_selected = 0
                    confidence_score = min(int(confidence_score or 0), 35)
                    if ai_review_result is None:
                        ai_review_result = {
                            "pass": False,
                            "score": confidence_score,
                            "reason": "no_reachable_contact",
                            "contacts": contacts,
                        }
                    else:
                        ai_review_result["pass"] = False
                        ai_review_result["score"] = confidence_score
                        reason = str(ai_review_result.get("reason") or "").strip()
                        if "联系方式" not in reason and "contact" not in reason.lower():
                            ai_review_result["reason"] = (reason + "；无可用联系方式").strip("；")

            email0 = (contacts.get("emails") or [None])[0]
            phone0 = (contacts.get("phones") or [None])[0]
            wa0 = (contacts.get("whatsapp") or [None])[0]

            row = DiscoveredWebsite(
                task_id=task.id,
                keyword=task.keyword,
                candidate_url=url,
                domain=domain,
                title=(f"[海关] {title}" if is_customs and title and not str(title).startswith("[海关]") else title),
                source_engine=("customs_importyeti" if is_customs else task.source_engine),
                is_platform=0,
                is_selected=is_selected,
                confidence_score=max(0, min(100, confidence_score)),
                global_rank=global_rank,
                contact_email=(str(email0)[:255] if email0 else None),
                contact_phone=(str(phone0)[:80] if phone0 else None),
                contact_whatsapp=(str(wa0)[:80] if wa0 else None),
            )
            db.add(row)
            db.flush()

            if is_selected:
                selected_count += 1

            payload = {
                "candidate_url": url,
                "domain": domain,
                "title": title,
                "description": description,
                "global_rank": global_rank,
                "is_platform": 0,
                "is_selected": is_selected,
                "confidence_score": confidence_score,
                "ai_review": ai_review_result,
                "contacts": contacts,
                "contact_email": email0,
                "contact_phone": phone0,
                "contact_whatsapp": wa0,
            }
            saved_items.append(payload)

            if index % 5 == 0:
                if hasattr(task, "latest_message"):
                    task.latest_message = f"正在审核候选站：已选中 {selected_count}/{target_count} 家"
                if hasattr(task, "progress_percent"):
                    task.progress_percent = min(90, 55 + int(selected_count / max(target_count, 1) * 35))
                db.commit()

        if hasattr(task, "status"):
            task.status = "completed"
        if hasattr(task, "current_step"):
            task.current_step = "discovery_finished"
        if hasattr(task, "progress_percent"):
            task.progress_percent = 90
        if hasattr(task, "latest_message"):
            customs_note = ""
            if include_customs:
                customs_note = f"；海关 {customs_meta.get('count') or 0} 家"
                if customs_meta.get("message") and not customs_meta.get("success"):
                    customs_note += f"（{customs_meta.get('message')}）"
            task.latest_message = f"候选审核完成：选中 {selected_count} 家{customs_note}，准备抓取官网"
        if hasattr(task, "total_found"):
            task.total_found = len(saved_items)
        db.commit()

        return {
            "task_id": task.id,
            "keyword": task.keyword,
            "source_engine": active_engine,
            "total": len(saved_items),
            "selected": selected_count,
            "results": saved_items,
            "runtime_seconds": round(time.time() - task_start, 2),
            "total_pages_scanned": total_pages_scanned,
            "candidate_domains_count": len(candidates),
            "ai_reviews_used": ai_reviews_used,
            "customs": customs_meta,
            "budget": {
                "target_count": target_count,
                "max_candidates": max_candidates,
                "max_search_pages": max_total_pages,
                "max_ai_reviews": max_ai_reviews,
                "include_ecommerce": include_ecommerce,
                "include_customs": include_customs,
                "customs_markets": customs_markets,
            },
        }
    except Exception as exc:
        if hasattr(task, "status"):
            task.status = "failed"
        if hasattr(task, "current_step"):
            task.current_step = "failed"
        if hasattr(task, "error_message"):
            task.error_message = str(exc)
        if hasattr(task, "latest_message"):
            task.latest_message = f"任务失败：{str(exc)[:180]}"
        db.commit()
        raise
