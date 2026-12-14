"""Optional customs-importer discovery (multi-market, tenant-selectable).

Today: ImportYeti US + Mexico. Future providers (e.g. Volza) register in MARKET_CATALOG.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any
from urllib.parse import urlparse

import httpx

logger = logging.getLogger("HX TradeOS")

IMPORTYETI_BASE = "https://data.importyeti.com/v1.0"
PUBLIC_COMPANY_BASE = "https://www.importyeti.com"
# Apply / view portal (Key lives under My Account → Settings → API Credits Settings)
IMPORTYETI_APPLY_URL = "https://www.importyeti.com/yeti-api"
IMPORTYETI_ACCOUNT_URL = "https://www.importyeti.com/login"
IMPORTYETI_DOCS_URL = "https://docs.importyeti.com/docs/getting-started"

# Extension point: add markets / providers without rewriting callers.
MARKET_CATALOG: dict[str, dict[str, Any]] = {
    "us": {
        "id": "us",
        "label": "美国进口商",
        "country": "United States",
        "provider": "importyeti",
        "endpoint": f"{IMPORTYETI_BASE}/powerquery/us-import/companies",
        "requires_env": "IMPORTYETI_API_KEY",
        "billing_hint": "海关查询按 ImportYeti 积分扣费，与 SERP 搜索页分开计量",
    },
    "mx": {
        "id": "mx",
        "label": "墨西哥进口商",
        "country": "Mexico",
        "provider": "importyeti",
        "endpoint": f"{IMPORTYETI_BASE}/powerquery/mx-import/companies",
        "requires_env": "IMPORTYETI_API_KEY",
        "billing_hint": "海关查询按 ImportYeti 积分扣费，与 SERP 搜索页分开计量",
    },
    # Future example (not enabled until provider wired):
    # "de": {"id": "de", "label": "德国", "provider": "volza", "requires_env": "VOLZA_API_KEY", "enabled": False},
}

ALLOWED_MARKETS = tuple(MARKET_CATALOG.keys())


def _api_key() -> str:
    """Prefer ERP 找客户平台配置；本地 .env 仅作兜底。"""
    env_key = (os.getenv("IMPORTYETI_API_KEY") or "").strip()
    if env_key:
        return env_key
    try:
        from app.services.platform_serp_credentials import get_platform_serp_credentials

        iy = (get_platform_serp_credentials() or {}).get("importyeti") or {}
        return str(iy.get("apiKey") or "").strip()
    except Exception:
        return ""


def importyeti_configured() -> bool:
    return bool(_api_key())


def importyeti_portal() -> dict[str, Any]:
    """Links for settings UI: apply when no Key, account when already applied."""
    configured = importyeti_configured()
    return {
        "id": "importyeti",
        "configured": configured,
        "env": "IMPORTYETI_API_KEY",
        "billing_hint": "海关按 ImportYeti 积分计费，与 SERP 搜索页分开；未配 Key 的市场不可选",
        "apply_url": IMPORTYETI_APPLY_URL,
        "account_url": IMPORTYETI_ACCOUNT_URL,
        "docs_url": IMPORTYETI_DOCS_URL,
        "portal_url": IMPORTYETI_ACCOUNT_URL if configured else IMPORTYETI_APPLY_URL,
        "portal_label": "查看 ImportYeti 积分与 Key" if configured else "申请 ImportYeti API",
        "portal_hint": (
            "登录后：My Account → Settings → API Credits Settings 可查看 Key 与剩余积分"
            if configured
            else "打开官网申请账号；开通后到 ERP「找客户平台配置」填写 ImportYeti API Key"
        ),
    }


def provider_configured(market_id: str) -> bool:
    meta = MARKET_CATALOG.get((market_id or "").strip().lower()) or {}
    env_name = str(meta.get("requires_env") or "")
    if not env_name:
        return False
    return bool((os.getenv(env_name) or "").strip())


def list_customs_markets() -> list[dict[str, Any]]:
    """Catalog for settings UI / API."""
    rows: list[dict[str, Any]] = []
    for mid, meta in MARKET_CATALOG.items():
        configured = provider_configured(mid)
        rows.append(
            {
                "id": mid,
                "label": meta.get("label") or mid,
                "country": meta.get("country"),
                "provider": meta.get("provider"),
                "configured": configured,
                "available": configured,
                "billing_hint": meta.get("billing_hint"),
                "requires_env": meta.get("requires_env"),
            }
        )
    return rows


def normalize_customs_markets(value: Any) -> list[str]:
    """Parse 'us,mx' / list / bool-like into allowed market ids."""
    if value is None:
        return []
    if isinstance(value, bool):
        return ["us"] if value else []
    if isinstance(value, (int, float)):
        return ["us"] if int(value) else []
    if isinstance(value, list):
        raw_items = [str(x).strip().lower() for x in value]
    else:
        s = str(value).strip().lower()
        if not s or s in ("0", "false", "off", "none", "-"):
            return []
        if s in ("1", "true", "on", "yes"):
            return ["us"]
        raw_items = re.split(r"[,|;/\s]+", s)
    out: list[str] = []
    for item in raw_items:
        if item in MARKET_CATALOG and item not in out:
            out.append(item)
    return out


def markets_to_storage(markets: list[str]) -> str:
    return ",".join(normalize_customs_markets(markets))


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _pick_list_keys(items: Any) -> list[str]:
    out: list[str] = []
    if not isinstance(items, list):
        return out
    for item in items:
        if isinstance(item, dict):
            key = _clean(item.get("key"))
            if key:
                out.append(key)
        elif item:
            out.append(_clean(item))
    return list(dict.fromkeys(out))


def product_query_from_keyword(keyword: str, country: str | None = None) -> str:
    raw = _clean(keyword)
    if not raw:
        return ""
    drop = [
        "united states", "usa", "u.s.", "us", "uk", "germany", "france", "canada",
        "australia", "indonesia", "india", "brazil", "mexico", "japan",
        "distributor", "importer", "wholesaler", "dealer", "buyer", "retailer",
        "procurement", "end user", "manufacturer", "company", "contact",
        "find", "search", "海关", "进口", "电商", "亚马逊", "墨西哥",
    ]
    if country:
        drop.append(country.lower())
    text = raw
    for token in drop:
        text = re.sub(rf"\b{re.escape(token)}\b", " ", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" -")
    return text[:120]


def extract_hs_code(keyword: str) -> str | None:
    m = re.search(r"\b(\d{4,10})\b", keyword or "")
    if not m:
        return None
    code = m.group(1)
    if len(code) < 4:
        return None
    if code.startswith(("19", "20")) and len(code) == 4:
        return None
    return code


def infer_markets_from_text(message: str, country: str | None = None) -> list[str]:
    """Chat hints → markets. Needs customs intent; country alone does not open customs."""
    raw = message or ""
    text = f"{raw} {country or ''}".lower()
    has_customs = any(
        k in text
        for k in (
            "海关",
            "进口记录",
            "customs",
            "importyeti",
            "bill of lading",
            "提单",
            "hs编码",
            "hs code",
            "hts",
        )
    ) or bool(extract_hs_code(raw))
    if not has_customs:
        return []

    markets: list[str] = []
    has_mx = any(k in text for k in ("mexico", "墨西哥")) or re.search(r"\bmx\b", text)
    has_us = any(k in text for k in ("united states", "usa", "u.s.", "美国", "美进"))
    if has_mx:
        markets.append("mx")
    if has_us:
        markets.append("us")
    # Generic 海关 / customs with no country → default US
    if not markets:
        markets.append("us")
    return normalize_customs_markets(markets)


def _contacts_from_company(row: dict[str, Any]) -> dict[str, list[str]]:
    emails: list[str] = []
    phones: list[str] = []
    info = row.get("company_contact_info")
    if isinstance(info, dict):
        for e in info.get("emails") or info.get("email") or []:
            s = _clean(e)
            if s and "@" in s:
                emails.append(s)
        for p in info.get("phone_numbers") or info.get("phones") or []:
            s = _clean(p)
            if s:
                phones.append(s)
    main_phone = _clean(row.get("company_main_phone_number"))
    if main_phone:
        phones.insert(0, main_phone)
    return {
        "emails": list(dict.fromkeys(emails))[:10],
        "phones": list(dict.fromkeys(phones))[:10],
        "whatsapp": [],
    }


def _website_from_company(row: dict[str, Any]) -> str:
    sites = _pick_list_keys(row.get("company_website"))
    for site in sites:
        host = site.lower().replace("https://", "").replace("http://", "").split("/")[0]
        if host and "importyeti" not in host:
            return host
    return ""


def _candidate_from_company(
    row: dict[str, Any],
    product: str,
    *,
    market_id: str,
    market_country: str,
) -> dict[str, Any] | None:
    name = _clean(row.get("key") or row.get("company_name") or row.get("name"))
    if not name:
        return None
    link = _clean(row.get("company_link") or "")
    if link and not link.startswith("http"):
        link = PUBLIC_COMPANY_BASE + (link if link.startswith("/") else "/" + link)
    website = _website_from_company(row)
    url = ("https://" + website) if website else link
    if not url:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80]
        url = f"{PUBLIC_COMPANY_BASE}/company/{slug}" if slug else ""
    if not url:
        return None

    contacts = _contacts_from_company(row)
    shipments = row.get("doc_count") or row.get("total_shipments") or 0
    try:
        shipments_i = int(shipments)
    except Exception:
        shipments_i = 0
    country = _clean(row.get("company_country") or row.get("company_country_code") or market_country)
    addr = (_pick_list_keys(row.get("company_address")) or [""])[0]
    description = (
        f"Customs importer [{market_id}] · shipments={shipments_i} · product={product} · {country}"
        + (f" · {addr}" if addr else "")
    )
    try:
        domain = (urlparse(url).netloc or "").lower().replace("www.", "")
    except Exception:
        domain = website.lower()

    return {
        "url": url,
        "title": name,
        "description": description,
        "global_rank": None,
        "source": "customs_importyeti",
        "customs": {
            "market": market_id,
            "company_name": name,
            "shipments": shipments_i,
            "country": country,
            "company_link": link,
            "product_query": product,
            "hs_code": row.get("_hs_code"),
        },
        "contacts": contacts,
        "domain_hint": domain,
    }


def search_importers_for_market(
    *,
    market_id: str,
    product_description: str,
    hs_code: str | None = None,
    page_size: int = 20,
    start_date: str = "01/01/2022",
) -> dict[str, Any]:
    mid = (market_id or "").strip().lower()
    meta = MARKET_CATALOG.get(mid)
    if not meta:
        raise ValueError(f"不支持的海关市场: {market_id}")
    if not provider_configured(mid):
        raise ValueError(f"海关市场 {mid} 未配置 {meta.get('requires_env')}")

    product = _clean(product_description)
    params: dict[str, Any] = {
        "page_size": max(1, min(50, int(page_size or 20))),
        "start_date": start_date,
    }
    if hs_code:
        params["hs_code"] = hs_code
    if product:
        params["product_description"] = product
    if not params.get("hs_code") and not params.get("product_description"):
        raise ValueError("海关查询需要产品词或 HS 编码")

    url = str(meta["endpoint"])
    with httpx.Client(timeout=45.0) as client:
        resp = client.get(
            url,
            params=params,
            headers={"IYApiKey": _api_key(), "Accept": "application/json"},
        )
    if resp.status_code in (401, 403):
        raise ValueError(f"ImportYeti 鉴权失败 HTTP {resp.status_code}: {resp.text[:180]}")
    if resp.status_code >= 400:
        raise ValueError(f"ImportYeti({mid}) 失败 HTTP {resp.status_code}: {resp.text[:180]}")

    payload = resp.json() if resp.content else {}
    data = payload.get("data") if isinstance(payload, dict) else {}
    rows = data.get("data") if isinstance(data, dict) else []
    total = data.get("totalCompanies") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        rows = []

    candidates: list[dict[str, Any]] = []
    market_country = str(meta.get("country") or "")
    for row in rows:
        if not isinstance(row, dict):
            continue
        if hs_code:
            row = {**row, "_hs_code": hs_code}
        item = _candidate_from_company(
            row,
            product or (hs_code or ""),
            market_id=mid,
            market_country=market_country,
        )
        if item:
            candidates.append(item)

    return {
        "success": True,
        "market": mid,
        "provider": meta.get("provider"),
        "product_description": product,
        "hs_code": hs_code,
        "total_companies": total,
        "request_cost": payload.get("requestCost") if isinstance(payload, dict) else None,
        "credits_remaining": payload.get("creditsRemaining") if isinstance(payload, dict) else None,
        "candidates": candidates,
    }


def search_us_importers(**kwargs: Any) -> dict[str, Any]:
    """Backward-compatible wrapper."""
    return search_importers_for_market(market_id="us", **kwargs)


def discover_customs_buyers_for_task(
    *,
    keyword: str,
    country: str | None = None,
    markets: list[str] | str | None = None,
    max_results: int = 20,
) -> dict[str, Any]:
    """Query one or more customs markets; merge/dedupe candidates."""
    selected = normalize_customs_markets(markets)
    if not selected:
        selected = infer_markets_from_text(keyword, country) or ["us"]

    available = [m for m in selected if provider_configured(m)]
    unavailable = [m for m in selected if m not in available]
    if not available:
        missing = ",".join(
            str(MARKET_CATALOG[m].get("requires_env") or "API_KEY") for m in selected if m in MARKET_CATALOG
        )
        return {
            "success": False,
            "enabled": False,
            "markets": selected,
            "message": f"已选海关市场 {','.join(selected)}，但未配置密钥（{missing or 'IMPORTYETI_API_KEY'}）",
            "candidates": [],
            "market_results": [],
        }

    product = product_query_from_keyword(keyword, country)
    hs = extract_hs_code(keyword)
    per_market = max(5, int(max_results / max(len(available), 1)))
    all_candidates: list[dict[str, Any]] = []
    market_results: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    messages: list[str] = []

    for mid in available:
        try:
            result = search_importers_for_market(
                market_id=mid,
                product_description=product,
                hs_code=hs,
                page_size=per_market,
            )
            market_results.append(
                {
                    "market": mid,
                    "success": True,
                    "count": len(result.get("candidates") or []),
                    "total_companies": result.get("total_companies"),
                    "request_cost": result.get("request_cost"),
                }
            )
            for c in result.get("candidates") or []:
                u = str(c.get("url") or "")
                if u and u not in seen_urls:
                    seen_urls.add(u)
                    all_candidates.append(c)
            label = (MARKET_CATALOG.get(mid) or {}).get("label") or mid
            messages.append(f"{label} {len(result.get('candidates') or [])} 家")
        except Exception as exc:
            logger.warning("customs market %s failed: %s", mid, exc)
            market_results.append({"market": mid, "success": False, "message": str(exc), "count": 0})
            messages.append(f"{mid}失败")

    if unavailable:
        messages.append("未开通/无密钥: " + ",".join(unavailable))

    return {
        "success": any(r.get("success") for r in market_results),
        "enabled": True,
        "markets": available,
        "requested_markets": selected,
        "message": "；".join(messages) if messages else "海关 0 家",
        "candidates": all_candidates[: max_results * 2],
        "market_results": market_results,
        "billing_hint": "海关按 ImportYeti 积分计费，与 SERP 搜索页分开",
    }
