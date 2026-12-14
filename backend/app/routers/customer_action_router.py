from typing import Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text, bindparam
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.team_auth import (
    table_columns,
    table_exists,
    insert_action_log,
    user_from_headers_or_token,
    resolve_user_from_db,
)


router = APIRouter(prefix="/api/customers", tags=["customer-actions"])


class PhoneCallRequest(BaseModel):
    result: str = "connected"
    remark: Optional[str] = None
    next_follow_at: Optional[str] = None
    duration_seconds: Optional[int] = None
    can_reassign: bool = False
    reassigned_to_user_id: Optional[int] = None
    reassigned_to_user_name: Optional[str] = None


class WechatAddRequest(BaseModel):
    result: str = "added"
    remark: Optional[str] = None
    next_follow_at: Optional[str] = None


class AssignCustomerRequest(BaseModel):
    to_user_id: Optional[int] = None
    to_user_name: Optional[str] = None
    assign_type: str = "transfer"
    reason: Optional[str] = None
    remark: Optional[str] = None
    sync_tasks: bool = True


class ReleaseCustomerRequest(BaseModel):
    reason: Optional[str] = None
    remark: Optional[str] = None
    sync_tasks: bool = True


def _customer_exists(db: Session, customer_id: int) -> Dict[str, Any]:
    row = db.execute(
        text(
            """
            SELECT TOP 1 id,
                   owner_id,
                   owner_name,
                   company_name
            FROM trade_customers
            WHERE id = :id
            
            """
        ),
        {"id": customer_id},
    ).mappings().fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="客户不存在")

    return dict(row)


def _insert_interaction(db: Session, data: Dict[str, Any]):
    if not table_exists(db, "trade_customer_interactions"):
        return

    cols = table_columns(db, "trade_customer_interactions")
    final = {k: v for k, v in data.items() if k in cols}

    if not final:
        return

    keys = list(final.keys())
    sql = f"""
        INSERT INTO trade_customer_interactions ({", ".join(keys)})
        VALUES ({", ".join(":" + k for k in keys)})
    """
    db.execute(text(sql), final)


def _update_customer_dynamic(db: Session, customer_id: int, data: Dict[str, Any]):
    cols = table_columns(db, "trade_customers")
    final = {k: v for k, v in data.items() if k in cols}

    if not final:
        return

    sets = []
    params = {"id": customer_id}
    for k, v in final.items():
        if v == "__NOW__":
            sets.append(f"{k} = GETDATE()")
        else:
            sets.append(f"{k} = :{k}")
            params[k] = v

    db.execute(
        text(f"UPDATE trade_customers SET {', '.join(sets)} WHERE id = :id"),
        params,
    )


def _insert_assignment_log(
    db: Session,
    *,
    customer_id: int,
    from_user_id,
    from_user_name,
    to_user_id,
    to_user_name,
    assigned_by_user_id,
    assigned_by_user_name,
    assign_type,
    reason,
    remark,
):
    if not table_exists(db, "customer_assignment_logs"):
        return

    cols = table_columns(db, "customer_assignment_logs")
    data = {
        "customer_id": customer_id,
        "from_user_id": from_user_id,
        "from_user_name": from_user_name,
        "to_user_id": to_user_id,
        "to_user_name": to_user_name,
        "assigned_by_user_id": assigned_by_user_id,
        "assigned_by_user_name": assigned_by_user_name,
        "assign_type": assign_type,
        "reason": reason,
        "remark": remark,
    }
    data = {k: v for k, v in data.items() if k in cols}
    keys = list(data.keys())
    db.execute(
        text(
            f"""
            INSERT INTO customer_assignment_logs ({", ".join(keys)})
            VALUES ({", ".join(":" + k for k in keys)})
            """
        ),
        data,
    )


