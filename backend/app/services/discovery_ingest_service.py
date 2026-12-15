import os
import random
from urllib.parse import urljoin, urlparse
from sqlalchemy import text
from sqlalchemy.orm import Session
import logging

from app.models.discovery_task import DiscoveryTask
from app.models.discovered_website import DiscoveredWebsite
from app.models.company_profile import CompanyProfile
from app.services.fetch_service import fetch_and_save_page
from app.services.parse_service import parse_raw_page_and_save
from app.services.merge_service import merge_company_by_domain
from app.services.customer_build_service import build_customer_from_company
from app.services.company_ai_enrich_service import ai_enrich_company_profile
from app.services.trade_rules import normalize_candidate_url, should_parse_candidate, should_build_company
from app.services.official_site_guard_service import apply_official_site_guard_for_profile
from app.services.company_intelligence_service import run_company_intelligence_for_customer_after_enrich

# 配置日志记录
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 长尾词降维策略
long_tail_dict = {
    "光伏支架": ["地桩", "地螺丝", "压块", "光伏支架支撑系统", "太阳能支架"],
    "改性塑料": ["PVC复合颗粒", "塑料粒料", "热塑性弹性体", "PVC合金颗粒", "高分子改性材料"]
    # 继续添加其他行业的大词和长尾词
}

DEEP_SCRAPE_PATHS = [
    "/contact", "/contact-us", "/about", "/about-us", "/company-profile", "/company"
]

def generate_long_tail(user_input):
    """根据用户输入生成长尾关键词"""
    return long_tail_dict.get(user_input, [user_input])  # 默认使用原始词

def generate_pagination_offset():
    """生成一个随机分页偏移值，在30到100之间"""
    return random.randint(30, 100)

def generate_negative_constraints():
    """生成反向过滤条件"""
    return "-listed -ranking -top10 -wikipedia -news -association -portal -billion"

def generate_search_query(user_input):
    # 获取长尾词
    long_tail_words = generate_long_tail(user_input)
    
    # 构建基本查询
    base_query = f'"{user_input}" ' + ' OR '.join([f'"{word}"' for word in long_tail_words])
    
    # 添加反向过滤条件
    exclusion_query = generate_negative_constraints()
    
    # 设置分页偏移
    pagination_offset = generate_pagination_offset()
    
    # 拼接最终查询
    final_query = f"{base_query} {exclusion_query} start_index={pagination_offset}"
    
    return final_query

def _normalize_domain(value: str | None) -> str:
    """标准化域名"""
    if not value:
        return ""
    value = value.strip().lower()
    if value.startswith("http://") or value.startswith("https://"):
        host = urlparse(value).netloc.lower()
    else:
        host = value
    return host.replace("www.", "").strip().strip("/")

def _build_deep_scrape_urls(base_url: str) -> list[str]:
    """生成深度抓取的 URL 列表"""
    urls = []
    seen = set()

    for path in DEEP_SCRAPE_PATHS:
        target = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
        key = target.rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        urls.append(target)

    return urls

def _should_trigger_deep_scrape(parse_result: dict, merge_result: dict) -> bool:
    parse_signal = bool(parse_result.get("trigger_deep_scrape"))
    no_email_after_merge = not (merge_result.get("contact_email") or "").strip()
    high_score = int(merge_result.get("priority_score") or 0) > 80
    return parse_signal or (high_score and no_email_after_merge)

def _run_deep_scrape(db: Session, candidate_url: str, domain: str) -> dict:
    deep_results = {
        "triggered": False,
        "visited": [],
        "success_count": 0,
        "emails_found": [],
        "phones_found": [],
    }

    urls = _build_deep_scrape_urls(candidate_url)
    if not urls:
        return deep_results

    deep_results["triggered"] = True
    seen_emails = set()
    seen_phones = set()

    for target_url in urls:
        try:
            fetch_result = fetch_and_save_page(
                db=db,
                url=target_url,
                source_type="deep_scrape",
            )
            deep_results["visited"].append({
                "url": target_url,
                "status_code": fetch_result.get("status_code"),
            })

            if fetch_result.get("status_code") != 200:
                continue

            raw_page_id = fetch_result["id"]
            try:
                from app.services.openai_compat import try_resolve_chat_client

                ai_client, ai_model = try_resolve_chat_client()
            except Exception:
                ai_client = None
                ai_model = None
            parse_result = parse_raw_page_and_save(
                db=db,
                raw_page_id=raw_page_id,
                ai_client=ai_client,
                ai_model=ai_model,
            )

            deep_results["success_count"] += 1

            for email in parse_result.get("emails", []) or []:
                if email and email not in seen_emails:
                    seen_emails.add(email)

            for phone in parse_result.get("phones", []) or []:
                if phone and phone not in seen_phones:
                    seen_phones.add(phone)

        except Exception:
            continue

    # 深抓完以后重新 merge 一次
    if deep_results["success_count"] > 0:
        merge_company_by_domain(db=db, domain=domain)

    deep_results["emails_found"] = list(seen_emails)
    deep_results["phones_found"] = list(seen_phones)
    return deep_results

