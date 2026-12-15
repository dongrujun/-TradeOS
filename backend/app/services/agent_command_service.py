from __future__ import annotations

import re
from typing import Any

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.enterprise_db import enterprise_mode_enabled, open_enterprise_session
from app.core.request_context import get_company_code, set_company_code
from app.models.discovery_task import DiscoveryTask
from app.models.discovered_website import DiscoveredWebsite
from app.modules.outreach.engine.business_profile_manager import load_business_profile
from app.services.agent_discovery_service import discover_customers_by_keyword
from app.services.llm_command_parser import llm_parse_user_command


def _open_task_session(company_code: str | None = None):
    """Background tasks must reopen the same enterprise DB as the HTTP request."""
    code = (company_code or get_company_code() or "").strip()
    if enterprise_mode_enabled():
        if not code:
            raise RuntimeError("企业独库模式下后台任务缺少 company_code")
        set_company_code(code)
        return open_enterprise_session(code)
    return SessionLocal()


COUNTRY_MAP = {
    "india": "India", "印度": "India",
    "indonesia": "Indonesia", "印尼": "Indonesia", "印度尼西亚": "Indonesia",
    "vietnam": "Vietnam", "越南": "Vietnam",
    "thailand": "Thailand", "泰国": "Thailand",
    "malaysia": "Malaysia", "马来西亚": "Malaysia",
    "singapore": "Singapore", "新加坡": "Singapore",
    "philippines": "Philippines", "菲律宾": "Philippines",
    "japan": "Japan", "日本": "Japan",
    "south korea": "South Korea", "韩国": "South Korea",
    "germany": "Germany", "德国": "Germany",
    "france": "France", "法国": "France",
    "italy": "Italy", "意大利": "Italy",
    "spain": "Spain", "西班牙": "Spain",
    "poland": "Poland", "波兰": "Poland",
    "netherlands": "Netherlands", "荷兰": "Netherlands",
    "united kingdom": "United Kingdom", "uk": "United Kingdom", "英国": "United Kingdom",
    "united states": "United States", "usa": "United States", "us": "United States", "美国": "United States",
    "canada": "Canada", "加拿大": "Canada",
    "mexico": "Mexico", "墨西哥": "Mexico",
    "brazil": "Brazil", "巴西": "Brazil",
    "turkey": "Turkey", "土耳其": "Turkey",
    "saudi arabia": "Saudi Arabia", "沙特": "Saudi Arabia",
    "uae": "United Arab Emirates", "united arab emirates": "United Arab Emirates", "阿联酋": "United Arab Emirates",
    "egypt": "Egypt", "埃及": "Egypt",
    "south africa": "South Africa", "南非": "South Africa",
    "australia": "Australia", "澳大利亚": "Australia",
}

SOURCE_ENGINE_MAP = {
    "google": "google",
    "brightdata": "brightdata",
    "mock": "mock",
}

PRODUCT_KEYWORD_MAP = {
    "柴油发电机": ["diesel generator", "genset"],
    "发电机": ["generator", "generator set"],
    "纺织": ["textile", "fabric"],
    "面料": ["fabric", "textile material"],
    "汽配": ["auto parts", "automotive components"],
    "五金": ["hardware", "metal products"],
    "塑料": ["plastic products", "polymer products"],
    "化工": ["chemical products", "chemical materials"],
    "电子": ["electronics", "electronic components"],
    "服装": ["apparel", "garments"],
    "宠物用品": ["pet supplies", "pet accessories"],
    "家具": ["furniture", "home furniture"],
    "办公家具": ["office furniture", "office chairs"],
    "包装设备": ["packaging equipment", "packaging machinery"],
    "包装": ["packaging", "packaging materials"],
    "包装盒": ["packaging boxes", "gift boxes"],
    "机械": ["industrial machinery", "machinery"],
    "机械设备": ["industrial machinery", "industrial equipment"],
    "制药设备": ["pharmaceutical equipment", "pharmaceutical machinery"],
    "灌装设备": ["filling machine", "filling equipment"],
    "包装机械": ["packaging machinery", "packaging machine"],
    "户外用品": ["outdoor products", "camping gear"],
    "家居用品": ["homeware", "household products"],
    "厨房用品": ["kitchenware", "cookware"],
    "灯具": ["lighting products", "LED lighting"],
    "文具": ["stationery", "office supplies"],
    "玩具": ["toys", "educational toys"],
}

