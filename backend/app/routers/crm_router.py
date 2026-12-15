from __future__ import annotations

from typing import Optional, Any

from fastapi import APIRouter, Depends, Query, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

router = APIRouter(prefix="/api/crm", tags=["crm"])


class CrmRemarkPayload(BaseModel):
    remark: str = ""


def _safe_page_size(page_size: int) -> int:
    if page_size < 20:
        return 20
    if page_size > 1000:
        return 1000
    return page_size


def _table_columns(db: Session, table_name: str) -> set[str]:
    try:
        rows = db.execute(text(f"SHOW COLUMNS FROM {table_name}")).mappings().fetchall()
        return {str(r.get("Field")) for r in rows}
    except Exception:
        return set()


def _first_existing(cols: set[str], names: list[str]) -> str | None:
    for name in names:
        if name in cols:
            return name
    return None


def _coalesce_expr(cols: set[str], names: list[str], alias: str, default: str = "''") -> str:
    exists = [f"c.`{x}`" for x in names if x in cols]
    if exists:
        return f"COALESCE({', '.join(exists)}, {default}) AS {alias}"
    return f"{default} AS {alias}"


def _email_open_join_sql(db: Session) -> str:
    cols = _table_columns(db, "trade_outreach_tasks")

    if not cols or "customer_id" not in cols:
        return """
            LEFT JOIN (
              SELECT 0 AS customer_id, 0 AS email_open_count, NULL AS last_email_opened_at
              WHERE 1=0
            ) eos ON eos.customer_id = c.id
        """

    if "open_count" in cols:
        last_expr = "MAX(last_opened_at)" if "last_opened_at" in cols else "MAX(updated_at)"
        return f"""
            LEFT JOIN (
              SELECT
                customer_id,
                SUM(COALESCE(open_count, 0)) AS email_open_count,
                {last_expr} AS last_email_opened_at
              FROM trade_outreach_tasks
              GROUP BY customer_id
            ) eos ON eos.customer_id = c.id
        """

    if "read_status" in cols:
        last_expr = "MAX(updated_at)" if "updated_at" in cols else "MAX(created_at)"
        return f"""
            LEFT JOIN (
              SELECT
                customer_id,
                SUM(CASE WHEN read_status IN ('read', 'opened') THEN 1 ELSE 0 END) AS email_open_count,
                {last_expr} AS last_email_opened_at
              FROM trade_outreach_tasks
              GROUP BY customer_id
            ) eos ON eos.customer_id = c.id
        """

    return """
        LEFT JOIN (
          SELECT customer_id, 0 AS email_open_count, NULL AS last_email_opened_at
          FROM trade_outreach_tasks
          GROUP BY customer_id
        ) eos ON eos.customer_id = c.id
    """


def _interaction_join_sql() -> str:
    return """
        LEFT JOIN (
          SELECT
            customer_id,
            SUM(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN 1 ELSE 0 END) AS phone_count,
            SUM(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN 1 ELSE 0 END) AS wechat_count
          FROM trade_customer_interactions
          GROUP BY customer_id
        ) ci ON ci.customer_id = c.id

        LEFT JOIN (
          SELECT
            t.customer_id,
            LEFT(STRING_AGG(COALESCE(t.user_name, ''), '||') WITHIN GROUP (ORDER BY t.created_at DESC), CHARINDEX('||', STRING_AGG(COALESCE(t.user_name, ''), '||') WITHIN GROUP (ORDER BY t.created_at DESC) + '||') - 1) AS last_action_user_name,
            MAX(t.created_at) AS last_action_at
          FROM trade_user_action_logs t
          WHERE t.customer_id IS NOT NULL
          GROUP BY t.customer_id
        ) ual ON ual.customer_id = c.id
    """


