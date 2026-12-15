"""
[FILE ROLE NOTE] 开发信任务中心路由
功能: 任务列表、任务详情、任务事件时间轴等接口入口。任务中心页面主要依赖它。
调用方: 任务中心 /api/outreach/tasks*
依赖: 调用 outreach_task_service 与 schema
删除建议: 不能删；任务中心会直接不可用
"""
from typing import Optional, List, Set

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text, bindparam
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.team_auth import insert_action_log, resolve_user_from_db, user_from_headers_or_token
from app.schemas.outreach_task_schema import (
    OutreachTaskBatchDeleteRequest,
    OutreachTaskBatchGenerateRequest,
    OutreachTaskBatchGenerateResponse,
    OutreachTaskDeleteData,
    OutreachTaskDeleteResponse,
    OutreachTaskItem,
    OutreachTaskListData,
    OutreachTaskListResponse,
    OutreachTaskSendResponse,
    OutreachTaskUpdateRequest,
    OutreachTaskUpdateResponse,
)
from app.services.outreach_task_service import OutreachTaskService

router = APIRouter(prefix="/api/outreach/tasks", tags=["outreach-tasks"])


class OutreachTaskBatchAssignMailRequest(BaseModel):
    task_ids: List[int] = Field(default_factory=list)
    mail_account_id: int


class OutreachTaskAssignOwnerRequest(BaseModel):
    customer_ids: List[int] = Field(default_factory=list)
    owner_name: Optional[str] = None
    owner_id: Optional[str] = None
    updated_by: Optional[str] = None




def _safe_int(value, default: int = 0) -> int:
    try:
        if value in (None, ""):
            return default
        return int(value)
    except Exception:
        return default


def _safe_optional_int(value):
    try:
        if value in (None, ""):
            return None
        return int(value)
    except Exception:
        return None


def _safe_str(value) -> str:
    if value is None:
        return ""
    return str(value)


def _normalize_task_item(item: dict) -> OutreachTaskItem:
    return OutreachTaskItem(
        id=_safe_int(item.get("id")),
        customer_id=_safe_optional_int(item.get("customer_id")),
        company_name=_safe_str(item.get("company_name")),
        contact_name=_safe_str(item.get("contact_name")),
        email=_safe_str(item.get("email")),
        scene_key=_safe_str(item.get("scene_key")),
        mail_account_id=_safe_optional_int(item.get("mail_account_id")),
        mail_account_name=_safe_str(item.get("mail_account_name")),
        mail_account_email=_safe_str(item.get("mail_account_email")),
        subject=_safe_str(item.get("subject")),
        body=_safe_str(item.get("body")),
        review_status=_safe_str(item.get("review_status")) or "pending",
        send_status=_safe_str(item.get("send_status")) or "draft",
        reply_status=_safe_str(item.get("reply_status")) or "none",
        open_count=_safe_int(item.get("open_count")),
        open_level=_safe_int(item.get("open_level")),
        first_opened_at=item.get("first_opened_at") or "",
        last_opened_at=item.get("last_opened_at") or "",
        call_count=_safe_int(item.get("call_count")),
        wechat_count=_safe_int(item.get("wechat_count")),
        owner_name=_safe_str(item.get("owner_name")),
        owner_id=_safe_str(item.get("owner_id")),
        last_called_at=item.get("last_called_at") or "",
        last_wechat_at=item.get("last_wechat_at") or "",
        updated_at=item.get("updated_at") or "",
        error_message=item.get("error_message"),
    )


def _task_attr_get_columns(db: Session, table_name: str) -> Set[str]:
    try:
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
        return {str(row[0]) for row in rows}
    except Exception:
        return set()


def _task_attr_find_recent_task_rows(
    db: Session,
    *,
    customer_ids: list[int],
    scene_key: Optional[str] = None,
    mail_account_id: Optional[int] = None,
):
    if not customer_ids:
        return []

    task_columns = _task_attr_get_columns(db, "trade_outreach_tasks")
    if not task_columns:
        return []

    where = ["customer_id IN :customer_ids"]
    params = {"customer_ids": customer_ids}

    if scene_key and "scene_key" in task_columns:
        where.append("scene_key = :scene_key")
        params["scene_key"] = scene_key

    if mail_account_id and "mail_account_id" in task_columns:
        where.append("mail_account_id = :mail_account_id")
        params["mail_account_id"] = mail_account_id

    if "updated_at" in task_columns:
        where.append("updated_at >= DATEADD(MINUTE, -30, GETDATE())")
        order_field = "updated_at"
    elif "created_at" in task_columns:
        where.append("created_at >= DATEADD(MINUTE, -30, GETDATE())")
        order_field = "created_at"
    else:
        order_field = "id"

    rows = db.execute(
        text(
            f"""
            SELECT TOP 500 id, customer_id
            FROM trade_outreach_tasks
            WHERE {" AND ".join(where)}
            ORDER BY {order_field} DESC, id DESC
            
            """
        ).bindparams(bindparam("customer_ids", expanding=True)),
        params,
    ).mappings().fetchall()

    return [dict(row) for row in rows]


