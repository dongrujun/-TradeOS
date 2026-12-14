"""
[FILE ROLE NOTE] 客户池聚合查询服务
功能: 负责客户池列表查询、筛选、事件聚合字段拼装，如开发信次数、打开分阶、电话/微信次数等。
调用方: customers.py 路由主查询
依赖: 依赖 trade_customers、trade_outreach_tasks、trade_customer_interactions、trade_email_events
删除建议: 不能删；客户池筛选与聚合字段会全部失效
"""
import csv
import io
import json
import math
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.utils.customer_display_mapper import build_customer_display_fields


EXPORT_FIELDS = [
    "id",
    "company_name",
    "website",
    "country",
    "industry",
    "contact_name",
    "contact_role",
    "email",
    "phone",
    "linkedin_url",
    "source",
    "status",
    "priority",
    "tags",
    "pain_points",
    "remark",
    "stage",
    "score",
    "last_contacted_at",
    "last_reply_at",
    "unread_reply_count",
    "last_interaction_type",
    "created_at",
    "updated_at",
    "main_products",
    "ai_summary",
    "email_draft_count",
    "email_sent_count",
    "reply_count",
    "open_count_total",
    "max_open_count",
    "open_level",
    "first_touch_count",
    "followup_count",
    "has_called",
    "call_count",
    "has_wechat_contact",
    "has_wechat_added",
    "wechat_count",
    "last_opened_at",
    "last_called_at",
    "last_wechat_at",
    "last_task_updated_at",
    "draft_level",
    "owner_id",
    "owner_name",
    "assigned_at",
    "assigned_by",
]


def _normalize_tags(value: Any) -> List[str]:
    if value is None:
        return []

    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]

    if isinstance(value, str):
        value = value.strip()
        if not value:
            return []

        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass

        return [x.strip() for x in value.replace("，", ",").split(",") if x.strip()]

    return []




def _get_table_columns(db: Session, table_name: str) -> set[str]:
    rows = db.execute(
        text(
            """
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_CATALOG = DB_NAME()
              AND TABLE_NAME = :table_name
            """
        ),
        {"table_name": table_name},
    ).fetchall()
    return {row[0] for row in rows}

def _merge_tags(*tag_groups: List[str]) -> List[str]:
    merged: List[str] = []
    seen = set()

    for group in tag_groups:
        for raw in group or []:
            tag = str(raw or "").strip()
            if not tag or tag in seen:
                continue
            seen.add(tag)
            merged.append(tag)

    return merged


def _build_workflow_tags(item: Dict[str, Any]) -> List[str]:
    tags: List[str] = []

    draft_count = int(item.get("email_draft_count") or 0)
    sent_count = int(item.get("email_sent_count") or 0)
    open_level = int(item.get("open_level") or 0)
    reply_count = int(item.get("reply_count") or 0)
    call_count = int(item.get("call_count") or 0)
    wechat_count = int(item.get("wechat_count") or 0)

    if draft_count == 1:
        tags.append("已写开发信")
    elif draft_count >= 2:
        tags.append(f"已写{draft_count}次")

    if sent_count > 0:
        tags.append("已发送")

    if open_level == 1:
        tags.append("已打开1次")
    elif open_level == 2:
        tags.append("已打开2次")
    elif open_level >= 3:
        tags.append("已打开3次+")

    if reply_count > 0:
        tags.append("已回复")

    if call_count > 0:
        tags.append("已电话")

    if wechat_count > 0:
        tags.append("已加微信")

    return tags