def _sync_outreach_tasks_owner(db: Session, customer_ids: list[int], owner_id, owner_name, updated_by):
    if not table_exists(db, "trade_outreach_tasks"):
        return

    cols = table_columns(db, "trade_outreach_tasks")
    update_data = {}

    if "assigned_to_user_id" in cols:
        update_data["assigned_to_user_id"] = owner_id
    if "assigned_to_name" in cols:
        update_data["assigned_to_name"] = owner_name
    if "updated_by" in cols:
        update_data["updated_by"] = updated_by
    if "updated_at" in cols:
        update_data["updated_at"] = "__NOW__"

    if not update_data:
        return

    sets = []
    params = {"customer_ids": customer_ids}
    for k, v in update_data.items():
        if v == "__NOW__":
            sets.append(f"{k} = GETDATE()")
        else:
            sets.append(f"{k} = :{k}")
            params[k] = v

    db.execute(
        text(
            f"""
            UPDATE trade_outreach_tasks
            SET {", ".join(sets)}
            WHERE customer_id IN :customer_ids
            """
        ).bindparams(bindparam("customer_ids", expanding=True)),
        params,
    )



def _require_action_user(db: Session, request: Request) -> Dict[str, Any]:
    """
    电话 / 微信 / 分配 / 释放动作必须识别到真实登录用户。
    优先从 Authorization token 解析；
    如果 token 没带上，则用 X-User-Id 回查 trade_app_users。
    """
    user = resolve_user_from_db(db, user_from_headers_or_token(request))

    if not user or not user.get("id"):
        raise HTTPException(
            status_code=401,
            detail="当前操作未识别到登录用户，请重新登录后再操作"
        )

    return user