def _task_attr_log_email_drafts(
    db: Session,
    *,
    user: dict,
    data,
    scene_key: Optional[str] = None,
    mail_account_id: Optional[int] = None,
):
    if not isinstance(data, dict):
        return

    customer_ids = data.get("selected_customer_ids") or data.get("customer_ids") or []

    if isinstance(customer_ids, str):
        customer_ids = [x for x in customer_ids.split(",") if x.strip()]

    customer_ids = sorted({int(x) for x in customer_ids if str(x or "").isdigit() and int(x) > 0})

    # 如果返回里直接有 task_ids，优先用 task_ids
    direct_task_ids = data.get("task_ids") or data.get("created_task_ids") or data.get("generated_task_ids") or []
    if isinstance(direct_task_ids, str):
        direct_task_ids = [x for x in direct_task_ids.split(",") if x.strip()]
    direct_task_ids = sorted({int(x) for x in direct_task_ids if str(x or "").isdigit() and int(x) > 0})

    rows = []

    if direct_task_ids:
        rows = db.execute(
            text(
                """
                SELECT id, customer_id
                FROM trade_outreach_tasks
                WHERE id IN :task_ids
                """
            ).bindparams(bindparam("task_ids", expanding=True)),
            {"task_ids": direct_task_ids},
        ).mappings().fetchall()
        rows = [dict(row) for row in rows]
    else:
        rows = _task_attr_find_recent_task_rows(
            db,
            customer_ids=customer_ids,
            scene_key=scene_key,
            mail_account_id=mail_account_id,
        )

    user_id = user.get("id")
    user_name = user.get("display_name") or user.get("username") or "未知用户"

    task_columns = _task_attr_get_columns(db, "trade_outreach_tasks")
    task_ids = [int(row["id"]) for row in rows if row.get("id")]

    if task_ids:
        set_parts = []
        params = {"task_ids": task_ids}

        if "created_by_user_id" in task_columns:
            set_parts.append("created_by_user_id = :user_id")
            params["user_id"] = user_id

        if "created_by_user_name" in task_columns:
            set_parts.append("created_by_user_name = :user_name")
            params["user_name"] = user_name

        if "assigned_to_user_id" in task_columns:
            set_parts.append("assigned_to_user_id = :user_id")
            params["user_id"] = user_id

        if "assigned_to_name" in task_columns:
            set_parts.append("assigned_to_name = :user_name")
            params["user_name"] = user_name

        if set_parts:
            db.execute(
                text(
                    f"""
                    UPDATE trade_outreach_tasks
                    SET {", ".join(set_parts)}
                    WHERE id IN :task_ids
                    """
                ).bindparams(bindparam("task_ids", expanding=True)),
                params,
            )

    if rows:
        for row in rows:
            insert_action_log(
                db,
                user=user,
                action_type="email_draft_created",
                action_target="outreach_task",
                target_id=int(row["id"]),
                task_id=int(row["id"]),
                customer_id=int(row["customer_id"]) if row.get("customer_id") else None,
                action_result="created",
                remark="批量生成开发信草稿",
            )
    else:
        insert_action_log(
            db,
            user=user,
            action_type="email_draft_created",
            action_target="outreach_task",
            action_result="created_no_task_id",
            remark="批量生成开发信草稿，但未识别到 task_id",
        )

    db.commit()


def _task_attr_log_email_sent(db: Session, *, user: dict, task_id: int, data=None):
    customer_id = None

    try:
        row = db.execute(
            text(
                """
                SELECT TOP 1 customer_id
                FROM trade_outreach_tasks
                WHERE id = :task_id
                
                """
            ),
            {"task_id": task_id},
        ).mappings().fetchone()
        if row and row.get("customer_id"):
            customer_id = int(row["customer_id"])
    except Exception:
        customer_id = None

    insert_action_log(
        db,
        user=user,
        action_type="email_sent",
        action_target="outreach_task",
        target_id=task_id,
        task_id=task_id,
        customer_id=customer_id,
        action_result="sent",
        remark="开发信发送成功",
    )
    db.commit()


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