def _build_where(
    keyword: Optional[str],
    owner_id: Optional[int],
    viewer_user_id: Optional[int],
    scope: Optional[str],
    phone_status: Optional[str],
    wechat_status: Optional[str],
    email_open_status: Optional[str],
    status: Optional[str],
    source: Optional[str],
    date_from: Optional[str],
    date_to: Optional[str],
    has_email: Optional[int],
    has_phone: Optional[int],
) -> tuple[str, dict[str, Any]]:
    where = ["1=1"]
    params: dict[str, Any] = {}

    if keyword:
        where.append("""
            (
              c.company_name LIKE :kw
              OR c.website LIKE :kw
              OR c.email LIKE :kw
              OR c.phone LIKE :kw
              OR c.industry LIKE :kw
              OR c.country LIKE :kw
              OR c.source LIKE :kw
            )
        """)
        params["kw"] = f"%{keyword.strip()}%"

    scope = (scope or "").strip()
    if scope == "mine":
        where.append("COALESCE(c.owner_id, 0) = :viewer_user_id")
        params["viewer_user_id"] = int(viewer_user_id or 0)
    elif scope == "unassigned":
        where.append("(c.owner_id IS NULL OR c.owner_id = 0 OR COALESCE(c.owner_name, '') = '')")
    elif owner_id:
        where.append("COALESCE(c.owner_id, 0) = :owner_id")
        params["owner_id"] = owner_id

    if phone_status == "called":
        where.append("COALESCE(ci.phone_count, 0) > 0")
    elif phone_status == "not_called":
        where.append("COALESCE(ci.phone_count, 0) = 0")

    if wechat_status == "added":
        where.append("COALESCE(ci.wechat_count, 0) > 0")
    elif wechat_status == "not_added":
        where.append("COALESCE(ci.wechat_count, 0) = 0")

    if email_open_status == "opened":
        where.append("COALESCE(eos.email_open_count, 0) > 0")
    elif email_open_status == "not_opened":
        where.append("COALESCE(eos.email_open_count, 0) = 0")

    if status:
        where.append("COALESCE(c.status, '') = :status")
        params["status"] = status.strip()

    if source:
        where.append("COALESCE(c.source, '') = :source")
        params["source"] = source.strip()

    if date_from:
        where.append("c.created_at >= :date_from")
        params["date_from"] = date_from

    if date_to:
        where.append("c.created_at < DATEADD(DAY, 1, :date_to)")
        params["date_to"] = date_to

    if has_email == 1:
        where.append("COALESCE(c.email, '') <> ''")

    if has_phone == 1:
        where.append("COALESCE(c.phone, '') <> ''")

    from app.core.tenant import tenant_sql_clause

    tenant_sql, tenant_params = tenant_sql_clause("c")
    where.append(tenant_sql)
    params.update(tenant_params)

    return " AND ".join(where), params


@router.get("/customers")
def crm_customers(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=500, ge=20, le=1000),
    keyword: Optional[str] = Query(default=None),
    owner_id: Optional[int] = Query(default=None),
    viewer_user_id: Optional[int] = Query(default=None),
    scope: Optional[str] = Query(default=None),
    phone_status: Optional[str] = Query(default=None),
    wechat_status: Optional[str] = Query(default=None),
    email_open_status: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    source: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    has_email: Optional[int] = Query(default=None),
    has_phone: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    page_size = _safe_page_size(page_size)
    offset = (page - 1) * page_size

    where_sql, params = _build_where(
        keyword=keyword,
        owner_id=owner_id,
        viewer_user_id=viewer_user_id,
        scope=scope,
        phone_status=phone_status,
        wechat_status=wechat_status,
        email_open_status=email_open_status,
        status=status,
        source=source,
        date_from=date_from,
        date_to=date_to,
        has_email=has_email,
        has_phone=has_phone,
    )

    params["limit"] = page_size
    params["offset"] = offset

    interaction_join = _interaction_join_sql()
    email_join = _email_open_join_sql(db)

    total = db.execute(
        text(f"""
            SELECT COUNT(*)
            FROM trade_customers c
            {interaction_join}
            {email_join}
            WHERE {where_sql}
        """),
        params,
    ).scalar() or 0

    rows = db.execute(
        text(f"""
            SELECT
              c.id,
              COALESCE(c.company_name, '') AS company_name,
              COALESCE(c.website, '') AS website,
              COALESCE(c.country, '') AS country,
              COALESCE(c.industry, '') AS industry,
              COALESCE(c.contact_name, '') AS contact_name,
              COALESCE(c.email, '') AS email,
              COALESCE(c.phone, '') AS phone,
              COALESCE(c.source, '') AS source,
              COALESCE(c.status, '') AS status,
              COALESCE(c.owner_id, 0) AS owner_id,
              COALESCE(c.owner_name, '') AS owner_name,
              c.created_at,
              c.updated_at,

              COALESCE(ci.phone_count, 0) AS phone_count,
              COALESCE(ci.wechat_count, 0) AS wechat_count,
              COALESCE(eos.email_open_count, 0) AS email_open_count,
              eos.last_email_opened_at,
              COALESCE(ual.last_action_user_name, '') AS last_action_user_name,
              ual.last_action_at

            FROM trade_customers c
            {interaction_join}
            {email_join}
            WHERE {where_sql}
            ORDER BY c.id DESC
            OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
        """),
        params,
    ).mappings().fetchall()

    return {
        "success": True,
        "data": {
            "items": [dict(r) for r in rows],
            "total": int(total),
            "page": page,
            "page_size": page_size,
            "total_pages": int((int(total) + page_size - 1) / page_size) if total else 0,
        },
    }


@router.get("/customers/stats")
def crm_customer_stats(db: Session = Depends(get_db)):
    email_join = _email_open_join_sql(db)

    row = db.execute(
        text(f"""
            SELECT
              COUNT(*) AS total_customers,
              SUM(CASE WHEN COALESCE(c.email, '') <> '' THEN 1 ELSE 0 END) AS has_email_count,
              SUM(CASE WHEN COALESCE(c.phone, '') <> '' THEN 1 ELSE 0 END) AS has_phone_count,
              SUM(CASE WHEN CAST(c.created_at AS DATE) = CAST(GETDATE() AS DATE) THEN 1 ELSE 0 END) AS today_new_count,
              SUM(CASE WHEN c.created_at >= DATEADD(DAY, -7, GETDATE()) THEN 1 ELSE 0 END) AS week_new_count,
              SUM(CASE WHEN COALESCE(eos.email_open_count, 0) > 0 THEN 1 ELSE 0 END) AS email_opened_count
            FROM trade_customers c
            {email_join}
        """)
    ).mappings().fetchone()

    return {
        "success": True,
        "data": dict(row or {}),
    }