def _sync_missing_customer_discovery_source(db: Session) -> None:
    """
    自动补齐客户来源任务信息：
    trade_discovery_tasks -> trade_discovered_websites -> trade_customers
    只处理最近 14 天且 discovery_task_id 为空的客户，避免每次全表重扫。
    """
    try:
        db.execute(
            text("""
                UPDATE c
                SET
                  c.discovery_task_id = dt.id,
                  c.discovery_task_keyword = dt.keyword,
                  c.discovery_task_user_id = dt.created_by_user_id,
                  c.discovery_task_user_name = dt.created_by_user_name
                FROM trade_customers c
                JOIN trade_discovered_websites dw
                  ON (
                    LOWER(LEFT(REPLACE(REPLACE(REPLACE(COALESCE(c.website, ''), 'https://', ''), 'http://', ''), 'www.', ''), CHARINDEX('/', REPLACE(REPLACE(REPLACE(COALESCE(c.website, ''), 'https://', ''), 'http://', ''), 'www.', '') + '/') - 1))
                    = LOWER(REPLACE(COALESCE(dw.domain, ''), 'www.', ''))
                    OR LOWER(REPLACE(COALESCE(dw.candidate_url, ''), 'www.', ''))
                    LIKE CONCAT(
                      '%',
                      LOWER(LEFT(REPLACE(REPLACE(REPLACE(COALESCE(c.website, ''), 'https://', ''), 'http://', ''), 'www.', ''), CHARINDEX('/', REPLACE(REPLACE(REPLACE(COALESCE(c.website, ''), 'https://', ''), 'http://', ''), 'www.', '') + '/') - 1)),
                      '%'
                    )
                  )
                JOIN trade_discovery_tasks dt ON dt.id = dw.task_id
                WHERE
                  (c.discovery_task_id IS NULL OR c.discovery_task_id = 0)
                  AND COALESCE(c.website, '') <> ''
                  AND c.created_at >= DATEADD(DAY, -14, GETDATE())
            """)
        )
        db.commit()
    except Exception:
        db.rollback()