@router.get("", response_model=OutreachTaskListResponse)
def get_outreach_tasks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    scene_key: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    date: Optional[str] = Query(None),
    open_level: Optional[int] = Query(None, ge=0, le=3),
    has_called: Optional[bool] = Query(None),
    has_wechat_added: Optional[bool] = Query(None),
    owner_name: Optional[str] = Query(None),
    unassigned_only: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
) -> OutreachTaskListResponse:
    data = OutreachTaskService.list_outreach_tasks(
        db,
        page=page,
        page_size=page_size,
        scene_key=scene_key,
        status=status,
        keyword=keyword,
        date=date,
        open_level=open_level,
        has_called=has_called,
        has_wechat_added=has_wechat_added,
        owner_name=owner_name,
        unassigned_only=unassigned_only,
    )
    raw_items = data.get("items", []) if isinstance(data, dict) else []
    items = []
    for row in raw_items:
        if isinstance(row, dict):
            items.append(_normalize_task_item(row))
        else:
            try:
                items.append(_normalize_task_item(dict(row)))
            except Exception:
                items.append(_normalize_task_item({}))

    payload = OutreachTaskListData(
        items=items,
        total=_safe_int(data.get("total") if isinstance(data, dict) else 0),
        page=_safe_int(data.get("page") if isinstance(data, dict) else page, page),
        page_size=_safe_int(data.get("page_size") if isinstance(data, dict) else page_size, page_size),
    )
    return OutreachTaskListResponse(success=True, data=payload)


