from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.team_auth import password_hash, user_from_headers_or_token


router = APIRouter(prefix="/api/team", tags=["team"])


class CreateUserRequest(BaseModel):
    username: str
    display_name: str
    password: str = "123456"
    role: str = "sales"
    status: str = "active"
    phone: Optional[str] = None
    email: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    password: str


class DeleteUserRequest(BaseModel):
    mode: str = "release"  # release | reassign | disable
    reassign_to_user_id: Optional[int] = None
    reassign_to_user_name: Optional[str] = None
    remark: Optional[str] = None


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    rows = db.execute(
        text(
            """
            SELECT id, username, display_name, role, status, phone, email, created_at
            FROM trade_app_users
            WHERE COALESCE(status, 'active') <> 'deleted'
            ORDER BY id ASC
            """
        )
    ).mappings().fetchall()

    return {
        "success": True,
        "data": {
            "users": [dict(r) for r in rows]
        },
    }


@router.post("/users")
def create_user(payload: CreateUserRequest, db: Session = Depends(get_db)):
    username = (payload.username or "").strip()
    display_name = (payload.display_name or "").strip()
    role = (payload.role or "sales").strip()
    status = (payload.status or "active").strip()

    if not username or not display_name:
        raise HTTPException(status_code=400, detail="username/display_name 不能为空")

    exists = db.execute(
        text("SELECT TOP 1 id FROM trade_app_users WHERE username = :username "),
        {"username": username},
    ).fetchone()

    if exists:
        raise HTTPException(status_code=400, detail="账号已存在")

    db.execute(
        text(
            """
            INSERT INTO trade_app_users
              (username, display_name, password_hash, role, status, phone, email, created_at, updated_at)
            VALUES
              (:username, :display_name, :password_hash, :role, :status, :phone, :email, GETDATE(), GETDATE())
            """
        ),
        {
            "username": username,
            "display_name": display_name,
            "password_hash": password_hash(payload.password or "123456"),
            "role": role,
            "status": status,
            "phone": payload.phone,
            "email": payload.email,
        },
    )
    db.commit()

    return {
        "success": True,
        "message": "用户创建成功",
        "data": {
            "username": username,
            "display_name": display_name,
            "role": role,
            "status": status,
        },
    }



@router.post("/users/{user_id}/reset-password")
def reset_user_password(user_id: int, payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    new_password = payload.password or ""

    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码至少 6 位")

    row = db.execute(
        text(
            """
            SELECT TOP 1 id, username, display_name
            FROM trade_app_users
            WHERE id = :user_id
            
            """
        ),
        {"user_id": user_id},
    ).mappings().fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="用户不存在")

    db.execute(
        text(
            """
            UPDATE trade_app_users
            SET password_hash = :password_hash,
                updated_at = GETDATE()
            WHERE id = :user_id
            """
        ),
        {
            "password_hash": password_hash(new_password),
            "user_id": user_id,
        },
    )
    db.commit()

    return {
        "success": True,
        "message": "密码已重置",
        "data": {
            "user_id": user_id,
            "username": row["username"],
            "display_name": row["display_name"],
            "new_password": new_password,
        },
    }