def _serialize_customer_row(row: Dict[str, Any]) -> Dict[str, Any]:
    raw_tags = _normalize_tags(row.get("tags"))

    item = {
        "id": row.get("id"),
        "company_name": row.get("company_name") or "",
        "website": row.get("website"),
        "discovery_task_id": row.get("discovery_task_id"),
        "discovery_task_keyword": row.get("discovery_task_keyword"),
        "discovery_task_user_id": row.get("discovery_task_user_id"),
        "discovery_task_user_name": row.get("discovery_task_user_name"),
        "country": row.get("country"),
        "industry": row.get("industry"),
        "contact_name": row.get("contact_name"),
        "contact_role": row.get("contact_role"),
        "email": row.get("email"),
        "phone": row.get("phone"),
        "whatsapp": row.get("whatsapp"),
        "linkedin_url": row.get("linkedin_url"),
        "source": row.get("source"),
        "status": row.get("status"),
        "priority": row.get("priority"),
        "tags": raw_tags,
        "pain_points": row.get("pain_points"),
        "remark": row.get("remark"),
        "stage": row.get("stage"),
        "score": int(row.get("score") or 0),
        "last_contacted_at": str(row.get("last_contacted_at") or ""),
        "last_reply_at": str(row.get("last_reply_at") or ""),
        "unread_reply_count": int(row.get("unread_reply_count") or 0),
        "last_interaction_type": row.get("last_interaction_type"),
        "created_at": str(row.get("created_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
        "main_products": row.get("main_products"),
        "ai_summary": row.get("ai_summary"),
        "company_type": row.get("company_type"),
        "email_draft_count": int(row.get("email_draft_count") or 0),
        "email_sent_count": int(row.get("email_sent_count") or 0),
        "reply_count": int(row.get("reply_count") or 0),
        "open_count_total": int(row.get("open_count_total") or 0),
        "max_open_count": int(row.get("max_open_count") or 0),
        "open_level": int(row.get("open_level") or 0),
        "first_touch_count": int(row.get("first_touch_count") or 0),
        "followup_count": int(row.get("followup_count") or 0),
        "has_called": bool(int(row.get("has_called") or 0)),
        "call_count": int(row.get("call_count") or 0),
        "has_wechat_contact": bool(int(row.get("has_wechat_contact") or 0)),
        "has_wechat_added": bool(int(row.get("has_wechat_added") or 0)),
        "wechat_count": int(row.get("wechat_count") or 0),
        "last_opened_at": str(row.get("last_opened_at") or ""),
        "last_called_at": str(row.get("last_called_at") or ""),
        "last_wechat_at": str(row.get("last_wechat_at") or ""),
        "last_task_updated_at": str(row.get("last_task_updated_at") or ""),
        "draft_level": row.get("draft_level") or "none",
        "owner_id": row.get("owner_id") or "",
        "owner_name": row.get("owner_name") or "",
        "assigned_at": str(row.get("assigned_at") or ""),
        "assigned_by": row.get("assigned_by") or "",
    }

    workflow_tags = _build_workflow_tags(item)
    item["tags"] = _merge_tags(raw_tags, workflow_tags)
    return build_customer_display_fields(item)


def get_customers_list(
    db: Session,
    page: int = 1,
    page_size: int = 100,
    keyword: Optional[str] = None,
    country: Optional[str] = None,
    industry: Optional[str] = None,
    status: Optional[str] = None,
    min_score: Optional[int] = None,
    group_date: Optional[str] = None,
    has_email: Optional[bool] = None,
    has_phone: Optional[bool] = None,
    has_website: Optional[bool] = None,
    has_called: Optional[bool] = None,
    has_wechat_contact: Optional[bool] = None,
    has_wechat_added: Optional[bool] = None,
    draft_level: Optional[str] = None,
    open_level: Optional[int] = None,
    replied: Optional[bool] = None,
    owner_name: Optional[str] = None,
    unassigned_only: Optional[bool] = None,
) -> dict:
    _sync_missing_customer_discovery_source(db)

    if page < 1:
        page = 1
    if page_size < 1:
        page_size = 20
    if page_size > 200:
        page_size = 200

    offset = (page - 1) * page_size

    where_clauses: List[str] = ["1 = 1"]
    params: Dict[str, Any] = {
        "limit": page_size,
        "offset": offset,
    }

    if keyword:
        where_clauses.append(
            """
            (
                COALESCE(c.company_name, '') LIKE :keyword
                OR COALESCE(c.website, '') LIKE :keyword

                OR COALESCE(c.email, '') LIKE :keyword
                OR COALESCE(c.phone, '') LIKE :keyword
                OR COALESCE(c.main_products, '') LIKE :keyword
                OR COALESCE(c.ai_summary, '') LIKE :keyword
                OR COALESCE(c.contact_name, '') LIKE :keyword
                OR COALESCE(c.contact_role, '') LIKE :keyword
            )
            """
        )
        params["keyword"] = f"%{keyword.strip()}%"

    if country:
        where_clauses.append("COALESCE(c.country, '') = :country")
        params["country"] = country

    if industry:
        where_clauses.append("COALESCE(c.industry, '') = :industry")
        params["industry"] = industry

    if status:
        where_clauses.append("COALESCE(c.status, '') = :status")
        params["status"] = status

    if min_score is not None:
        where_clauses.append("COALESCE(c.score, 0) >= :min_score")
        params["min_score"] = min_score

    if group_date:
        where_clauses.append("CAST(c.created_at AS DATE) = :group_date")
        params["group_date"] = group_date

    if has_email is True:
        where_clauses.append("COALESCE(c.email, '') <> ''")
    elif has_email is False:
        where_clauses.append("COALESCE(c.email, '') = ''")

    if has_phone is True:
        where_clauses.append("COALESCE(c.phone, '') <> ''")
    elif has_phone is False:
        where_clauses.append("COALESCE(c.phone, '') = ''")

    if has_website is True:
        where_clauses.append("COALESCE(c.website, '') <> ''")
    elif has_website is False:
        where_clauses.append("COALESCE(c.website, '') = ''")

    if has_wechat_contact is True:
        where_clauses.append("COALESCE(c.whatsapp, '') <> ''")
    elif has_wechat_contact is False:
        where_clauses.append("COALESCE(c.whatsapp, '') = ''")

    if has_called is True:
        where_clauses.append("COALESCE(ci.call_count, 0) > 0")
    elif has_called is False:
        where_clauses.append("COALESCE(ci.call_count, 0) = 0")

    if has_wechat_added is True:
        where_clauses.append("COALESCE(ci.wechat_count, 0) > 0")
    elif has_wechat_added is False:
        where_clauses.append("COALESCE(ci.wechat_count, 0) = 0")

    if draft_level == "none":
        where_clauses.append("COALESCE(ot.email_draft_count, 0) = 0")
    elif draft_level == "once":
        where_clauses.append("COALESCE(ot.email_draft_count, 0) = 1")
    elif draft_level == "multi":
        where_clauses.append("COALESCE(ot.email_draft_count, 0) >= 2")

    if open_level is not None:
        if int(open_level) <= 0:
            where_clauses.append("COALESCE(ot.max_open_count, 0) = 0")
        elif int(open_level) == 1:
            where_clauses.append("COALESCE(ot.max_open_count, 0) = 1")
        elif int(open_level) == 2:
            where_clauses.append("COALESCE(ot.max_open_count, 0) = 2")
        else:
            where_clauses.append("COALESCE(ot.max_open_count, 0) >= 3")

    customer_columns = _get_table_columns(db, "trade_customers")
    has_owner_columns = {"owner_name", "owner_id", "assigned_at", "assigned_by"}.issubset(customer_columns)

    if replied is True:
        where_clauses.append("COALESCE(ot.reply_count, 0) > 0")
    elif replied is False:
        where_clauses.append("COALESCE(ot.reply_count, 0) = 0")

    if owner_name:
        if has_owner_columns:
            where_clauses.append("COALESCE(c.owner_name, '') = :owner_name")
            params["owner_name"] = owner_name
        else:
            where_clauses.append("1 = 0")

    if unassigned_only is True and has_owner_columns:
        where_clauses.append("COALESCE(c.owner_name, '') = ''")

    if "tenant_company_code" in customer_columns:
        from app.core.tenant import tenant_sql_clause

        tenant_sql, tenant_params = tenant_sql_clause("c")
        where_clauses.append(tenant_sql)
        params.update(tenant_params)

    where_sql = " AND ".join(where_clauses)

    base_sql = f"""
        FROM trade_customers c
        LEFT JOIN (
            SELECT
                customer_id,
                SUM(CASE WHEN COALESCE(send_status, 'draft') = 'draft' THEN 1 ELSE 0 END) AS email_draft_count,
                SUM(CASE WHEN COALESCE(send_status, 'draft') = 'sent' THEN 1 ELSE 0 END) AS email_sent_count,
                SUM(CASE WHEN COALESCE(reply_status, 'none') = 'replied' THEN 1 ELSE 0 END) AS reply_count,
                SUM(COALESCE(open_count, 0)) AS open_count_total,
                MAX(COALESCE(open_count, 0)) AS max_open_count,
                SUM(CASE WHEN COALESCE(stage, '') = 'first_touch' THEN 1 ELSE 0 END) AS first_touch_count,
                SUM(CASE WHEN COALESCE(stage, '') <> 'first_touch' THEN 1 ELSE 0 END) AS followup_count,
                MAX(last_opened_at) AS last_opened_at,
                MAX(COALESCE(updated_at, created_at)) AS last_task_updated_at
            FROM trade_outreach_tasks
            GROUP BY customer_id
        ) ot ON ot.customer_id = c.id
        LEFT JOIN (
            SELECT
                customer_id,
                SUM(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN 1 ELSE 0 END) AS call_count,
                SUM(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN 1 ELSE 0 END) AS wechat_count,
                MAX(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN created_at END) AS last_called_at,
                MAX(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN created_at END) AS last_wechat_at
            FROM trade_customer_interactions
            GROUP BY customer_id
        ) ci ON ci.customer_id = c.id
        WHERE {where_sql}
    """

    count_sql = text(f"SELECT COUNT(*) AS total {base_sql}")
    total = int(db.execute(count_sql, params).scalar() or 0)
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    owner_select_sql = (
        "COALESCE(c.owner_id, '') AS owner_id,\n            COALESCE(c.owner_name, '') AS owner_name,\n            CONVERT(varchar(19), c.assigned_at, 120) AS assigned_at,\n            COALESCE(c.assigned_by, '') AS assigned_by,"
        if has_owner_columns
        else "'' AS owner_id,\n            '' AS owner_name,\n            '' AS assigned_at,\n            '' AS assigned_by,"
    )

    list_sql = text(
        f"""
        SELECT
            c.id,
            COALESCE(c.company_name, '') AS company_name,
            COALESCE(c.website, '') AS website,
            c.discovery_task_id AS discovery_task_id,
            c.discovery_task_keyword AS discovery_task_keyword,
            c.discovery_task_user_id AS discovery_task_user_id,
            c.discovery_task_user_name AS discovery_task_user_name,
            COALESCE(c.country, '') AS country,
            COALESCE(c.industry, '') AS industry,
            COALESCE(c.contact_name, '') AS contact_name,
            COALESCE(c.contact_role, '') AS contact_role,
            COALESCE(c.email, '') AS email,
            COALESCE(c.phone, '') AS phone,
            COALESCE(c.whatsapp, '') AS whatsapp,
            COALESCE(c.linkedin_url, '') AS linkedin_url,
            COALESCE(c.source, '') AS source,
            COALESCE(c.status, '') AS status,
            COALESCE(c.priority, '') AS priority,
            c.tags,
            COALESCE(c.pain_points, '') AS pain_points,
            COALESCE(c.remark, '') AS remark,
            COALESCE(c.stage, '') AS stage,
            COALESCE(c.score, 0) AS score,
            c.last_contacted_at,
            c.last_reply_at,
            COALESCE(c.unread_reply_count, 0) AS unread_reply_count,
            COALESCE(c.last_interaction_type, '') AS last_interaction_type,
            c.created_at,
            c.updated_at,
            COALESCE(c.main_products, '') AS main_products,
            COALESCE(c.ai_summary, '') AS ai_summary,
            COALESCE(c.company_type, '') AS company_type,
            {owner_select_sql}
            COALESCE(ot.email_draft_count, 0) AS email_draft_count,
            COALESCE(ot.email_sent_count, 0) AS email_sent_count,
            COALESCE(ot.reply_count, 0) AS reply_count,
            COALESCE(ot.open_count_total, 0) AS open_count_total,
            COALESCE(ot.max_open_count, 0) AS max_open_count,
            CASE
                WHEN COALESCE(ot.max_open_count, 0) >= 3 THEN 3
                WHEN COALESCE(ot.max_open_count, 0) = 2 THEN 2
                WHEN COALESCE(ot.max_open_count, 0) = 1 THEN 1
                ELSE 0
            END AS open_level,
            COALESCE(ot.first_touch_count, 0) AS first_touch_count,
            COALESCE(ot.followup_count, 0) AS followup_count,
            CASE WHEN COALESCE(ci.call_count, 0) > 0 THEN 1 ELSE 0 END AS has_called,
            COALESCE(ci.call_count, 0) AS call_count,
            CASE WHEN COALESCE(c.whatsapp, '') <> '' THEN 1 ELSE 0 END AS has_wechat_contact,
            CASE WHEN COALESCE(ci.wechat_count, 0) > 0 THEN 1 ELSE 0 END AS has_wechat_added,
            COALESCE(ci.wechat_count, 0) AS wechat_count,
            ot.last_opened_at,
            ci.last_called_at,
            ci.last_wechat_at,
            ot.last_task_updated_at,
            CASE
                WHEN COALESCE(ot.email_draft_count, 0) >= 2 THEN 'multi'
                WHEN COALESCE(ot.email_draft_count, 0) = 1 THEN 'once'
                ELSE 'none'
            END AS draft_level
        {base_sql}
        ORDER BY COALESCE(ot.last_task_updated_at, c.updated_at, c.created_at) DESC, c.id DESC
        OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
        """
    )
    rows = db.execute(list_sql, params).mappings().all()
    items = [_serialize_customer_row(dict(row)) for row in rows]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_more": page < total_pages,
    }


def build_customers_csv(db: Session) -> str:
    first_page = get_customers_list(db=db, page=1, page_size=200)
    all_rows = list(first_page.get("items", []))
    total_pages = int(first_page.get("total_pages") or 0)

    for page in range(2, total_pages + 1):
        page_data = get_customers_list(db=db, page=page, page_size=200)
        all_rows.extend(page_data.get("items", []))

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=EXPORT_FIELDS)
    writer.writeheader()

    for row in all_rows:
        writer.writerow({
            key: json.dumps(row.get(key), ensure_ascii=False)
            if isinstance(row.get(key), (list, dict))
            else row.get(key, "")
            for key in EXPORT_FIELDS
        })

    return output.getvalue()