@router.get("/{task_id}")
def get_outreach_task_detail(
    task_id: int,
    db: Session = Depends(get_db),
):
    try:
        data = OutreachTaskService._get_task_detail(db, task_id)
        return {
            "success": True,
            "data": data,
            "message": "任务详情获取成功",
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取任务详情失败: {str(e)}")


@router.get("/{task_id}/events")
def get_outreach_task_events(
    task_id: int,
    db: Session = Depends(get_db),
):
    try:
        data = OutreachTaskService.get_outreach_task_events(db, task_id)
        return {
            "success": True,
            "data": data,
            "message": "任务事件时间轴获取成功",
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取任务事件失败: {str(e)}")




@router.post("/assign-owner")
def assign_owner_for_tasks(payload: OutreachTaskAssignOwnerRequest, db: Session = Depends(get_db)):
    try:
        data = OutreachTaskService.assign_owner_for_customer_tasks(
            db,
            customer_ids=payload.customer_ids,
            owner_name=payload.owner_name,
            owner_id=payload.owner_id,
            updated_by=payload.updated_by,
        )
        return {"success": True, "data": data, "message": "任务负责人已更新"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新任务负责人失败: {str(e)}")

@router.post("/batch-generate", response_model=OutreachTaskBatchGenerateResponse)
def batch_generate_outreach_tasks(
    request: Request,
    payload: OutreachTaskBatchGenerateRequest,
    db: Session = Depends(get_db),
) -> OutreachTaskBatchGenerateResponse:
    try:
        user = resolve_user_from_db(db, user_from_headers_or_token(request))

        data = OutreachTaskService.batch_generate_outreach_tasks(
            db,
            scene_key=payload.scene_key,
            customer_source=payload.customer_source,
            mail_account_id=payload.mail_account_id,
            limit=payload.limit,
            force_regenerate=payload.force_regenerate,
            preferred_identity_key=payload.preferred_identity_key,
        )

        _task_attr_log_email_drafts(
            db,
            user=user,
            data=data,
            scene_key=payload.scene_key,
            mail_account_id=payload.mail_account_id,
        )

        return OutreachTaskBatchGenerateResponse(
            success=True,
            message="批量开发信草稿生成完成",
            data=data,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"批量生成开发信失败: {str(e)}")


@router.post("/batch-delete", response_model=OutreachTaskDeleteResponse)
def batch_delete_outreach_tasks(
    payload: OutreachTaskBatchDeleteRequest,
    db: Session = Depends(get_db),
) -> OutreachTaskDeleteResponse:
    try:
        data = OutreachTaskService.batch_delete_outreach_tasks(
            db,
            task_ids=payload.task_ids,
        )
        return OutreachTaskDeleteResponse(
            success=True,
            message="批量删除成功",
            data=OutreachTaskDeleteData(**data),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"批量删除任务失败: {str(e)}")


@router.post("/batch-assign-mail-account")
def batch_assign_mail_account(
    payload: OutreachTaskBatchAssignMailRequest,
    db: Session = Depends(get_db),
):
    try:
        task_ids = sorted({int(task_id) for task_id in payload.task_ids if int(task_id) > 0})
        if not task_ids:
            raise HTTPException(status_code=400, detail="请选择任务")

        task_columns = get_table_columns(db, "trade_outreach_tasks")
        if not task_columns:
            raise HTTPException(status_code=500, detail="trade_outreach_tasks 表不存在或无法读取字段")

        if "mail_account_id" not in task_columns:
            raise HTTPException(status_code=500, detail="trade_outreach_tasks 表缺少 mail_account_id 字段")

        mail_columns = get_table_columns(db, "trade_mail_accounts")
        if not mail_columns:
            raise HTTPException(status_code=500, detail="trade_mail_accounts 表不存在或无法读取字段")

        select_fields = ["id"]
        if "status" in mail_columns:
            select_fields.append("status")

        mail_sql = f"""
            SELECT TOP 1 {', '.join(select_fields)}
            FROM trade_mail_accounts
            WHERE id = :mail_account_id
            
        """

        mail_account = db.execute(
            text(mail_sql),
            {"mail_account_id": payload.mail_account_id},
        ).mappings().first()

        if not mail_account:
            raise HTTPException(status_code=404, detail="邮箱账号不存在")

        if "status" in mail_columns:
            status_value = str(mail_account.get("status") or "").lower().strip()
            if status_value and status_value not in {"active", "enabled", "1", "true"}:
                raise HTTPException(status_code=400, detail="该邮箱账号未启用，无法应用")

        existing_task_ids = db.execute(
            text("SELECT id FROM trade_outreach_tasks WHERE id IN :task_ids")
            .bindparams(bindparam("task_ids", expanding=True)),
            {"task_ids": task_ids},
        ).fetchall()

        if not existing_task_ids:
            raise HTTPException(status_code=404, detail="未找到可更新的任务")

        set_clauses = ["mail_account_id = :mail_account_id"]
        if "updated_at" in task_columns:
            set_clauses.append("updated_at = GETDATE()")

        update_sql = f"""
            UPDATE trade_outreach_tasks
            SET {', '.join(set_clauses)}
            WHERE id IN :task_ids
        """

        result = db.execute(
            text(update_sql).bindparams(bindparam("task_ids", expanding=True)),
            {
                "mail_account_id": payload.mail_account_id,
                "task_ids": task_ids,
            },
        )
        db.commit()

        return {
            "success": True,
            "message": "批量应用邮箱成功",
            "data": {
                "task_ids": task_ids,
                "mail_account_id": payload.mail_account_id,
                "updated_count": int(result.rowcount or 0),
            },
        }

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"批量应用邮箱失败: {str(e)}")


@router.put("/{task_id}", response_model=OutreachTaskUpdateResponse)
def update_outreach_task(
    task_id: int,
    payload: OutreachTaskUpdateRequest,
    db: Session = Depends(get_db),
) -> OutreachTaskUpdateResponse:
    try:
        data = OutreachTaskService.update_outreach_task(
            db,
            task_id=task_id,
            payload=payload.model_dump(exclude_unset=True),
        )
        return OutreachTaskUpdateResponse(
            success=True,
            message="任务更新成功",
            data=data,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新任务失败: {str(e)}")


@router.delete("/{task_id}", response_model=OutreachTaskDeleteResponse)
def delete_outreach_task(
    task_id: int,
    db: Session = Depends(get_db),
) -> OutreachTaskDeleteResponse:
    try:
        data = OutreachTaskService.delete_outreach_task(
            db,
            task_id=task_id,
        )
        return OutreachTaskDeleteResponse(
            success=True,
            message="任务删除成功",
            data=OutreachTaskDeleteData(**data),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除任务失败: {str(e)}")


@router.post("/{task_id}/send", response_model=OutreachTaskSendResponse)
async def send_outreach_task(
    task_id: int,
    request: Request,
    db: Session = Depends(get_db),
) -> OutreachTaskSendResponse:
    try:
        data = await OutreachTaskService.send_outreach_task(
            db,
            task_id=task_id,
        )
        return OutreachTaskSendResponse(
            success=True,
            message="任务发送成功",
            data=data,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"发送任务失败: {str(e)}")