BUYER_TYPE_RULES = {
    "经销商": "distributor", "distributor": "distributor",
    "进口商": "importer", "importer": "importer",
    "批发商": "wholesaler", "wholesaler": "wholesaler",
    "零售商": "retailer", "retailer": "retailer",
    "品牌商": "brand owner", "brand owner": "brand owner",
    "采购商": "buyer", "采购": "buyer", "buyer": "buyer",
    "终端工厂": "end-user manufacturer", "终端制造商": "end-user manufacturer",
    "生产企业": "end-user manufacturer", "manufacturer": "end-user manufacturer",
    "工程公司": "engineering company", "engineering company": "engineering company",
    "承包商": "contractor", "contractor": "contractor",
    "制药厂": "pharmaceutical manufacturer",
    "食品厂": "food manufacturer",
    "医院": "hospital", "诊所": "clinic",
    "连锁店": "retail chain",
}


def _normalize_text(text: str) -> str:
    text = (text or "").strip()
    text = text.replace("官 网", "官网").replace("领 英", "领英")
    text = re.sub(r"[，。！？；：、（）()\[\]【】]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _unique(items: list[str], limit: int = 12) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        value = str(item or "").strip()
        if not value:
            continue
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
        if len(result) >= limit:
            break
    return result


def _clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except Exception:
        number = default
    return max(minimum, min(maximum, number))


def _extract_countries(message: str) -> list[str]:
    lower = message.lower()
    matches: list[str] = []
    occupied_spans: list[tuple[int, int]] = []

    for key, value in sorted(COUNTRY_MAP.items(), key=lambda item: len(item[0]), reverse=True):
        key_lower = key.lower()
        pattern = rf"\b{re.escape(key_lower)}\b" if re.fullmatch(r"[a-z ]+", key_lower) else re.escape(key_lower)
        for match in re.finditer(pattern, lower):
            span = match.span()
            if any(span[0] < used_end and used_start < span[1] for used_start, used_end in occupied_spans):
                continue
            occupied_spans.append(span)
            matches.append(value)
            break
    return _unique(matches, limit=8)


def _extract_source_engine(message: str) -> str:
    lower = message.lower()
    for key, value in SOURCE_ENGINE_MAP.items():
        if key in lower:
            return value
    return ""  # empty → enterprise primary at create time


def _apply_enterprise_discovery_defaults(
    db: Session,
    parsed: dict[str, Any],
) -> dict[str, Any]:
    """Fill source_engine / budget from trade_discovery_settings when missing."""
    from app.services.discovery_settings_service import (
        get_discovery_settings,
        merge_requirements_with_settings,
        resolve_engine_chain,
    )

    try:
        cfg = get_discovery_settings(db)
    except Exception:
        cfg = None

    out = dict(parsed or {})
    engine = str(out.get("source_engine") or "").strip().lower()
    if engine in ("", "mock", "auto", "default"):
        chain = resolve_engine_chain(cfg)
        out["source_engine"] = chain[0] if chain else "dataforseo"
    out["requirements"] = merge_requirements_with_settings(
        out.get("requirements") if isinstance(out.get("requirements"), dict) else {},
        cfg,
    )
    return out




def _configured_product_names() -> list[str]:
    try:
        profile = load_business_profile()
        products = profile.get("products") or []
        names = [str(item.get("name") or "").strip() for item in products if isinstance(item, dict)]
        return [name for name in names if name and name != "请填写主营产品"]
    except Exception:
        return []


def _business_brain_defaults() -> dict[str, Any]:
    try:
        profile = load_business_profile()
        return profile if isinstance(profile, dict) else {}
    except Exception:
        return {}


def _configured_target_markets() -> list[str]:
    profile = _business_brain_defaults()
    return _unique([str(x) for x in profile.get("target_markets") or []], limit=8)


def _configured_product_search_terms(product_names: list[str]) -> list[str]:
    profile = _business_brain_defaults()
    products = profile.get("products") or []
    wanted = {str(x).strip().lower() for x in product_names if str(x).strip()}
    terms: list[str] = []
    for item in products:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if wanted and name.lower() not in wanted:
            continue
        terms.extend([name, *(item.get("aliases") or []), *(item.get("applications") or [])])
    return _unique([str(x) for x in terms], limit=16)


def _configured_negative_filter() -> str:
    base = [
        "alibaba", "made-in-china", "globalsources", "amazon", "ebay",
        "directory", "marketplace", "jobs", "careers", "wikipedia", "news",
    ]
    profile = _business_brain_defaults()
    base.extend(profile.get("excluded_company_types") or [])
    base.extend(profile.get("excluded_keywords") or [])
    tokens: list[str] = []
    for item in _unique([str(x) for x in base], limit=30):
        token = re.sub(r"[^a-zA-Z0-9_-]+", "-", item.strip()).strip("-")
        if token:
            tokens.append(f"-{token}")
    return " ".join(tokens)

def _extract_products(message: str) -> list[str]:
    hits: list[str] = []
    occupied_spans: list[tuple[int, int]] = []

    for key, values in sorted(PRODUCT_KEYWORD_MAP.items(), key=lambda item: len(item[0]), reverse=True):
        for match in re.finditer(re.escape(key), message, flags=re.I):
            span = match.span()
            if any(span[0] < used_end and used_start < span[1] for used_start, used_end in occupied_spans):
                continue
            occupied_spans.append(span)
            hits.extend(values)
            break
    return _unique(hits, limit=8)


def _extract_buyer_types(message: str) -> list[str]:
    lower = message.lower()
    hits: list[str] = []
    for key, value in sorted(BUYER_TYPE_RULES.items(), key=lambda item: len(item[0]), reverse=True):
        if key.lower() in lower:
            hits.append(value)
    if hits:
        return _unique(hits, limit=8)

    try:
        profile = load_business_profile()
        defaults = profile.get("preferred_buyer_types") or []
        if defaults:
            return _unique([str(x) for x in defaults], limit=4)
    except Exception:
        pass
    return ["distributor", "importer", "end-user manufacturer"]


def _extract_target_count(message: str) -> int:
    patterns = [
        r"(\d{1,3})\s*(?:家|个客户|条线索|companies|company|leads)",
        r"(?:找|寻找|搜索|输出|需要)\s*(\d{1,3})(?![a-zA-Z0-9])",
    ]
    for pattern in patterns:
        for raw in re.findall(pattern, message, flags=re.I):
            number = int(raw)
            if 5 <= number <= 200:
                return number
    return 30


def _extract_requirements(message: str) -> dict[str, Any]:
    lower = message.lower()
    target_count = _extract_target_count(message)
    include_ecommerce = any(
        k in message or k in lower
        for k in (
            "电商",
            "亚马逊",
            "amazon",
            "ebay",
            "etsy",
            "shopify",
            "shopee",
            "lazada",
            "平台卖家",
            "marketplace",
        )
    )
    from app.services.customs_buyer_discovery_service import infer_markets_from_text

    customs_markets = infer_markets_from_text(message)
    include_customs = bool(customs_markets) or any(
        k in message or k in lower
        for k in (
            "海关",
            "进口记录",
            "提单",
            "importyeti",
            "customs",
            "bill of lading",
            "hs编码",
            "hs code",
            "hts",
        )
    )
    if include_customs and not customs_markets:
        customs_markets = ["us"]
    return {
        "require_website": True,
        "require_linkedin": ("领英" in message) or ("linkedin" in lower),
        "require_email": ("邮箱" in message) or ("email" in lower),
        "require_phone": ("电话" in message) or ("phone" in lower) or ("whatsapp" in lower),
        "include_ecommerce": include_ecommerce,
        "include_customs": include_customs,
        "customs_markets": customs_markets,
        "target_count": target_count,
        "max_candidates": max(60, min(500, target_count * 4)),
        "max_search_pages": max(6, min(40, (target_count + 4) // 5)),
        "max_ai_reviews": max(20, min(300, target_count * 2)),
    }


def _fallback_product_from_message(message: str) -> str:
    cleaned = message
    stop_phrases = [
        "帮我找", "请帮我找", "寻找", "搜索", "客户", "潜在客户", "独立站", "官网",
        "经销商", "进口商", "批发商", "零售商", "采购商", "制药厂", "工厂",
    ]
    for phrase in stop_phrases:
        cleaned = cleaned.replace(phrase, " ")
    for country_alias in COUNTRY_MAP:
        cleaned = re.sub(re.escape(country_alias), " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\b\d{1,3}\b", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned:
        return cleaned[:80]
    configured = _configured_product_names()
    return configured[0] if configured else ""


def _build_keyword(
    message: str,
    products: list[str],
    buyer_types: list[str],
    target_countries: list[str],
) -> str:
    location = target_countries[0] if target_countries else ""
    product_terms = products[:2] or [_fallback_product_from_message(message)]
    role_terms = buyer_types[:2]
    parts = [location, *product_terms, *role_terms]
    return re.sub(r"\s+", " ", " ".join([p for p in parts if p])).strip() or message


def _rule_parse_user_command(message: str) -> dict[str, Any]:
    message = _normalize_text(message)
    countries = _extract_countries(message)
    if not countries:
        countries = _configured_target_markets()
    products = _extract_products(message)
    if not products:
        inferred = _fallback_product_from_message(message)
        products = [inferred] if inferred else _configured_product_names()
    buyer_types = _extract_buyer_types(message)
    requirements = _extract_requirements(message)
    keyword = _build_keyword(message, products, buyer_types, countries)

    return {
        "intent": "discover_customers",
        "raw_message": message,
        "country": countries[0] if countries else None,
        "target_countries": countries,
        "our_products": products,
        "industry_keywords": products,
        "buyer_types": buyer_types,
        "company_type_rule": " ".join(buyer_types),
        "source_engine": _extract_source_engine(message) or "dataforseo",
        "requirements": requirements,
        "search_config": {
            "expanded_keywords": _configured_product_search_terms(products) or products,
            "buyer_role_terms": buyer_types,
            "negative_filter": _configured_negative_filter(),
            "start_index": 0,
            "search_mode": "balanced",
        },
        "keyword": keyword,
        "parse_mode": "rule",
    }


def _normalize_requirements(requirements: Any, message: str | None = None) -> dict[str, Any]:
    requirements = requirements if isinstance(requirements, dict) else {}
    target_count = _clamp_int(requirements.get("target_count"), 30, 5, 200)
    from app.services.customs_buyer_discovery_service import normalize_customs_markets

    include_ecommerce = bool(requirements.get("include_ecommerce", False))
    customs_markets = normalize_customs_markets(requirements.get("customs_markets"))
    include_customs = bool(requirements.get("include_customs", False)) or bool(customs_markets)
    if message and (not include_ecommerce or not include_customs):
        hinted = _extract_requirements(message)
        include_ecommerce = include_ecommerce or bool(hinted.get("include_ecommerce"))
        if not customs_markets:
            customs_markets = normalize_customs_markets(hinted.get("customs_markets"))
        include_customs = include_customs or bool(hinted.get("include_customs")) or bool(customs_markets)
    if include_customs and not customs_markets:
        customs_markets = ["us"]
    return {
        "require_website": bool(requirements.get("require_website", True)),
        "require_linkedin": bool(requirements.get("require_linkedin", False)),
        "require_email": bool(requirements.get("require_email", False)),
        "require_phone": bool(requirements.get("require_phone", False)),
        "include_ecommerce": include_ecommerce,
        "include_customs": include_customs,
        "customs_markets": customs_markets,
        "target_count": target_count,
        "max_candidates": _clamp_int(requirements.get("max_candidates"), max(60, target_count * 4), 20, 500),
        "max_search_pages": _clamp_int(requirements.get("max_search_pages"), 12, 1, 80),
        "max_ai_reviews": _clamp_int(requirements.get("max_ai_reviews"), max(20, target_count * 2), 0, 300),
    }


def _normalize_llm_result(message: str, llm_result: dict[str, Any]) -> dict[str, Any]:
    target_countries = _unique([str(x) for x in llm_result.get("target_countries") or []], limit=8)
    if not target_countries and llm_result.get("country"):
        target_countries = [str(llm_result.get("country")).strip()]
    if not target_countries:
        target_countries = _configured_target_markets()

    products = _unique([str(x) for x in llm_result.get("our_products") or []], limit=8)
    industry_keywords = _unique([str(x) for x in llm_result.get("industry_keywords") or []], limit=12)
    if not products:
        fallback = _fallback_product_from_message(message)
        products = industry_keywords or ([fallback] if fallback else _configured_product_names())
    if not industry_keywords:
        industry_keywords = products

    buyer_types = _unique([str(x) for x in llm_result.get("buyer_types") or llm_result.get("company_types") or []], limit=8)
    if not buyer_types:
        buyer_types = _extract_buyer_types(message)

    search_config = llm_result.get("search_config") if isinstance(llm_result.get("search_config"), dict) else {}
    search_config = {
        "expanded_keywords": _unique(
            [str(x) for x in search_config.get("expanded_keywords") or _configured_product_search_terms(products)],
            limit=16,
        ),
        "buyer_role_terms": _unique([str(x) for x in search_config.get("buyer_role_terms") or buyer_types], limit=8),
        "negative_filter": str(search_config.get("negative_filter") or _configured_negative_filter()),
        "start_index": _clamp_int(search_config.get("start_index"), 0, 0, 100),
        "search_mode": str(search_config.get("search_mode") or "balanced").strip().lower(),
    }

    keyword = _build_keyword(message, products, buyer_types, target_countries)
    return {
        "intent": str(llm_result.get("intent") or "discover_customers"),
        "raw_message": message,
        "country": target_countries[0] if target_countries else None,
        "target_countries": target_countries,
        "our_products": products,
        "industry_keywords": industry_keywords,
        "buyer_types": buyer_types,
        "company_type_rule": " ".join(buyer_types),
        "source_engine": str(llm_result.get("source_engine") or "dataforseo").strip().lower(),
        "requirements": _normalize_requirements(llm_result.get("requirements"), message=message),
        "search_config": search_config,
        "keyword": keyword,
        "parse_mode": "llm",
    }


def parse_user_command(message: str) -> dict[str, Any]:
    message = _normalize_text(message)
    try:
        llm_result = llm_parse_user_command(message)
        normalized = _normalize_llm_result(message, llm_result)
        if normalized.get("keyword"):
            return normalized
    except Exception:
        pass
    return _rule_parse_user_command(message)


def _default_requirements() -> dict[str, Any]:
    return {
        "require_website": True,
        "require_linkedin": False,
        "require_email": False,
        "require_phone": False,
        "include_ecommerce": False,
        "include_customs": False,
        "customs_markets": [],
        "target_count": 30,
        "max_candidates": 120,
        "max_search_pages": 12,
        "max_ai_reviews": 60,
    }


def _serialize_discovery_task(task: DiscoveryTask) -> dict[str, Any]:
    return {
        "id": task.id,
        "keyword": getattr(task, "keyword", None),
        "country": getattr(task, "country", None),
        "source_engine": getattr(task, "source_engine", None),
        "status": getattr(task, "status", None),
        "current_step": getattr(task, "current_step", None),
        "progress_percent": getattr(task, "progress_percent", 0),
        "latest_message": getattr(task, "latest_message", None),
        "total_found": getattr(task, "total_found", 0),
        "total_parsed": getattr(task, "total_parsed", 0),
        "total_built": getattr(task, "total_built", 0),
        "error_message": getattr(task, "error_message", None),
        "is_archived": getattr(task, "is_archived", False),
        "created_at": getattr(task, "created_at", None),
        "updated_at": getattr(task, "updated_at", None),
    }


def _update_task_progress(
    db: Session,
    task_id: int,
    *,
    status: str | None = None,
    current_step: str | None = None,
    progress_percent: int | None = None,
    latest_message: str | None = None,
    total_found: int | None = None,
    total_parsed: int | None = None,
    total_built: int | None = None,
    error_message: str | None = None,
) -> None:
    task = db.query(DiscoveryTask).filter(DiscoveryTask.id == task_id).first()
    if not task:
        return

    if status is not None:
        task.status = status
    if current_step is not None:
        task.current_step = current_step
    if progress_percent is not None:
        task.progress_percent = progress_percent
    if latest_message is not None:
        task.latest_message = latest_message
    if total_found is not None:
        task.total_found = total_found
    if total_parsed is not None:
        task.total_parsed = total_parsed
    if total_built is not None:
        task.total_built = total_built
    if error_message is not None:
        task.error_message = error_message

    db.commit()


def _create_discovery_task(db: Session, parsed: dict[str, Any]) -> DiscoveryTask:
    parsed = _apply_enterprise_discovery_defaults(db, parsed)
    task = DiscoveryTask(
        keyword=parsed["keyword"],
        country=parsed["country"],
        source_engine=parsed["source_engine"],
        status="queued",
        current_step="queued",
        progress_percent=0,
        latest_message="任务已创建，等待执行",
        is_archived=False,
    )
    if hasattr(task, "start_index"):
        task.start_index = int((parsed.get("search_config") or {}).get("start_index", 0) or 0)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _run_discovery_task(
    task_id: int,
    parsed: dict[str, Any],
    company_code: str | None = None,
) -> None:
    db = _open_task_session(company_code or parsed.get("company_code"))
    try:
        parsed = _apply_enterprise_discovery_defaults(db, parsed)
        eng = parsed.get("source_engine") or "dataforseo"
        _update_task_progress(
            db=db,
            task_id=task_id,
            status="running",
            current_step="preparing",
            progress_percent=5,
            latest_message=f"正在准备海外买家搜索任务（引擎 {eng}）",
        )
        _update_task_progress(
            db=db,
            task_id=task_id,
            status="running",
            current_step="searching",
            progress_percent=20,
            latest_message=f"正在通过 {eng} 搜索并审核海外买家独立站",
        )

        result = discover_customers_by_keyword(
            db=db,
            keyword=parsed["keyword"],
            country=parsed.get("country"),
            source_engine=eng,
            requirements=parsed.get("requirements", {}),
            existing_task_id=task_id,
            parsed_config=parsed,
        )
        if isinstance(result, dict) and result.get("error"):
            raise RuntimeError(str(result["error"]))

        task = db.query(DiscoveryTask).filter(DiscoveryTask.id == task_id).first()
        if task:
            db.refresh(task)

        total_found = max(
            int(getattr(task, "total_found", 0) or 0),
            int((result or {}).get("total_found", 0) or 0),
            int((result or {}).get("trade_discovered_websites", 0) or 0),
        )
        total_parsed = max(
            int(getattr(task, "total_parsed", 0) or 0),
            int((result or {}).get("total_parsed", 0) or 0),
        )
        total_built = max(
            int(getattr(task, "total_built", 0) or 0),
            int((result or {}).get("total_built", 0) or 0),
            int((result or {}).get("created_customers", 0) or 0),
        )

        _update_task_progress(
            db=db,
            task_id=task_id,
            status="running",
            current_step="saving",
            progress_percent=90,
            latest_message=f"正在整理结果：发现 {total_found} / 解析 {total_parsed} / 入库 {total_built}",
            total_found=total_found,
            total_parsed=total_parsed,
            total_built=total_built,
        )
        _update_task_progress(
            db=db,
            task_id=task_id,
            status="success",
            current_step="finished",
            progress_percent=100,
            latest_message=f"任务完成：发现 {total_found} / 解析 {total_parsed} / 入库 {total_built}",
            total_found=total_found,
            total_parsed=total_parsed,
            total_built=total_built,
        )
    except Exception as exc:
        _update_task_progress(
            db=db,
            task_id=task_id,
            status="failed",
            current_step="failed",
            progress_percent=100,
            latest_message="任务执行失败",
            error_message=str(exc),
        )
    finally:
        db.close()

def submit_agent_command(
    db: Session,
    message: str,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    parsed = parse_user_command(message)

    if parsed["intent"] != "discover_customers":
        raise ValueError("当前仅支持 discover_customers 指令")

    company_code = (get_company_code() or "").strip()
    if company_code:
        parsed = {**parsed, "company_code": company_code}

    task = _create_discovery_task(db=db, parsed=parsed)
    background_tasks.add_task(_run_discovery_task, task.id, parsed, company_code)

    return {
        "message": "指令解析成功，任务已创建",
        "parsed_command": parsed,
        "execution_result": {
            "task_id": task.id,
            "status": task.status,
            "current_step": task.current_step,
            "progress_percent": task.progress_percent,
            "latest_message": task.latest_message,
        },
    }


def get_discovery_task_summary(db: Session) -> dict[str, Any]:
    base_query = db.query(DiscoveryTask).filter(DiscoveryTask.is_archived == 0)

    total = base_query.count()
    queued = base_query.filter(DiscoveryTask.status == "queued").count()
    running = base_query.filter(DiscoveryTask.status == "running").count()
    success = base_query.filter(DiscoveryTask.status.in_(["success", "completed"])).count()
    failed = base_query.filter(DiscoveryTask.status == "failed").count()

    return {
        "total": total,
        "queued": queued,
        "running": running,
        "success": success,
        "failed": failed,
    }


def get_discovery_task_list(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
) -> dict[str, Any]:
    query = db.query(DiscoveryTask).filter(DiscoveryTask.is_archived == 0)

    if status:
        query = query.filter(DiscoveryTask.status == status)

    total = query.count()
    rows = (
        query.order_by(DiscoveryTask.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    total_pages = (total + page_size - 1) // page_size if total else 0

    return {
        "list": [_serialize_discovery_task(task) for task in rows],
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        },
    }




def _website_has_contact(row: DiscoveredWebsite) -> bool:
    return bool(
        (getattr(row, "contact_email", None) or "").strip()
        or (getattr(row, "contact_phone", None) or "").strip()
        or (getattr(row, "contact_whatsapp", None) or "").strip()
    )


def _serialize_discovered_company(row: DiscoveredWebsite) -> dict[str, Any]:
    email = (getattr(row, "contact_email", None) or "").strip() or None
    phone = (getattr(row, "contact_phone", None) or "").strip() or None
    whatsapp = (getattr(row, "contact_whatsapp", None) or "").strip() or None
    return {
        "id": row.id,
        "domain": getattr(row, "domain", "") or "",
        "title": getattr(row, "title", "") or "",
        "candidate_url": getattr(row, "candidate_url", "") or "",
        "is_selected": int(getattr(row, "is_selected", 0) or 0),
        "confidence_score": int(getattr(row, "confidence_score", 0) or 0),
        "contact_email": email,
        "contact_phone": phone,
        "contact_whatsapp": whatsapp,
        "has_contact": bool(email or phone or whatsapp),
        "created_at": str(getattr(row, "created_at", "") or ""),
    }


def _get_recent_discovered_companies(db: Session, task_id: int, limit: int = 20) -> list[dict[str, Any]]:
    rows = (
        db.query(DiscoveredWebsite)
        .filter(DiscoveredWebsite.task_id == task_id)
        .order_by(DiscoveredWebsite.id.desc())
        .limit(max(limit * 3, 60))
        .all()
    )

    # Prefer selected + reachable contact first for chat delivery.
    rows_sorted = sorted(
        rows,
        key=lambda r: (
            0 if _website_has_contact(r) else 1,
            0 if int(getattr(r, "is_selected", 0) or 0) == 1 else 1,
            -int(getattr(r, "confidence_score", 0) or 0),
            -int(getattr(r, "id", 0) or 0),
        ),
    )
    return [_serialize_discovered_company(row) for row in rows_sorted[:limit]]


def get_discovery_task_detail(db: Session, task_id: int) -> dict[str, Any]:
    task = (
        db.query(DiscoveryTask)
        .filter(
            DiscoveryTask.id == task_id,
            DiscoveryTask.is_archived == 0,
        )
        .first()
    )
    if not task:
        raise ValueError(f"任务不存在: task_id={task_id}")

    discovered_count = (
        db.query(DiscoveredWebsite)
        .filter(DiscoveredWebsite.task_id == task_id)
        .count()
    )
    selected_count = (
        db.query(DiscoveredWebsite)
        .filter(
            DiscoveredWebsite.task_id == task_id,
            DiscoveredWebsite.is_selected == 1,
        )
        .count()
    )

    companies = _get_recent_discovered_companies(
        db=db,
        task_id=task_id,
        limit=30,
    )
    contact_leads = [c for c in companies if c.get("has_contact")]

    data = _serialize_discovery_task(task)
    data["total_found"] = max(int(data.get("total_found") or 0), discovered_count)
    data["total_parsed"] = max(int(data.get("total_parsed") or 0), selected_count)
    data["recent_discovered_companies"] = companies
    data["contact_leads"] = contact_leads
    data["contact_lead_count"] = len(contact_leads)
    if discovered_count and not data.get("latest_message"):
        data["latest_message"] = (
            f"候选站累计 {discovered_count} 个，可联系 {len(contact_leads)} 家"
        )
    return data



def force_fail_discovery_task(db: Session, task_id: int, reason: str | None = None) -> dict[str, Any]:
    """
    强制终止卡住的发现任务。
    用于前端任务长期停在 running / queued / searching 时，释放前端继续下任务。
    """
    task = (
        db.query(DiscoveryTask)
        .filter(
            DiscoveryTask.id == task_id,
            DiscoveryTask.is_archived == 0,
        )
        .first()
    )

    if not task:
        raise ValueError(f"任务不存在: task_id={task_id}")

    if task.status in ("success", "completed"):
        return {
            "task_id": task.id,
            "status": task.status,
            "message": "任务已完成，无需终止",
        }

    task.status = "failed"
    task.current_step = "failed"
    task.progress_percent = 100
    task.latest_message = "任务已手动终止，可重新下发新任务"
    task.error_message = reason or "manual force stop"
    db.commit()

    return {
        "task_id": task.id,
        "status": task.status,
        "message": "任务已强制终止",
    }



def delete_discovery_task(db: Session, task_id: int) -> dict[str, Any]:
    task = (
        db.query(DiscoveryTask)
        .filter(
            DiscoveryTask.id == task_id,
            DiscoveryTask.is_archived == 0,
        )
        .first()
    )

    if not task:
        raise ValueError(f"任务不存在: task_id={task_id}")

    if task.status == "running":
        raise ValueError("运行中的任务不能删除，请先等待完成")

    task.is_archived = True
    task.latest_message = "任务已删除"
    db.commit()

    return {
        "task_id": task.id,
        "message": "任务已删除",
    }


def retry_discovery_task(
    db: Session,
    task_id: int,
    background_tasks: BackgroundTasks,
) -> dict[str, Any]:
    task = (
        db.query(DiscoveryTask)
        .filter(
            DiscoveryTask.id == task_id,
            DiscoveryTask.is_archived == 0,
        )
        .first()
    )

    if not task:
        raise ValueError(f"任务不存在: task_id={task_id}")

    if task.status == "running":
        raise ValueError("运行中的任务不能重试")

    task.status = "queued"
    task.current_step = "queued"
    task.progress_percent = 0
    task.latest_message = "任务已重试，等待执行"
    task.error_message = None
    task.total_found = 0
    task.total_parsed = 0
    task.total_built = 0
    db.commit()

    company_code = (get_company_code() or "").strip()
    parsed = _apply_enterprise_discovery_defaults(
        db,
        {
            "keyword": task.keyword,
            "country": task.country,
            "source_engine": task.source_engine or "",
            "requirements": _default_requirements(),
            "company_code": company_code,
        },
    )

    background_tasks.add_task(_run_discovery_task, task.id, parsed, company_code)

    return {
        "task_id": task.id,
        "status": task.status,
        "message": "任务已重新加入执行队列",
    }