@router.post("/users/{user_id}/delete")
def delete_team_user(user_id: int, payload: DeleteUserRequest, db: Session = Depends(get_db)):
    """
    删除业务员 = 软删除。
    不物理删除 trade_app_users，避免历史电话、微信、客户流转、贡献记录断链。
    默认将该员工名下客户释放回公海；也支持转交给其他员工。
    """
    mode = (payload.mode or "release").strip().lower()

    if mode not in {"release", "reassign", "disable"}:
        raise HTTPException(status_code=400, detail="mode 只能是 release / reassign / disable")

    user = db.execute(
        text(
            """
            SELECT TOP 1 id, username, display_name, role, status
            FROM trade_app_users
            WHERE id = :user_id
            
            """
        ),
        {"user_id": user_id},
    ).mappings().fetchone()

    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    if str(user.get("role") or "") == "admin":
        raise HTTPException(status_code=400, detail="管理员账号不允许在这里删除")

    if str(user.get("status") or "") == "deleted":
        return {
            "success": True,
            "message": "该用户已经删除",
            "data": {
                "user_id": user_id,
                "username": user["username"],
                "display_name": user["display_name"],
                "affected_customers": 0,
            },
        }

    old_user_name = user["display_name"] or user["username"] or ""

    affected_customers = 0
    affected_tasks = 0

    # 只停用，不处理客户
    if mode == "disable":
        db.execute(
            text(
                """
                UPDATE trade_app_users
                SET status = 'deleted',
                    updated_at = GETDATE()
                WHERE id = :user_id
                """
            ),
            {"user_id": user_id},
        )

        db.commit()

        return {
            "success": True,
            "message": "业务员已删除",
            "data": {
                "user_id": user_id,
                "username": user["username"],
                "display_name": old_user_name,
                "mode": mode,
                "affected_customers": 0,
                "affected_tasks": 0,
            },
        }

    # 转交客户
    if mode == "reassign":
        to_user_id = payload.reassign_to_user_id
        to_user_name = (payload.reassign_to_user_name or "").strip()

        if not to_user_id and not to_user_name:
            raise HTTPException(status_code=400, detail="转交模式必须指定接收人")

        if to_user_id:
            target_user = db.execute(
                text(
                    """
                    SELECT TOP 1 id, username, display_name, status
                    FROM trade_app_users
                    WHERE id = :to_user_id
                    
                    """
                ),
                {"to_user_id": to_user_id},
            ).mappings().fetchone()

            if not target_user:
                raise HTTPException(status_code=404, detail="接收人不存在")

            if str(target_user.get("status") or "") != "active":
                raise HTTPException(status_code=400, detail="接收人不是启用状态")

            to_user_name = target_user["display_name"] or target_user["username"]

        result = db.execute(
            text(
                """
                UPDATE trade_customers
                SET owner_id = :to_user_id,
                    owner_name = :to_user_name,
                    assigned_by = '系统-删除员工转交',
                    assigned_at = GETDATE(),
                    assign_status = 'assigned',
                    transferable = 0,
                    updated_at = GETDATE()
                WHERE owner_id = :old_user_id
                   OR owner_name = :old_user_name
                """
            ),
            {
                "to_user_id": str(to_user_id) if to_user_id else None,
                "to_user_name": to_user_name,
                "old_user_id": str(user_id),
                "old_user_name": old_user_name,
            },
        )
        affected_customers = int(result.rowcount or 0)

        try:
            task_result = db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET assigned_to_user_id = :to_user_id,
                        assigned_to_name = :to_user_name,
                        updated_at = GETDATE()
                    WHERE assigned_to_user_id = :old_user_id
                       OR assigned_to_name = :old_user_name
                    """
                ),
                {
                    "to_user_id": str(to_user_id) if to_user_id else None,
                    "to_user_name": to_user_name,
                    "old_user_id": str(user_id),
                    "old_user_name": old_user_name,
                },
            )
            affected_tasks = int(task_result.rowcount or 0)
        except Exception:
            affected_tasks = 0

        db.execute(
            text(
                """
                INSERT INTO customer_assignment_logs
                  (customer_id, from_user_id, from_user_name, to_user_id, to_user_name,
                   assigned_by_user_id, assigned_by_user_name, assign_type, reason, remark, created_at)
                SELECT
                  id,
                  :from_user_id,
                  :from_user_name,
                  :to_user_id,
                  :to_user_name,
                  NULL,
                  '系统',
                  'delete_user_reassign',
                  '删除业务员时转交客户',
                  :remark,
                  GETDATE()
                FROM trade_customers
                WHERE owner_id = :to_user_id
                  AND owner_name = :to_user_name
                """
            ),
            {
                "from_user_id": user_id,
                "from_user_name": old_user_name,
                "to_user_id": to_user_id,
                "to_user_name": to_user_name,
                "remark": payload.remark or "",
            },
        )

    # 默认释放客户
    if mode == "release":
        result = db.execute(
            text(
                """
                UPDATE trade_customers
                SET owner_id = NULL,
                    owner_name = NULL,
                    assigned_by = '系统-删除员工释放',
                    assigned_at = NULL,
                    assign_status = 'released',
                    transferable = 1,
                    updated_at = GETDATE()
                WHERE owner_id = :old_user_id
                   OR owner_name = :old_user_name
                """
            ),
            {
                "old_user_id": str(user_id),
                "old_user_name": old_user_name,
            },
        )
        affected_customers = int(result.rowcount or 0)

        try:
            task_result = db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET assigned_to_user_id = NULL,
                        assigned_to_name = NULL,
                        updated_at = GETDATE()
                    WHERE assigned_to_user_id = :old_user_id
                       OR assigned_to_name = :old_user_name
                    """
                ),
                {
                    "old_user_id": str(user_id),
                    "old_user_name": old_user_name,
                },
            )
            affected_tasks = int(task_result.rowcount or 0)
        except Exception:
            affected_tasks = 0

        db.execute(
            text(
                """
                INSERT INTO customer_assignment_logs
                  (customer_id, from_user_id, from_user_name, to_user_id, to_user_name,
                   assigned_by_user_id, assigned_by_user_name, assign_type, reason, remark, created_at)
                SELECT
                  id,
                  :from_user_id,
                  :from_user_name,
                  NULL,
                  NULL,
                  NULL,
                  '系统',
                  'delete_user_release',
                  '删除业务员时释放客户',
                  :remark,
                  GETDATE()
                FROM trade_customers
                WHERE assign_status = 'released'
                  AND transferable = 1
                  AND assigned_by = '系统-删除员工释放'
                """
            ),
            {
                "from_user_id": user_id,
                "from_user_name": old_user_name,
                "remark": payload.remark or "",
            },
        )

    # 最后软删除员工
    db.execute(
        text(
            """
            UPDATE trade_app_users
            SET status = 'deleted',
                updated_at = GETDATE()
            WHERE id = :user_id
            """
        ),
        {"user_id": user_id},
    )

    db.commit()

    return {
        "success": True,
        "message": "业务员已删除",
        "data": {
            "user_id": user_id,
            "username": user["username"],
            "display_name": old_user_name,
            "mode": mode,
            "affected_customers": affected_customers,
            "affected_tasks": affected_tasks,
        },
    }