@router.get("/customers/{customer_id}")
def crm_customer_detail(customer_id: int, db: Session = Depends(get_db)):
    cols = _table_columns(db, "trade_customers")

    ai_summary_expr = _coalesce_expr(
        cols,
        ["ai_summary", "summary", "profile_summary", "ai_description", "ai_overview"],
        "ai_summary",
    )
    company_intro_expr = _coalesce_expr(
        cols,
        ["company_intro", "company_description", "description", "business_scope", "profile_text", "about_text"],
        "company_intro",
    )
    products_expr = _coalesce_expr(
        cols,
        ["main_products", "products", "product_keywords", "product_tags"],
        "main_products",
    )
    pain_expr = _coalesce_expr(
        cols,
        ["pain_points", "pain_point", "business_opportunity", "opportunity_summary"],
        "pain_points",
    )
    remark_expr = _coalesce_expr(
        cols,
        ["sales_note", "remark", "notes", "follow_up_note"],
        "sales_note",
    )
    tags_expr = _coalesce_expr(
        cols,
        ["tags", "tag"],
        "tags",
    )

    interaction_join = _interaction_join_sql()
    email_join = _email_open_join_sql(db)

    customer = db.execute(
        text(f"""
            SELECT TOP 1
              c.id,
              COALESCE(c.company_name, '') AS company_name,
              COALESCE(c.website, '') AS website,
              COALESCE(c.country, '') AS country,
              COALESCE(c.industry, '') AS industry,
              COALESCE(c.contact_name, '') AS contact_name,
              COALESCE(c.email, '') AS email,
              COALESCE(c.phone, '') AS phone,
              COALESCE(c.source, '') AS source,
              COALESCE(c.status, '') AS status,
              COALESCE(c.owner_id, 0) AS owner_id,
              COALESCE(c.owner_name, '') AS owner_name,
              c.created_at,
              c.updated_at,

              {ai_summary_expr},
              {company_intro_expr},
              {products_expr},
              {pain_expr},
              {remark_expr},
              {tags_expr},

              COALESCE(ci.phone_count, 0) AS phone_count,
              COALESCE(ci.wechat_count, 0) AS wechat_count,
              COALESCE(eos.email_open_count, 0) AS email_open_count,
              eos.last_email_opened_at

            FROM trade_customers c
            {interaction_join}
            {email_join}
            WHERE c.id = :customer_id
            
        """),
        {"customer_id": customer_id},
    ).mappings().fetchone()

    if not customer:
        raise HTTPException(status_code=404, detail="客户不存在")

    action_logs = db.execute(
        text("""
            SELECT TOP 80
              id,
              user_id,
              COALESCE(user_name, '') AS user_name,
              action_type,
              COALESCE(action_result, '') AS action_result,
              COALESCE(remark, '') AS remark,
              created_at
            FROM trade_user_action_logs
            WHERE customer_id = :customer_id
            ORDER BY id DESC
            
        """),
        {"customer_id": customer_id},
    ).mappings().fetchall()

    return {
        "success": True,
        "data": {
            "customer": dict(customer),
            "action_logs": [dict(x) for x in action_logs],
        },
    }


@router.patch("/customers/{customer_id}/remark")
def crm_update_customer_remark(
    customer_id: int,
    payload: CrmRemarkPayload,
    request: Request,
    db: Session = Depends(get_db),
):
    cols = _table_columns(db, "trade_customers")
    remark_col = _first_existing(cols, ["sales_note", "remark", "notes", "follow_up_note"])

    remark = (payload.remark or "").strip()

    if remark_col:
        db.execute(
            text(f"""
                UPDATE trade_customers
                SET `{remark_col}` = :remark,
                    updated_at = GETDATE()
                WHERE id = :customer_id
            """),
            {"remark": remark, "customer_id": customer_id},
        )
    else:
        user_id = request.headers.get("X-User-Id")
        user_name = request.headers.get("X-User-Name") or "未知用户"

        db.execute(
            text("""
                INSERT INTO trade_user_action_logs
                (user_id, user_name, action_type, customer_id, action_result, remark, created_at)
                VALUES
                (:user_id, :user_name, 'customer_note', :customer_id, 'saved', :remark, GETDATE())
            """),
            {
                "user_id": int(user_id) if user_id and str(user_id).isdigit() else None,
                "user_name": user_name,
                "customer_id": customer_id,
                "remark": remark,
            },
        )

    db.commit()

    return {
        "success": True,
        "message": "备注已保存",
        "data": {
            "customer_id": customer_id,
            "remark": remark,
        },
    }
