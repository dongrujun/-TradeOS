"""
[FILE ROLE NOTE] 客户池主路由
功能: 客户列表、导出、客户池主查询入口。前端客户资产中台的主数据来源之一。
调用方: 前端客户资产中台 /api/customers/*
依赖: 调用 customer_query_service、database、部分模型
删除建议: 不能删；客户池会直接失效
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
import io
import json
from typing import Literal, Optional, List, Set
from sqlalchemy import text, bindparam, cast, Date

from app.core.database import get_db
from app.models.customer import Customer
from app.models.customer_interaction import CustomerInteraction
from app.services.customer_build_service import build_customer_from_company
from app.services.customer_query_service import (
    get_customers_list,
    build_customers_csv,
)

router = APIRouter(prefix="/customers", tags=["customers"])


class BuildCustomerRequest(BaseModel):
    company_profile_id: int


class CustomerQuickTagRequest(BaseModel):
    tag: Literal["已电话", "已加微信"]
    action: Literal["toggle", "add", "remove"] = "toggle"


class CustomerAssignOwnerRequest(BaseModel):
    customer_ids: List[int] = []
    owner_name: Optional[str] = None
    owner_id: Optional[str] = None
    assigned_by: Optional[str] = None
    sync_tasks: bool = True


QUICK_TAG_TO_INTERACTION = {
    "已电话": "phone_called",
    "已加微信": "wechat_added",
}


def get_table_columns(db: Session, table_name: str) -> Set[str]:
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


def _parse_customer_tags(raw_tags) -> list[str]:
    if raw_tags is None:
        return []

    if isinstance(raw_tags, list):
        return [str(x).strip() for x in raw_tags if str(x).strip()]

    if isinstance(raw_tags, str):
        text = raw_tags.strip()
        if not text:
            return []

        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass

        return [x.strip() for x in text.replace("，", ",").split(",") if x.strip()]

    return []


def _dump_customer_tags(tags: list[str]):
    uniq = []
    seen = set()

    for tag in tags:
        t = str(tag).strip()
        if not t:
            continue
        if t in seen:
            continue
        seen.add(t)
        uniq.append(t)

    return uniq


def _sync_quick_tag_interaction(
    db: Session,
    *,
    customer_id: int,
    tag: str,
    enabled: bool,
) -> None:
    interaction_type = QUICK_TAG_TO_INTERACTION.get(tag)
    if not interaction_type:
        return

    existing = (
        db.query(CustomerInteraction)
        .filter(
            CustomerInteraction.customer_id == customer_id,
            CustomerInteraction.interaction_type == interaction_type,
            CustomerInteraction.content == "quick_tag",
        )
        .all()
    )

    if enabled:
        if existing:
            return
        db.add(
            CustomerInteraction(
                customer_id=customer_id,
                interaction_type=interaction_type,
                content="quick_tag",
                direction="outbound",
            )
        )
        return

    for row in existing:
        db.delete(row)


@router.post("/build-from-company")
def build_customer(payload: BuildCustomerRequest, db: Session = Depends(get_db)):
    try:
        result = build_customer_from_company(
            db=db,
            company_profile_id=payload.company_profile_id,
        )
        return {
            "success": True,
            "data": result,
            "message": "客户构建成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/list")
def list_customers(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    keyword: str | None = Query(default=None, description="关键词搜索"),
    country: str | None = Query(default=None, description="国家筛选"),
    industry: str | None = Query(default=None, description="行业筛选"),
    status: str | None = Query(default=None, description="状态筛选"),
    min_score: int | None = Query(default=None, ge=0, le=100, description="最低分数"),
    group_date: str | None = Query(default=None, description="按日期筛选，格式 YYYY-MM-DD"),
    has_email: Optional[bool] = Query(default=None),
    has_phone: Optional[bool] = Query(default=None),
    has_website: Optional[bool] = Query(default=None),
    has_called: Optional[bool] = Query(default=None),
    has_wechat_contact: Optional[bool] = Query(default=None),
    has_wechat_added: Optional[bool] = Query(default=None),
    draft_level: Optional[Literal["none", "once", "multi"]] = Query(default=None),
    open_level: Optional[int] = Query(default=None, ge=0, le=3),
    replied: Optional[bool] = Query(default=None),
    owner_name: Optional[str] = Query(default=None),
    unassigned_only: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        result = get_customers_list(
            db=db,
            page=page,
            page_size=page_size,
            keyword=keyword,
            country=country,
            industry=industry,
            status=status,
            min_score=min_score,
            group_date=group_date,
            has_email=has_email,
            has_phone=has_phone,
            has_website=has_website,
            has_called=has_called,
            has_wechat_contact=has_wechat_contact,
            has_wechat_added=has_wechat_added,
            draft_level=draft_level,
            open_level=open_level,
            replied=replied,
            owner_name=owner_name,
            unassigned_only=unassigned_only,
        )
        return {
            "success": True,
            "data": result,
            "message": "客户列表获取成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/daily-groups")
def get_customer_daily_groups(db: Session = Depends(get_db)):
    try:
        date_expr = cast(Customer.created_at, Date)

        rows = (
            db.query(
                date_expr.label("group_date"),
                func.count(Customer.id).label("count"),
            )
            .group_by(date_expr)
            .order_by(date_expr.desc())
            .all()
        )

        groups = []
        total = 0

        for row in rows:
            date_value = str(row.group_date) if row.group_date else "未分组"
            count_value = int(row.count or 0)
            total += count_value
            groups.append({
                "date": date_value,
                "count": count_value,
            })

        today_row = (
            db.query(func.count(Customer.id))
            .filter(date_expr == func.current_date())
            .scalar()
        )
        today_count = int(today_row or 0)

        return {
            "success": True,
            "data": {
                "groups": groups,
                "total": total,
                "today_count": today_count,
            },
            "message": "每日公司夹获取成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))




@router.get("/owner-options")
def get_customer_owner_options(db: Session = Depends(get_db)):
    try:
        columns = get_table_columns(db, "trade_customers")
        if "owner_name" not in columns:
            return {"success": True, "data": {"owners": []}, "message": "负责人字段尚未初始化"}
        rows = db.execute(text("SELECT DISTINCT owner_name FROM trade_customers WHERE COALESCE(owner_name, '') <> '' ORDER BY owner_name ASC")).fetchall()
        owners = [str(row[0] or '').strip() for row in rows if str(row[0] or '').strip()]
        return {"success": True, "data": {"owners": owners}, "message": "负责人选项获取成功"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/assign-owner")
def assign_owner_to_customers(payload: CustomerAssignOwnerRequest, db: Session = Depends(get_db)):
    try:
        customer_ids = sorted({int(x) for x in (payload.customer_ids or []) if int(x) > 0})
        if not customer_ids:
            raise HTTPException(status_code=400, detail="customer_ids 不能为空")

        customer_columns = get_table_columns(db, "trade_customers")
        if not {"owner_name", "owner_id", "assigned_at", "assigned_by"}.issubset(customer_columns):
            raise HTTPException(status_code=400, detail="请先执行 v5 负责人字段 SQL 补丁")

        owner_name = str(payload.owner_name or '').strip() or None
        owner_id = str(payload.owner_id or '').strip() or None
        assigned_by = str(payload.assigned_by or '').strip() or None

        db.execute(
            text(
                """
                UPDATE trade_customers
                SET owner_name = :owner_name,
                    owner_id = :owner_id,
                    assigned_by = :assigned_by,
                    assigned_at = CASE WHEN :owner_name IS NULL THEN NULL ELSE GETDATE() END,
                    updated_at = GETDATE()
                WHERE id IN :customer_ids
                """
            ).bindparams(bindparam("customer_ids", expanding=True)),
            {"owner_name": owner_name, "owner_id": owner_id, "assigned_by": assigned_by, "customer_ids": customer_ids},
        )

        task_columns = get_table_columns(db, "trade_outreach_tasks")
        if payload.sync_tasks and {"assigned_to_name", "assigned_to_user_id", "updated_by"}.issubset(task_columns):
            db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET assigned_to_name = :owner_name,
                        assigned_to_user_id = :owner_id,
                        updated_by = :assigned_by,
                        updated_at = GETDATE()
                    WHERE customer_id IN :customer_ids
                    """
                ).bindparams(bindparam("customer_ids", expanding=True)),
                {"owner_name": owner_name, "owner_id": owner_id, "assigned_by": assigned_by, "customer_ids": customer_ids},
            )

        db.commit()
        return {
            "success": True,
            "data": {
                "customer_ids": customer_ids,
                "owner_name": owner_name or "",
                "owner_id": owner_id or "",
                "assigned_by": assigned_by or "",
                "updated_count": len(customer_ids),
            },
            "message": "负责人已更新",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{customer_id}/assign-owner")
def assign_owner_to_single_customer(customer_id: int, payload: CustomerAssignOwnerRequest, db: Session = Depends(get_db)):
    payload.customer_ids = [customer_id]
    return assign_owner_to_customers(payload, db)

@router.get("/export-csv")
def export_customers_csv(db: Session = Depends(get_db)):
    try:
        csv_text = build_customers_csv(db=db)
        buffer = io.BytesIO(csv_text.encode("utf-8-sig"))

        return StreamingResponse(
            buffer,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": "attachment; filename=customers_export.csv"
            },
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{customer_id}/quick-tag")
def quick_tag_customer(
    customer_id: int,
    payload: CustomerQuickTagRequest,
    db: Session = Depends(get_db),
):
    try:
        customer = db.query(Customer).filter(Customer.id == customer_id).first()
        if not customer:
            raise HTTPException(status_code=404, detail=f"客户不存在: customer_id={customer_id}")

        tags = _parse_customer_tags(getattr(customer, "tags", None))
        tag = payload.tag

        if payload.action == "add":
            if tag not in tags:
                tags.append(tag)
        elif payload.action == "remove":
            tags = [x for x in tags if x != tag]
        else:
            if tag in tags:
                tags = [x for x in tags if x != tag]
            else:
                tags.append(tag)

        final_tags = _dump_customer_tags(tags)
        customer.tags = final_tags
        _sync_quick_tag_interaction(
            db,
            customer_id=customer.id,
            tag=tag,
            enabled=tag in final_tags,
        )
        db.commit()
        db.refresh(customer)

        return {
            "success": True,
            "data": {
                "customer_id": customer.id,
                "tags": final_tags,
            },
            "message": "客户标签已更新",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
