from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.discovered_website import DiscoveredWebsite
from app.services.discovery_ingest_service import ingest_selected_websites
from app.services.llm_command_parser import llm_parse_user_command
from app.services.website_discovery_service import create_discovery_task, run_discovery_task


CORE_NEGATIVE_FILTERS = [
    "-alibaba",
    "-made-in-china",
    "-globalsources",
    "-amazon",
    "-ebay",
    "-directory",
    "-marketplace",
    "-jobs",
    "-careers",
    "-wikipedia",
    "-news",
]

DEFAULT_BUYER_ROLE_TERMS = [
    "distributor",
    "importer",
    "wholesaler",
    "buyer",
    "end-user manufacturer",
]


def _normalize_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _unique_keep_order(items: list[str], limit: int = 12) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        item = _normalize_spaces(str(item or ""))
        if not item:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
        if len(result) >= limit:
            break
    return result


def _clean_search_term(term: str) -> str:
    term = _normalize_spaces(term)
    if not term or term.startswith("-"):
        return ""
    if len(term) > 80:
        term = term[:80].rstrip()
    return term


def _pick_products(parsed_config: dict[str, Any], fallback_keyword: str, max_items: int = 4) -> list[str]:
    search_config = parsed_config.get("search_config") or {}
    candidates: list[str] = []
    for field in ("our_products", "industry_keywords"):
        value = parsed_config.get(field)
        if isinstance(value, list):
            candidates.extend([str(x) for x in value])
    expanded = search_config.get("expanded_keywords")
    if isinstance(expanded, list):
        candidates.extend([str(x) for x in expanded[:3]])
    if not candidates and fallback_keyword:
        candidates.append(fallback_keyword)
    return _unique_keep_order([_clean_search_term(x) for x in candidates if _clean_search_term(x)], limit=max_items)


def _pick_location(parsed_config: dict[str, Any], explicit_country: str | None = None) -> str:
    if explicit_country:
        return _normalize_spaces(explicit_country)
    countries = parsed_config.get("target_countries")
    if isinstance(countries, list) and countries:
        return _normalize_spaces(str(countries[0]))
    return _normalize_spaces(str(parsed_config.get("country") or ""))


def _pick_buyer_roles(parsed_config: dict[str, Any], max_items: int = 4) -> list[str]:
    search_config = parsed_config.get("search_config") or {}
    roles: list[str] = []
    for field in ("buyer_types",):
        value = parsed_config.get(field)
        if isinstance(value, list):
            roles.extend([str(x) for x in value])
    configured_roles = search_config.get("buyer_role_terms")
    if isinstance(configured_roles, list):
        roles.extend([str(x) for x in configured_roles])
    company_type_rule = _normalize_spaces(str(parsed_config.get("company_type_rule") or ""))
    if company_type_rule and not roles:
        roles.append(company_type_rule)
    if not roles:
        roles.extend(DEFAULT_BUYER_ROLE_TERMS)
    return _unique_keep_order(roles, limit=max_items)


def _negative_terms(parsed_config: dict[str, Any]) -> list[str]:
    search_config = parsed_config.get("search_config") or {}
    configured = str(search_config.get("negative_filter") or "").split()
    return _unique_keep_order(
        [term for term in [*configured, *CORE_NEGATIVE_FILTERS] if str(term).startswith("-")],
        limit=20,
    )


def _build_compact_query(
    parsed_config: dict[str, Any],
    raw_keyword: str,
    explicit_country: str | None = None,
) -> tuple[str, int]:
    """Build a buyer-oriented query instead of a China-supplier query."""
    location = _pick_location(parsed_config, explicit_country)
    products = _pick_products(parsed_config, raw_keyword, max_items=3)
    buyer_roles = _pick_buyer_roles(parsed_config, max_items=3)
    negatives = _negative_terms(parsed_config)

    parts: list[str] = []
    if location:
        parts.append(location)
    parts.extend(products)
    parts.extend(buyer_roles)
    parts.extend(negatives)

    final_query = _normalize_spaces(" ".join(parts))
    if len(final_query) > 250:
        final_query = final_query[:250].rstrip()

    search_config = parsed_config.get("search_config") or {}
    try:
        start_index = int(search_config.get("start_index", 0) or 0)
    except Exception:
        start_index = 0
    start_index = max(0, min(100, start_index))
    return final_query, start_index


def _extract_customer_id(customer_result: Any) -> int | None:
    if not isinstance(customer_result, dict):
        return None
    for key in ("customer_id", "id"):
        value = customer_result.get(key)
        if str(value or "").isdigit():
            return int(value)
    data = customer_result.get("data")
    if isinstance(data, dict):
        for key in ("customer_id", "id"):
            value = data.get(key)
            if str(value or "").isdigit():
                return int(value)
    return None