@router.get("/action-details")
def team_action_details(
    user_id: int = Query(...),
    action_type: str = Query(...),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """
    查看某个员工的电话 / 微信明细。
    action_type 支持：
    - phone_call
    - wechat_added
    """
    action_type = (action_type or "").strip()

    if action_type not in {"phone_call", "wechat_added"}:
        raise HTTPException(status_code=400, detail="action_type 只能是 phone_call 或 wechat_added")

    user = db.execute(
        text(
            """
            SELECT TOP 1 id, username, display_name, role, status
            FROM trade_app_users
            WHERE id = :user_id
            
            """
        ),
        {"user_id": user_id},
    ).mappings().fetchone()

    if not user:
        raise HTTPException(status_code=404, detail="员工不存在")

    params = {
        "user_id": user_id,
        "action_type": action_type,
        "offset": (page - 1) * page_size,
        "page_size": page_size,
    }

    where_sql = """
        ual.user_id = :user_id
        AND ual.action_type = :action_type
    """

    if date_from:
        where_sql += " AND ual.created_at >= :date_from"
        params["date_from"] = date_from

    if date_to:
        where_sql += " AND ual.created_at < DATEADD(DAY, 1, :date_to)"
        params["date_to"] = date_to

    total_row = db.execute(
        text(
            f"""
            SELECT COUNT(*)
            FROM trade_user_action_logs ual
            WHERE {where_sql}
            """
        ),
        params,
    ).fetchone()

    total = int(total_row[0] or 0) if total_row else 0

    rows = db.execute(
        text(
            f"""
            SELECT
              ual.id,
              ual.user_id,
              COALESCE(ual.user_name, '') AS user_name,
              ual.action_type,
              ual.action_result,
              ual.remark,
              ual.customer_id,
              ual.task_id,
              ual.created_at,

              c.id AS customer_real_id,
              COALESCE(c.company_name, '') AS company_name,
              COALESCE(c.contact_name, '') AS contact_name,
              COALESCE(c.email, '') AS email,
              COALESCE(c.phone, '') AS phone,
              COALESCE(c.website, '') AS website,
              COALESCE(c.owner_name, '') AS owner_name,
              COALESCE(c.industry, '') AS industry
            FROM trade_user_action_logs ual
            LEFT JOIN trade_customers c ON c.id = ual.customer_id
            WHERE {where_sql}
            ORDER BY ual.created_at DESC, ual.id DESC
            OFFSET :offset ROWS FETCH NEXT :page_size ROWS ONLY
            """
        ),
        params,
    ).mappings().fetchall()

    items = []
    for row in rows:
        items.append({
            "id": row["id"],
            "user_id": row["user_id"],
            "user_name": row["user_name"],
            "action_type": row["action_type"],
            "action_result": row["action_result"],
            "remark": row["remark"],
            "customer_id": row["customer_id"],
            "task_id": row["task_id"],
            "created_at": row["created_at"],

            "company_name": row["company_name"],
            "contact_name": row["contact_name"],
            "email": row["email"],
            "phone": row["phone"],
            "website": row["website"],
            "owner_name": row["owner_name"],
            "industry": row["industry"],
        })

    return {
        "success": True,
        "data": {
            "user": {
                "id": user["id"],
                "username": user["username"],
                "display_name": user["display_name"],
                "role": user["role"],
                "status": user["status"],
            },
            "action_type": action_type,
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        },
    }


@router.get("/performance")
def team_performance(
    request: Request,
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    _ = user_from_headers_or_token(request)

    params = {}
    date_sql = ""
    if date_from:
        date_sql += " AND created_at >= :date_from"
        params["date_from"] = date_from
    if date_to:
        date_sql += " AND created_at < DATEADD(DAY, 1, :date_to)"
        params["date_to"] = date_to

    users = db.execute(
        text(
            """
            SELECT id, username, display_name, role, status
            FROM trade_app_users
            WHERE COALESCE(status, 'active') <> 'deleted'
            ORDER BY id ASC
            """
        )
    ).mappings().fetchall()

    result = {}
    for u in users:
        uid = int(u["id"])
        result[uid] = {
            "user_id": uid,
            "username": u["username"],
            "user_name": u["display_name"],
            "role": u["role"],
            "status": u["status"],
            "discovery_task_count": 0,
            "email_draft_count": 0,
            "email_sent_count": 0,
            "phone_call_count": 0,
            "wechat_added_count": 0,
            "customer_assigned_count": 0,
            "customer_released_count": 0,
            "current_customer_count": 0,
            "transferred_out_count": 0,
            "transferred_in_count": 0,
        }

    def ensure_user(uid, name="未知用户"):
        if uid is None:
            uid = 0
        uid = int(uid or 0)
        if uid not in result:
            result[uid] = {
                "user_id": uid,
                "username": "",
                "user_name": name or "未知用户",
                "role": "unknown",
                "status": "active",
                "discovery_task_count": 0,
                "email_draft_count": 0,
                "email_sent_count": 0,
                "phone_call_count": 0,
                "wechat_added_count": 0,
                "customer_assigned_count": 0,
                "customer_released_count": 0,
                "current_customer_count": 0,
                "transferred_out_count": 0,
                "transferred_in_count": 0,
            }
        return result[uid]

    action_rows = db.execute(
        text(
            f"""
            SELECT user_id, COALESCE(user_name, '') AS user_name, action_type, COUNT(*) AS cnt
            FROM trade_user_action_logs
            WHERE 1=1 {date_sql}
            GROUP BY user_id, user_name, action_type
            """
        ),
        params,
    ).mappings().fetchall()

    action_map = {
        "discovery_task_created": "discovery_task_count",
        "email_draft_created": "email_draft_count",
        "email_sent": "email_sent_count",
        "phone_call": "phone_call_count",
        "wechat_added": "wechat_added_count",
        "customer_assigned": "customer_assigned_count",
        "customer_released": "customer_released_count",
    }

    for row in action_rows:
        uid = row["user_id"]
        data = ensure_user(uid, row["user_name"])
        key = action_map.get(row["action_type"])
        if key:
            data[key] += int(row["cnt"] or 0)

    # 当前负责客户数
    rows = db.execute(
        text(
            """
            SELECT owner_id, COALESCE(owner_name, '') AS owner_name, COUNT(*) AS cnt
            FROM trade_customers
            WHERE COALESCE(owner_id, '') <> '' OR COALESCE(owner_name, '') <> ''
            GROUP BY owner_id, owner_name
            """
        )
    ).mappings().fetchall()

    for row in rows:
        raw_uid = row["owner_id"]
        uid = int(raw_uid) if str(raw_uid or "").isdigit() else 0
        data = ensure_user(uid, row["owner_name"])
        data["current_customer_count"] += int(row["cnt"] or 0)

    # 转入/转出
    assign_rows = db.execute(
        text(
            f"""
            SELECT
              from_user_id,
              COALESCE(from_user_name, '') AS from_user_name,
              to_user_id,
              COALESCE(to_user_name, '') AS to_user_name,
              assign_type,
              COUNT(*) AS cnt
            FROM customer_assignment_logs
            WHERE 1=1 {date_sql}
            GROUP BY from_user_id, from_user_name, to_user_id, to_user_name, assign_type
            """
        ),
        params,
    ).mappings().fetchall()

    for row in assign_rows:
        cnt = int(row["cnt"] or 0)
        if row["from_user_id"]:
            ensure_user(row["from_user_id"], row["from_user_name"])["transferred_out_count"] += cnt
        if row["to_user_id"]:
            ensure_user(row["to_user_id"], row["to_user_name"])["transferred_in_count"] += cnt

    visible_user_ids_for_performance = {
        int(u["id"]) for u in users
        if u.get("id") is not None
    }

    visible_users_for_performance = [
        item for item in result.values()
        if int(item.get("user_id") or 0) in visible_user_ids_for_performance
    ]

    return {
        "success": True,
        "data": {
            "users": visible_users_for_performance,
            "date_from": date_from,
            "date_to": date_to,
        },
    }
