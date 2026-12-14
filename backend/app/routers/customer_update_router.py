"""
[FILE ROLE NOTE] 客户更新与快捷动作路由
功能: 负责客户 quick action、标签/电话/微信类更新入口。客户详情抽屉里的标记动作通常走这里。
调用方: 客户抽屉、客户池快捷动作
依赖: 依赖 database，通常会更新 trade_customers 与 trade_customer_interactions
删除建议: 不能删；客户推进动作会失效
"""
from typing import Optional, Set, Dict, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db

router = APIRouter(prefix="/api/customers", tags=["customers"])


class CustomerUpdateRequest(BaseModel):
    id: Optional[int] = None
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    contact_role: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    whatsapp: Optional[str] = None
    linkedin_url: Optional[str] = None
    website: Optional[str] = None
    industry: Optional[str] = None
    main_products: Optional[str] = None
    ai_summary: Optional[str] = None
    remark: Optional[str] = None
    owner_name: Optional[str] = None
    owner_id: Optional[str] = None
    assigned_by: Optional[str] = None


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


def build_update_payload(payload: CustomerUpdateRequest, columns: Set[str]) -> Dict[str, Any]:
    allowed_fields = [
        "company_name",
        "contact_name",
        "contact_role",
        "email",
        "phone",
        "whatsapp",
        "linkedin_url",
        "website",
        "industry",
        "main_products",
        "ai_summary",
        "remark",
        "owner_name",
        "owner_id",
        "assigned_by",
    ]

    data: Dict[str, Any] = {}
    for field in allowed_fields:
        value = getattr(payload, field)
        if value is not None and field in columns:
            data[field] = value

    if "updated_at" in columns:
        data["updated_at"] = "__NOW__"

    return data


def do_update_customer(customer_id: int, payload: CustomerUpdateRequest, db: Session):
    columns = get_table_columns(db, "trade_customers")
    if not columns:
        raise HTTPException(status_code=500, detail="trade_customers 表不存在或无法读取字段")

    exists = db.execute(
        text("SELECT TOP 1 id FROM trade_customers WHERE id = :id "),
        {"id": customer_id},
    ).fetchone()

    if not exists:
        raise HTTPException(status_code=404, detail="客户不存在")

    update_data = build_update_payload(payload, columns)
    if not update_data:
        raise HTTPException(status_code=400, detail="没有可更新的字段")

    set_clauses = []
    params: Dict[str, Any] = {"id": customer_id}

    for key, value in update_data.items():
        if value == "__NOW__":
            set_clauses.append(f"{key} = GETDATE()")
        else:
            set_clauses.append(f"{key} = :{key}")
            params[key] = value

    sql = f"""
        UPDATE trade_customers
        SET {', '.join(set_clauses)}
        WHERE id = :id
    """

    db.execute(text(sql), params)
    db.commit()

    return {
        "success": True,
        "message": "客户信息保存成功",
        "data": {
            "id": customer_id
        }
    }


@router.put("/{customer_id}")
def update_customer(
    customer_id: int,
    payload: CustomerUpdateRequest,
    db: Session = Depends(get_db),
):
    return do_update_customer(customer_id, payload, db)


@router.post("/update")
def update_customer_legacy(
    payload: CustomerUpdateRequest,
    db: Session = Depends(get_db),
):
    if not payload.id:
        raise HTTPException(status_code=400, detail="缺少客户ID")
    return do_update_customer(payload.id, payload, db)