def discover_customers_by_keyword(
    db: Session,
    keyword: str,
    country: str | None = None,
    source_engine: str = "brightdata",
    requirements: dict | None = None,
    existing_task_id: int | None = None,
    parsed_config: dict[str, Any] | None = None,
) -> dict:
    keyword = (keyword or "").strip()
    if not keyword:
        raise ValueError("keyword is required")

    if parsed_config is None:
        parsed_config = llm_parse_user_command(keyword)
    parsed_config = parsed_config or {}

    merged_requirements = dict(parsed_config.get("requirements") or {})
    merged_requirements.update(requirements or {})
    merged_requirements.setdefault("require_website", True)
    merged_requirements.setdefault("use_ai_review", True)
    merged_requirements.setdefault("ai_review_fetch_text", True)
    merged_requirements.setdefault("target_count", 30)
    merged_requirements.setdefault("max_candidates", 120)
    merged_requirements.setdefault("max_search_pages", 12)
    merged_requirements.setdefault("max_ai_reviews", 60)

    final_query, start_index = _build_compact_query(parsed_config, keyword, explicit_country=country)
    target_country = _pick_location(parsed_config, explicit_country=country) or None

    print(f"[discover] buyer-oriented query={final_query}")
    print(f"[discover] target_country={target_country}, start_index={start_index}")

    try:
        if existing_task_id:
            task_id = existing_task_id
        else:
            task_result = create_discovery_task(
                db=db,
                keyword=final_query,
                country=target_country,
                source_engine=source_engine,
                start_index=start_index,
            )
            task_id = task_result["id"]
    except Exception as exc:
        return {"error": f"任务创建失败: {exc}"}

    try:
        discovery_result = run_discovery_task(
            db=db,
            task_id=task_id,
            requirements=merged_requirements,
        )
    except Exception as exc:
        return {
            "task_id": task_id,
            "keyword": keyword,
            "country": target_country,
            "source_engine": source_engine,
            "error": f"run_discovery_task 执行失败: {exc}",
        }

    selected_websites = (
        db.query(DiscoveredWebsite)
        .filter(
            DiscoveredWebsite.task_id == task_id,
            DiscoveredWebsite.is_selected == 1,
        )
        .all()
    )
    selected_domains = [item.domain for item in selected_websites if item.domain]

    try:
        ingest_result = ingest_selected_websites(db=db, task_id=task_id)
    except Exception as exc:
        ingest_result = {
            "success_count": 0,
            "failed_count": 0,
            "parsed_count": 0,
            "built_count": 0,
            "results": [],
            "error": str(exc),
        }

    # ingest_selected_websites already performs AI enrichment and customer creation.
    # Do not run the same expensive steps a second time here.
    company_profile_ids: list[int] = []
    customer_ids: list[int] = []
    enriched_results: list[dict[str, Any]] = []
    customer_build_results: list[dict[str, Any]] = []

    for item in ingest_result.get("results", []):
        if not isinstance(item, dict) or not item.get("success"):
            continue

        profile = item.get("company_profile") if isinstance(item.get("company_profile"), dict) else {}
        profile_id = item.get("company_profile_id") or profile.get("id")
        if str(profile_id or "").isdigit():
            company_profile_ids.append(int(profile_id))

        if item.get("ai_enrich"):
            enriched_results.append({
                "company_profile_id": int(profile_id) if str(profile_id or "").isdigit() else None,
                "success": True,
                "data": item.get("ai_enrich"),
            })
        elif item.get("ai_enrich_error"):
            enriched_results.append({
                "company_profile_id": int(profile_id) if str(profile_id or "").isdigit() else None,
                "success": False,
                "error": item.get("ai_enrich_error"),
            })

        customer_result = item.get("customer")
        customer_id = _extract_customer_id(customer_result)
        if customer_id:
            customer_ids.append(customer_id)
            customer_build_results.append({
                "company_profile_id": int(profile_id) if str(profile_id or "").isdigit() else None,
                "success": True,
                "data": customer_result,
            })

    company_profile_ids = list(dict.fromkeys(company_profile_ids))
    customer_ids = list(dict.fromkeys(customer_ids))

    customer_rows: list[Customer] = []
    if customer_ids:
        customer_rows = (
            db.query(Customer)
            .filter(Customer.id.in_(customer_ids))
            .order_by(Customer.id.desc())
            .all()
        )

    customers_preview = [
        {
            "id": row.id,
            "company_name": row.company_name,
            "website": getattr(row, "website", None),
            "country": getattr(row, "country", None),
            "province": getattr(row, "province", None),
            "city": getattr(row, "city", None),
            "industry": getattr(row, "industry", None),
            "main_products": getattr(row, "main_products", None),
            "contact_name": getattr(row, "contact_name", None),
            "contact_role": getattr(row, "contact_role", None),
            "email": getattr(row, "email", None),
            "phone": getattr(row, "phone", None),
            "whatsapp": getattr(row, "whatsapp", None),
            "linkedin_url": getattr(row, "linkedin_url", None),
            "source": getattr(row, "source", None),
            "priority": getattr(row, "priority", None),
            "stage": getattr(row, "stage", None),
            "score": getattr(row, "score", None),
        }
        for row in customer_rows
    ]

    return {
        "task_id": task_id,
        "keyword": keyword,
        "search_query": final_query,
        "country": target_country,
        "source_engine": source_engine,
        "parsed_config": parsed_config,
        "budget": {
            "target_count": merged_requirements.get("target_count"),
            "max_candidates": merged_requirements.get("max_candidates"),
            "max_search_pages": merged_requirements.get("max_search_pages"),
            "max_ai_reviews": merged_requirements.get("max_ai_reviews"),
        },
        "trade_discovered_websites": discovery_result.get("total", 0),
        "selected_websites": len(selected_websites),
        "selected_domains": selected_domains,
        "ingest_success_count": ingest_result.get("success_count", 0),
        "ingest_failed_count": ingest_result.get("failed_count", 0),
        "total_found": ingest_result.get("total_found", discovery_result.get("total", 0)),
        "total_parsed": ingest_result.get("parsed_count", 0),
        "total_built": ingest_result.get("built_count", len(customer_ids)),
        "company_profile_ids": company_profile_ids,
        "ai_enriched_count": len([x for x in enriched_results if x.get("success")]),
        "created_customers": len(customers_preview),
        "trade_customers": customers_preview,
        "enriched_results": enriched_results,
        "customer_build_results": customer_build_results,
        "discovery_result": discovery_result,
        "ingest_result": ingest_result,
    }