def ingest_selected_websites(db: Session, task_id: int) -> dict:
    task = db.query(DiscoveryTask).filter(DiscoveryTask.id == task_id).first()
    if not task:
        raise ValueError("Discovery task not found")

    all_items = (
        db.query(DiscoveredWebsite)
        .filter(DiscoveredWebsite.task_id == task_id)
        .all()
    )

    selected_items = [item for item in all_items if should_parse_candidate(item)]

    if not selected_items:
        return {
            "task_id": task.id,
            "keyword": task.keyword,
            "selected_total": 0,
            "success_count": 0,
            "failed_count": 0,
            "parsed_count": 0,
            "built_count": 0,
            "total_found": len(all_items),
            "results": [],
        }

    results = []
    success_count = 0
    failed_count = 0
    parsed_count = 0
    built_count = 0

    for item in selected_items:
        step_result = {
            "candidate_url": item.candidate_url,
            "domain": item.domain,
            "success": False,
        }

        try:
            target_url = normalize_candidate_url(item.candidate_url) or item.candidate_url
            fetch_result = fetch_and_save_page(db=db, url=target_url, source_type="discovery_selected")
            step_result["raw_page"] = fetch_result

            if fetch_result.get("status_code") != 200:
                step_result["error"] = f"Fetch returned status_code={fetch_result.get('status_code')}"
                results.append(step_result)
                failed_count += 1
                continue

            raw_page_id = fetch_result["id"]
            try:
                from app.services.openai_compat import try_resolve_chat_client

                ai_client, ai_model = try_resolve_chat_client()
            except Exception:
                ai_client = None
                ai_model = None
            parse_result = parse_raw_page_and_save(
                db=db, raw_page_id=raw_page_id, ai_client=ai_client, ai_model=ai_model
            )
            step_result["parsed_page"] = parse_result

            domain = fetch_result["domain"]
            merge_result = merge_company_by_domain(db=db, domain=domain)
            step_result["company_profile"] = merge_result

            if _should_trigger_deep_scrape(parse_result, merge_result):
                deep_scrape_result = _run_deep_scrape(db=db, candidate_url=target_url, domain=domain)
                step_result["deep_scrape"] = deep_scrape_result
                merge_result = merge_company_by_domain(db=db, domain=domain)
                step_result["company_profile"] = merge_result

            company = db.query(CompanyProfile).filter(CompanyProfile.domain == domain).first()
            if not company:
                raise ValueError("Company profile created but not found")

            try:
                step_result["ai_enrich"] = ai_enrich_company_profile(db=db, company_profile_id=company.id, keyword=task.keyword, save=True)
            except Exception as enrich_error:
                step_result["ai_enrich_error"] = str(enrich_error)

            parsed_count += 1
            company = db.query(CompanyProfile).filter(CompanyProfile.id == company.id).first()
            if company and should_build_company(company):
                # 守卫2：AI 富化后、正式入客户池前，统一回推官网首页
                try:
                    step_result["official_site_guard"] = apply_official_site_guard_for_profile(
                        db=db,
                        company_profile_id=company.id,
                    )
                except Exception as guard_error:
                    step_result["official_site_guard"] = {
                        "success": False,
                        "error": str(guard_error),
                    }

                step_result["customer"] = build_customer_from_company(db=db, company_profile_id=company.id)

                # 公司深度背调：只在 AI 富化并成功进入 trade_customers 后执行
                try:
                    if os.getenv("COMPANY_INTELLIGENCE_AFTER_CUSTOMER", "0").strip() == "1":
                        customer_id = None
                        customer_result = step_result.get("customer")

                        if isinstance(customer_result, dict):
                            customer_id = (
                                customer_result.get("customer_id")
                                or customer_result.get("id")
                                or customer_result.get("data", {}).get("id")
                                if isinstance(customer_result.get("data"), dict)
                                else None
                            )

                        if not customer_id:
                            row = db.execute(
                                text("""
                                    SELECT TOP 1 id
                                    FROM trade_customers
                                    WHERE company_profile_id=:company_profile_id
                                    ORDER BY id DESC
                                    
                                """),
                                {"company_profile_id": company.id},
                            ).mappings().first()
                            customer_id = row["id"] if row else None

                        if customer_id:
                            step_result["company_intelligence"] = run_company_intelligence_for_customer_after_enrich(
                                db=db,
                                customer_id=int(customer_id),
                                include_customs=os.getenv("COMPANY_INTELLIGENCE_INCLUDE_CUSTOMS", "0").strip() == "1",
                            )
                except Exception as intelligence_error:
                    step_result["company_intelligence"] = {
                        "success": False,
                        "error": str(intelligence_error),
                    }
                built_count += 1

            step_result["success"] = True
            success_count += 1
            results.append(step_result)

        except Exception as e:
            step_result["error"] = str(e)
            failed_count += 1
            results.append(step_result)

    return {
        "task_id": task.id,
        "keyword": task.keyword,
        "selected_total": len(selected_items),
        "success_count": success_count,
        "failed_count": failed_count,
        "parsed_count": parsed_count,
        "built_count": built_count,
        "total_found": len(all_items),
        "results": results,
    }