@router.post("/{customer_id}/actions/phone-call")
def record_phone_call(
    customer_id: int,
    payload: PhoneCallRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = _require_action_user(db, request)
    customer = _customer_exists(db, customer_id)

    content = payload.remark or "电话记录"

    _insert_interaction(
        db,
        {
            "customer_id": customer_id,
            "interaction_type": "phone_call",
            "content": content,
            "direction": "outbound",
            "user_id": user.get("id"),
            "user_name": user.get("display_name"),
            "result": payload.result,
            "next_follow_at": payload.next_follow_at,
            "duration_seconds": payload.duration_seconds,
            "can_reassign": 1 if payload.can_reassign else 0,
            "reassigned_to_user_id": payload.reassigned_to_user_id,
            "reassigned_to_user_name": payload.reassigned_to_user_name,
        },
    )

    assign_status = "transferable" if payload.can_reassign or payload.result == "need_transfer" else "following"

    _update_customer_dynamic(
        db,
        customer_id,
        {
            "last_phone_result": payload.result,
            "last_action_by_user_id": user.get("id"),
            "last_action_by_user_name": user.get("display_name"),
            "last_contacted_at": "__NOW__",
            "last_interaction_type": "phone_call",
            "transferable": 1 if assign_status == "transferable" else 0,
            "assign_status": assign_status,
            "updated_at": "__NOW__",
        },
    )

    insert_action_log(
        db,
        user=user,
        action_type="phone_call",
        action_target="customer",
        target_id=customer_id,
        customer_id=customer_id,
        action_result=payload.result,
        remark=payload.remark,
    )

    db.commit()

    return {
        "success": True,
        "message": "电话记录已保存",
        "data": {
            "customer_id": customer_id,
            "company_name": customer.get("company_name"),
            "result": payload.result,
            "can_reassign": payload.can_reassign,
        },
    }


@router.post("/{customer_id}/actions/wechat-add")
def record_wechat_add(
    customer_id: int,
    payload: WechatAddRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = _require_action_user(db, request)
    customer = _customer_exists(db, customer_id)

    _insert_interaction(
        db,
        {
            "customer_id": customer_id,
            "interaction_type": "wechat_added",
            "content": payload.remark or "微信记录",
            "direction": "outbound",
            "user_id": user.get("id"),
            "user_name": user.get("display_name"),
            "result": payload.result,
            "next_follow_at": payload.next_follow_at,
        },
    )

    _update_customer_dynamic(
        db,
        customer_id,
        {
            "last_wechat_result": payload.result,
            "last_action_by_user_id": user.get("id"),
            "last_action_by_user_name": user.get("display_name"),
            "last_contacted_at": "__NOW__",
            "last_interaction_type": "wechat_added",
            "assign_status": "following",
            "updated_at": "__NOW__",
        },
    )

    insert_action_log(
        db,
        user=user,
        action_type="wechat_added",
        action_target="customer",
        target_id=customer_id,
        customer_id=customer_id,
        action_result=payload.result,
        remark=payload.remark,
    )

    db.commit()

    return {
        "success": True,
        "message": "微信记录已保存",
        "data": {
            "customer_id": customer_id,
            "company_name": customer.get("company_name"),
            "result": payload.result,
        },
    }


@router.post("/{customer_id}/actions/assign")
def assign_customer(
    customer_id: int,
    payload: AssignCustomerRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = _require_action_user(db, request)
    customer = _customer_exists(db, customer_id)

    to_user_id = payload.to_user_id
    to_user_name = (payload.to_user_name or "").strip()

    if not to_user_id and not to_user_name:
        raise HTTPException(status_code=400, detail="必须指定转交用户")

    _update_customer_dynamic(
        db,
        customer_id,
        {
            "owner_id": str(to_user_id) if to_user_id else None,
            "owner_name": to_user_name or None,
            "assigned_by": user.get("display_name"),
            "assigned_at": "__NOW__",
            "assign_status": "assigned",
            "transferable": 0,
            "updated_at": "__NOW__",
        },
    )

    _sync_outreach_tasks_owner(
        db,
        [customer_id],
        str(to_user_id) if to_user_id else None,
        to_user_name or None,
        user.get("display_name"),
    )

    _insert_assignment_log(
        db,
        customer_id=customer_id,
        from_user_id=customer.get("owner_id"),
        from_user_name=customer.get("owner_name"),
        to_user_id=to_user_id,
        to_user_name=to_user_name,
        assigned_by_user_id=user.get("id"),
        assigned_by_user_name=user.get("display_name"),
        assign_type=payload.assign_type or "transfer",
        reason=payload.reason,
        remark=payload.remark,
    )

    insert_action_log(
        db,
        user=user,
        action_type="customer_assigned",
        action_target="customer",
        target_id=customer_id,
        customer_id=customer_id,
        action_result=payload.assign_type,
        remark=payload.reason or payload.remark,
    )

    db.commit()

    return {
        "success": True,
        "message": "客户已分配/转交",
        "data": {
            "customer_id": customer_id,
            "from_user_name": customer.get("owner_name"),
            "to_user_id": to_user_id,
            "to_user_name": to_user_name,
        },
    }


@router.post("/{customer_id}/actions/release")
def release_customer(
    customer_id: int,
    payload: ReleaseCustomerRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = _require_action_user(db, request)
    customer = _customer_exists(db, customer_id)

    _update_customer_dynamic(
        db,
        customer_id,
        {
            "owner_id": None,
            "owner_name": None,
            "assigned_by": user.get("display_name"),
            "assigned_at": None,
            "assign_status": "released",
            "transferable": 1,
            "updated_at": "__NOW__",
        },
    )

    if payload.sync_tasks:
        _sync_outreach_tasks_owner(
            db,
            [customer_id],
            None,
            None,
            user.get("display_name"),
        )

    _insert_assignment_log(
        db,
        customer_id=customer_id,
        from_user_id=customer.get("owner_id"),
        from_user_name=customer.get("owner_name"),
        to_user_id=None,
        to_user_name=None,
        assigned_by_user_id=user.get("id"),
        assigned_by_user_name=user.get("display_name"),
        assign_type="release",
        reason=payload.reason,
        remark=payload.remark,
    )

    insert_action_log(
        db,
        user=user,
        action_type="customer_released",
        action_target="customer",
        target_id=customer_id,
        customer_id=customer_id,
        action_result="released",
        remark=payload.reason or payload.remark,
    )

    db.commit()

    return {
        "success": True,
        "message": "客户已释放",
        "data": {
            "customer_id": customer_id,
            "from_user_name": customer.get("owner_name"),
        },
    }
