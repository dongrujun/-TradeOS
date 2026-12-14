"""
[FILE ROLE NOTE] 开发信任务服务
功能: 负责任务列表、任务详情、事件时间轴、任务筛选聚合等核心逻辑。
调用方: outreach_task_router.py
依赖: 依赖 trade_outreach_tasks、trade_mail_accounts、trade_email_events、trade_customer_interactions
删除建议: 不能删；任务中心主逻辑在这里
"""
from __future__ import annotations

import os
import uuid
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import text, bindparam
from sqlalchemy.orm import Session

from app.modules.outreach.service import batch_planner_run_for_customers
from app.services.google_oauth_service import GoogleOAuthService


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


class OutreachTaskService:
    @staticmethod
    def list_active_mail_accounts(db: Session) -> List[Dict[str, Any]]:
        sql = text(
            """
            SELECT
                id,
                COALESCE(account_name, email, '') AS account_name,
                COALESCE(email, '') AS email,
                COALESCE(status, 'inactive') AS status,
                COALESCE(daily_limit, 0) AS daily_limit,
                COALESCE(used_today, 0) AS used_today
            FROM trade_mail_accounts
            WHERE status = 'active'
            ORDER BY id DESC
            """
        )
        rows = db.execute(sql).mappings().all()
        return [dict(row) for row in rows]

    @staticmethod
    def _validate_mail_account(db: Session, mail_account_id: Optional[int]) -> None:
        if mail_account_id is None:
            return

        sql = text(
            """
            SELECT TOP 1 id
            FROM trade_mail_accounts
            WHERE id = :mail_account_id
            
            """
        )
        row = db.execute(sql, {"mail_account_id": mail_account_id}).mappings().first()
        if not row:
            raise ValueError("发送邮箱不存在")

    @staticmethod
    def _get_task_detail(db: Session, task_id: int) -> Dict[str, Any]:
        detail_sql = text(
            """
            SELECT TOP 1
                ot.id,
                ot.customer_id,
                COALESCE(c.company_name, '') AS company_name,
                COALESCE(c.contact_name, '') AS contact_name,
                COALESCE(c.email, '') AS email,
                COALESCE(ot.assigned_to_name, c.owner_name, '') AS owner_name,
                COALESCE(ot.assigned_to_user_id, c.owner_id, '') AS owner_id,
                COALESCE(ot.stage, '') AS scene_key,
                COALESCE(ot.mail_account_id, 0) AS mail_account_id,
                COALESCE(ma.account_name, '') AS mail_account_name,
                COALESCE(ma.email, '') AS mail_account_email,
                COALESCE(ot.subject, '') AS subject,
                COALESCE(ot.body, '') AS body,
                COALESCE(ot.review_status, 'pending') AS review_status,
                COALESCE(ot.send_status, 'draft') AS send_status,
                COALESCE(ot.reply_status, 'none') AS reply_status,
                COALESCE(ot.open_count, 0) AS open_count,
                CASE
                    WHEN COALESCE(ot.open_count, 0) >= 3 THEN 3
                    WHEN COALESCE(ot.open_count, 0) = 2 THEN 2
                    WHEN COALESCE(ot.open_count, 0) = 1 THEN 1
                    ELSE 0
                END AS open_level,
                CONVERT(varchar(19), ot.first_opened_at, 120) AS first_opened_at,
                CONVERT(varchar(19), ot.last_opened_at, 120) AS last_opened_at,
                COALESCE(ci.call_count, 0) AS call_count,
                COALESCE(ci.wechat_count, 0) AS wechat_count,
                CONVERT(varchar(19), ci.last_called_at, 120) AS last_called_at,
                CONVERT(varchar(19), ci.last_wechat_at, 120) AS last_wechat_at,
                COALESCE(ot.error_message, NULL) AS error_message,
                CONVERT(varchar(19), COALESCE(ot.updated_at, ot.created_at), 120) AS updated_at
            FROM trade_outreach_tasks ot
            LEFT JOIN trade_customers c ON c.id = ot.customer_id
            LEFT JOIN trade_mail_accounts ma ON ma.id = ot.mail_account_id
            LEFT JOIN (
                SELECT
                    customer_id,
                    SUM(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN 1 ELSE 0 END) AS call_count,
                    SUM(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN 1 ELSE 0 END) AS wechat_count,
                    MAX(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN created_at END) AS last_called_at,
                    MAX(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN created_at END) AS last_wechat_at
                FROM trade_customer_interactions
                GROUP BY customer_id
            ) ci ON ci.customer_id = ot.customer_id
            WHERE ot.id = :task_id
            
            """
        )
        row = db.execute(detail_sql, {"task_id": task_id}).mappings().first()
        if not row:
            raise ValueError("任务不存在")
        return dict(row)

    @staticmethod
    def get_outreach_task_events(db: Session, task_id: int) -> Dict[str, Any]:
        task = OutreachTaskService._get_task_detail(db, task_id)

        email_rows = db.execute(
            text(
                """
                SELECT
                    id,
                    COALESCE(event_type, '') AS event_type,
                    COALESCE(event_value, '') AS event_value,
                    COALESCE(event_source, '') AS event_source,
                    CONVERT(varchar(19), event_time, 120) AS event_time,
                    COALESCE(raw_payload, '') AS raw_payload
                FROM trade_email_events
                WHERE outreach_task_id = :task_id
                ORDER BY event_time DESC, id DESC
                """
            ),
            {"task_id": task_id},
        ).mappings().all()

        interaction_rows = db.execute(
            text(
                """
                SELECT
                    id,
                    COALESCE(interaction_type, '') AS interaction_type,
                    COALESCE(content, '') AS content,
                    COALESCE(direction, '') AS direction,
                    CONVERT(varchar(19), created_at, 120) AS created_at
                FROM trade_customer_interactions
                WHERE customer_id = :customer_id
                  AND interaction_type IN ('phone_called', 'wechat_added', 'wechat_chatted')
                ORDER BY created_at DESC, id DESC
                """
            ),
            {"customer_id": task.get("customer_id") or 0},
        ).mappings().all()

        return {
            "task": task,
            "trade_email_events": [dict(row) for row in email_rows],
            "interaction_events": [dict(row) for row in interaction_rows],
        }



@staticmethod
def assign_owner_for_customer_tasks(
    db: Session,
    *,
    customer_ids: List[int],
    owner_name: Optional[str] = None,
    owner_id: Optional[str] = None,
    updated_by: Optional[str] = None,
) -> Dict[str, Any]:
    task_columns = _get_table_columns(db, "trade_outreach_tasks")
    if not {"assigned_to_name", "assigned_to_user_id", "updated_by"}.issubset(task_columns):
        raise ValueError("请先执行 v5 负责人字段 SQL 补丁")

    valid_ids = sorted({int(x) for x in (customer_ids or []) if int(x) > 0})
    if not valid_ids:
        raise ValueError("customer_ids 不能为空")

    result = db.execute(
        text(
            """
            UPDATE trade_outreach_tasks
            SET assigned_to_name = :owner_name,
                assigned_to_user_id = :owner_id,
                updated_by = :updated_by,
                updated_at = GETDATE()
            WHERE customer_id IN :customer_ids
            """
        ).bindparams(bindparam("customer_ids", expanding=True)),
        {
            "owner_name": str(owner_name or '').strip() or None,
            "owner_id": str(owner_id or '').strip() or None,
            "updated_by": str(updated_by or '').strip() or None,
            "customer_ids": valid_ids,
        },
    )
    db.commit()
    return {
        "customer_ids": valid_ids,
        "updated_count": int(result.rowcount or 0),
        "owner_name": str(owner_name or '').strip(),
        "owner_id": str(owner_id or '').strip(),
    }

    @staticmethod
    def list_outreach_tasks(
        db: Session,
        *,
        page: int = 1,
        page_size: int = 20,
        scene_key: Optional[str] = None,
        status: Optional[str] = None,
        keyword: Optional[str] = None,
        date: Optional[str] = None,
        open_level: Optional[int] = None,
        has_called: Optional[bool] = None,
        has_wechat_added: Optional[bool] = None,
        owner_name: Optional[str] = None,
        unassigned_only: Optional[bool] = None,
    ) -> Dict[str, Any]:
        page = max(page, 1)
        page_size = max(1, min(page_size, 200))
        offset = (page - 1) * page_size

        where_clauses: List[str] = ["1 = 1"]
        params: Dict[str, Any] = {
            "limit": page_size,
            "offset": offset,
        }

        if scene_key:
            where_clauses.append("ot.stage = :scene_key")
            params["scene_key"] = scene_key

        if status:
            if status == "draft":
                where_clauses.append("ot.send_status = 'draft'")
            elif status == "pending":
                where_clauses.append("ot.review_status = 'pending'")
            elif status == "sent":
                where_clauses.append("ot.send_status = 'sent'")
            elif status == "failed":
                where_clauses.append("ot.send_status = 'failed'")
            elif status == "replied":
                where_clauses.append("COALESCE(ot.reply_status, 'none') = 'replied'")
            elif status == "opened":
                where_clauses.append("COALESCE(ot.open_count, 0) > 0")

        if keyword:
            where_clauses.append(
                """
                (
                    COALESCE(c.company_name, '') LIKE :keyword
                    OR COALESCE(c.contact_name, '') LIKE :keyword
                    OR COALESCE(c.email, '') LIKE :keyword
                    OR COALESCE(ot.subject, '') LIKE :keyword
                    OR COALESCE(ot.body, '') LIKE :keyword
                )
                """
            )
            params["keyword"] = f"%{keyword.strip()}%"

        if date:
            where_clauses.append("CAST(COALESCE(ot.updated_at, ot.created_at) AS DATE) = :query_date")
            params["query_date"] = date

        if open_level is not None:
            if int(open_level) <= 0:
                where_clauses.append("COALESCE(ot.open_count, 0) = 0")
            elif int(open_level) == 1:
                where_clauses.append("COALESCE(ot.open_count, 0) = 1")
            elif int(open_level) == 2:
                where_clauses.append("COALESCE(ot.open_count, 0) = 2")
            else:
                where_clauses.append("COALESCE(ot.open_count, 0) >= 3")

        if has_called is True:
            where_clauses.append("COALESCE(ci.call_count, 0) > 0")
        elif has_called is False:
            where_clauses.append("COALESCE(ci.call_count, 0) = 0")

        if has_wechat_added is True:
            where_clauses.append("COALESCE(ci.wechat_count, 0) > 0")
        elif has_wechat_added is False:
            where_clauses.append("COALESCE(ci.wechat_count, 0) = 0")

        if owner_name:
            where_clauses.append("COALESCE(ot.assigned_to_name, c.owner_name, '') = :owner_name")
            params["owner_name"] = owner_name

        if unassigned_only is True:
            where_clauses.append("COALESCE(ot.assigned_to_name, c.owner_name, '') = ''")

        where_sql = " AND ".join(where_clauses)

        base_sql = f"""
            FROM trade_outreach_tasks ot
            LEFT JOIN trade_customers c ON c.id = ot.customer_id
            LEFT JOIN trade_mail_accounts ma ON ma.id = ot.mail_account_id
            LEFT JOIN (
                SELECT
                    customer_id,
                    SUM(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN 1 ELSE 0 END) AS call_count,
                    SUM(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN 1 ELSE 0 END) AS wechat_count,
                    MAX(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN created_at END) AS last_called_at,
                    MAX(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN created_at END) AS last_wechat_at
                FROM trade_customer_interactions
                GROUP BY customer_id
            ) ci ON ci.customer_id = ot.customer_id
            WHERE {where_sql}
        """

        count_sql = text(f"SELECT COUNT(*) AS total {base_sql}")
        total = int(db.execute(count_sql, params).scalar() or 0)

        list_sql = text(
            f"""
            SELECT
                ot.id,
                ot.customer_id,
                COALESCE(c.company_name, '') AS company_name,
                COALESCE(c.contact_name, '') AS contact_name,
                COALESCE(c.email, '') AS email,
                COALESCE(ot.assigned_to_name, c.owner_name, '') AS owner_name,
                COALESCE(ot.assigned_to_user_id, c.owner_id, '') AS owner_id,
                COALESCE(ot.stage, '') AS scene_key,
                ot.mail_account_id,
                COALESCE(ma.account_name, '') AS mail_account_name,
                COALESCE(ma.email, '') AS mail_account_email,
                COALESCE(ot.subject, '') AS subject,
                COALESCE(ot.body, '') AS body,
                COALESCE(ot.review_status, 'pending') AS review_status,
                COALESCE(ot.send_status, 'draft') AS send_status,
                COALESCE(ot.reply_status, 'none') AS reply_status,
                COALESCE(ot.open_count, 0) AS open_count,
                CASE
                    WHEN COALESCE(ot.open_count, 0) >= 3 THEN 3
                    WHEN COALESCE(ot.open_count, 0) = 2 THEN 2
                    WHEN COALESCE(ot.open_count, 0) = 1 THEN 1
                    ELSE 0
                END AS open_level,
                CONVERT(varchar(19), ot.first_opened_at, 120) AS first_opened_at,
                CONVERT(varchar(19), ot.last_opened_at, 120) AS last_opened_at,
                COALESCE(ci.call_count, 0) AS call_count,
                COALESCE(ci.wechat_count, 0) AS wechat_count,
                CONVERT(varchar(19), ci.last_called_at, 120) AS last_called_at,
                CONVERT(varchar(19), ci.last_wechat_at, 120) AS last_wechat_at,
                COALESCE(ot.error_message, NULL) AS error_message,
                CONVERT(varchar(19), COALESCE(ot.updated_at, ot.created_at), 120) AS updated_at
            {base_sql}
            ORDER BY COALESCE(ot.updated_at, ot.created_at) DESC, ot.id DESC
            OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
            """
        )
        items = db.execute(list_sql, params).mappings().all()

        return {
            "items": [dict(row) for row in items],
            "total": int(total),
            "page": page,
            "page_size": page_size,
        }

    @staticmethod
    def update_outreach_task(
        db: Session,
        task_id: int,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        check_sql = text(
            """
            SELECT TOP 1 id
            FROM trade_outreach_tasks
            WHERE id = :task_id
            
            """
        )
        existing = db.execute(check_sql, {"task_id": task_id}).mappings().first()
        if not existing:
            raise ValueError("任务不存在")

        if "mail_account_id" in payload:
            OutreachTaskService._validate_mail_account(db, payload.get("mail_account_id"))

        allowed_fields = {
            "subject": "subject",
            "body": "body",
            "mail_account_id": "mail_account_id",
            "review_status": "review_status",
            "assigned_to_name": "assigned_to_name",
            "assigned_to_user_id": "assigned_to_user_id",
            "updated_by": "updated_by",
        }

        update_parts: List[str] = []
        params: Dict[str, Any] = {"task_id": task_id}

        for key, column in allowed_fields.items():
            if key in payload:
                update_parts.append(f"{column} = :{key}")
                params[key] = payload[key]

        if not update_parts:
            raise ValueError("没有可更新的字段")

        update_parts.append("updated_at = GETDATE()")

        update_sql = text(
            f"""
            UPDATE trade_outreach_tasks
            SET {", ".join(update_parts)}
            WHERE id = :task_id
            """
        )
        db.execute(update_sql, params)
        db.commit()

        return OutreachTaskService._get_task_detail(db, task_id)

    @staticmethod
    def delete_outreach_task(db: Session, task_id: int) -> Dict[str, Any]:
        check_sql = text(
            """
            SELECT TOP 1 id
            FROM trade_outreach_tasks
            WHERE id = :task_id
            
            """
        )
        existing = db.execute(check_sql, {"task_id": task_id}).mappings().first()
        if not existing:
            raise ValueError("任务不存在")

        db.execute(
            text(
                """
                DELETE FROM trade_email_events
                WHERE outreach_task_id = :task_id
                """
            ),
            {"task_id": task_id},
        )
        db.execute(
            text(
                """
                DELETE FROM trade_outreach_tasks
                WHERE id = :task_id
                """
            ),
            {"task_id": task_id},
        )
        db.commit()

        return {
            "deleted_task_id": task_id,
            "deleted_task_ids": [task_id],
            "deleted_count": 1,
        }

    @staticmethod
    def batch_delete_outreach_tasks(db: Session, task_ids: List[int]) -> Dict[str, Any]:
        unique_ids: List[int] = []
        seen = set()

        for task_id in task_ids or []:
            try:
                task_id = int(task_id)
            except Exception:
                continue
            if task_id <= 0 or task_id in seen:
                continue
            seen.add(task_id)
            unique_ids.append(task_id)

        if not unique_ids:
            raise ValueError("task_ids 不能为空")

        select_params = {f"id_{i}": task_id for i, task_id in enumerate(unique_ids)}
        select_in_sql = ", ".join([f":id_{i}" for i in range(len(unique_ids))])

        existing_rows = db.execute(
            text(
                f"""
                SELECT id
                FROM trade_outreach_tasks
                WHERE id IN ({select_in_sql})
                """
            ),
            select_params,
        ).mappings().all()
        existing_ids = [int(row["id"]) for row in existing_rows]

        if not existing_ids:
            raise ValueError("没有找到可删除的任务")

        delete_params = {f"id_{i}": task_id for i, task_id in enumerate(existing_ids)}
        delete_in_sql = ", ".join([f":id_{i}" for i in range(len(existing_ids))])

        db.execute(
            text(
                f"""
                DELETE FROM trade_email_events
                WHERE outreach_task_id IN ({delete_in_sql})
                """
            ),
            delete_params,
        )
        db.execute(
            text(
                f"""
                DELETE FROM trade_outreach_tasks
                WHERE id IN ({delete_in_sql})
                """
            ),
            delete_params,
        )
        db.commit()

        return {
            "deleted_task_id": None,
            "deleted_task_ids": existing_ids,
            "deleted_count": len(existing_ids),
        }

    @staticmethod
    def _select_customer_ids_for_batch(
        db: Session,
        *,
        scene_key: str,
        customer_source: str,
        limit: int,
    ) -> List[int]:
        scene_key = (scene_key or "first_touch").strip()
        customer_source = (customer_source or "current_scene_customers").strip()
        limit = max(1, min(int(limit or 10), 200))

        not_exists_same_stage_draft = """
            AND NOT EXISTS (
                SELECT 1
                FROM trade_outreach_tasks ot2
                WHERE ot2.customer_id = c.id
                  AND ot2.stage = :scene_key
                  AND COALESCE(ot2.send_status, 'draft') = 'draft'
            )
        """

        params: Dict[str, Any] = {"scene_key": scene_key, "limit": limit}

        if customer_source == "current_scene_customers":
            if scene_key == "first_touch":
                sql = """
                SELECT TOP (:limit) c.id
                FROM trade_customers c
                WHERE COALESCE(c.email, '') <> ''
                  AND NOT EXISTS (
                      SELECT 1
                      FROM trade_outreach_tasks ot0
                      WHERE ot0.customer_id = c.id
                        AND ot0.stage = 'first_touch'
                  )
                ORDER BY COALESCE(c.score, 0) DESC, c.id DESC
                
                """
            elif scene_key == "intent_followup":
                sql = f"""
                SELECT TOP (:limit) c.id
                FROM trade_customers c
                INNER JOIN trade_outreach_tasks ot ON ot.customer_id = c.id
                WHERE COALESCE(c.email, '') <> ''
                  AND COALESCE(ot.open_count, 0) > 0
                  AND COALESCE(ot.reply_status, 'none') <> 'replied'
                  {not_exists_same_stage_draft}
                GROUP BY c.id
                ORDER BY MAX(COALESCE(ot.open_count, 0)) DESC,
                         MAX(COALESCE(ot.updated_at, ot.created_at)) DESC,
                         c.id DESC
                
                """
            elif scene_key == "high_intent_followup":
                sql = f"""
                SELECT TOP (:limit) c.id
                FROM trade_customers c
                INNER JOIN trade_outreach_tasks ot ON ot.customer_id = c.id
                WHERE COALESCE(c.email, '') <> ''
                  AND (
                      COALESCE(ot.open_count, 0) >= 3
                      OR COALESCE(ot.reply_status, 'none') = 'replied'
                  )
                  {not_exists_same_stage_draft}
                GROUP BY c.id
                ORDER BY MAX(COALESCE(ot.open_count, 0)) DESC,
                         MAX(COALESCE(ot.updated_at, ot.created_at)) DESC,
                         c.id DESC
                
                """
            else:
                sql = f"""
                SELECT TOP (:limit) c.id
                FROM trade_customers c
                WHERE COALESCE(c.email, '') <> ''
                  {not_exists_same_stage_draft}
                ORDER BY COALESCE(c.score, 0) DESC, c.id DESC
                
                """
        elif customer_source == "opened_customers":
            sql = f"""
            SELECT TOP (:limit) c.id
            FROM trade_customers c
            INNER JOIN trade_outreach_tasks ot ON ot.customer_id = c.id
            WHERE COALESCE(c.email, '') <> ''
              AND COALESCE(ot.open_count, 0) > 0
              {not_exists_same_stage_draft}
            GROUP BY c.id
            ORDER BY MAX(COALESCE(ot.open_count, 0)) DESC,
                     MAX(COALESCE(ot.updated_at, ot.created_at)) DESC,
                     c.id DESC
            
            """
        elif customer_source == "high_intent_customers":
            sql = f"""
            SELECT TOP (:limit) c.id
            FROM trade_customers c
            INNER JOIN trade_outreach_tasks ot ON ot.customer_id = c.id
            WHERE COALESCE(c.email, '') <> ''
              AND (
                  COALESCE(ot.open_count, 0) >= 3
                  OR COALESCE(ot.reply_status, 'none') = 'replied'
              )
              {not_exists_same_stage_draft}
            GROUP BY c.id
            ORDER BY MAX(COALESCE(ot.open_count, 0)) DESC,
                     MAX(COALESCE(ot.updated_at, ot.created_at)) DESC,
                     c.id DESC
            
            """
        elif customer_source == "replied_customers":
            sql = f"""
            SELECT TOP (:limit) c.id
            FROM trade_customers c
            INNER JOIN trade_outreach_tasks ot ON ot.customer_id = c.id
            WHERE COALESCE(c.email, '') <> ''
              AND COALESCE(ot.reply_status, 'none') = 'replied'
              {not_exists_same_stage_draft}
            GROUP BY c.id
            ORDER BY MAX(COALESCE(ot.updated_at, ot.created_at)) DESC, c.id DESC
            
            """
        else:
            raise ValueError("customer_source 不支持")

        rows = db.execute(text(sql), params).mappings().all()
        return [int(row["id"]) for row in rows if row.get("id") is not None]

    @staticmethod
    def batch_generate_outreach_tasks(
        db: Session,
        *,
        scene_key: str,
        customer_source: str,
        mail_account_id: int,
        limit: int,
        force_regenerate: bool = False,
        preferred_identity_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        OutreachTaskService._validate_mail_account(db, mail_account_id)

        customer_ids = OutreachTaskService._select_customer_ids_for_batch(
            db,
            scene_key=scene_key,
            customer_source=customer_source,
            limit=limit,
        )

        if not customer_ids:
            raise ValueError("当前条件下没有可生成任务的客户")

        result = batch_planner_run_for_customers(
            db=db,
            customer_ids=customer_ids,
            mail_account_id=mail_account_id,
            campaign_id=None,
            stage=scene_key,
            task_type="email",
            priority=3,
            force_regenerate=force_regenerate,
            preferred_identity_key=preferred_identity_key,
        )
        result["selected_customer_ids"] = customer_ids
        return result

    @staticmethod
    def _build_tracking_pixel_url(token: str) -> str:
        base_url = (
            os.getenv("TRACKING_BASE_URL", "").strip()
            or os.getenv("PUBLIC_BASE_URL", "").strip()
            or os.getenv("APP_PUBLIC_BASE_URL", "").strip()
            or "http://localhost:8010"
        )
        base_url = base_url.rstrip("/")
        return f"{base_url}/api/email/track/open/{token}"

    @staticmethod
    async def send_outreach_task(db: Session, task_id: int) -> Dict[str, Any]:
        task_sql = text(
            """
            SELECT TOP 1
                ot.id,
                ot.customer_id,
                ot.mail_account_id,
                COALESCE(ot.subject, '') AS subject,
                COALESCE(ot.body, '') AS body,
                COALESCE(ot.review_status, 'pending') AS review_status,
                COALESCE(ot.send_status, 'draft') AS send_status,
                COALESCE(ot.open_track_token, '') AS open_track_token,
                COALESCE(c.company_name, '') AS company_name,
                COALESCE(c.contact_name, '') AS contact_name,
                COALESCE(c.email, '') AS customer_email,
                COALESCE(ma.account_name, '') AS mail_account_name,
                COALESCE(ma.email, '') AS mail_account_email,
                COALESCE(ma.status, 'inactive') AS mail_account_status,
                COALESCE(ma.auth_type, '') AS auth_type,
                COALESCE(ma.provider, '') AS provider,
                COALESCE(ma.google_refresh_token, '') AS google_refresh_token,
                COALESCE(ma.daily_limit, 0) AS daily_limit,
                COALESCE(ma.used_today, 0) AS used_today
            FROM trade_outreach_tasks ot
            LEFT JOIN trade_customers c ON c.id = ot.customer_id
            LEFT JOIN trade_mail_accounts ma ON ma.id = ot.mail_account_id
            WHERE ot.id = :task_id
            
            """
        )
        row = db.execute(task_sql, {"task_id": task_id}).mappings().first()
        if not row:
            raise ValueError("任务不存在")

        task = dict(row)

        if not task["customer_email"]:
            raise ValueError("客户邮箱为空，无法发送")
        if not task["mail_account_id"]:
            raise ValueError("请先选择发送邮箱")
        if task["mail_account_status"] != "active":
            raise ValueError("当前发送邮箱不是 active 状态")
        if not task["subject"].strip():
            raise ValueError("邮件主题为空，无法发送")
        if not task["body"].strip():
            raise ValueError("邮件正文为空，无法发送")
        if int(task["daily_limit"] or 0) > 0 and int(task["used_today"] or 0) >= int(task["daily_limit"] or 0):
            raise ValueError("当前发送邮箱已达到今日发送上限")

        try:
            provider_message_id = None
            provider_status = None

            open_track_token = (task.get("open_track_token") or "").strip()
            if not open_track_token:
                open_track_token = uuid.uuid4().hex
                db.execute(
                    text(
                        """
                        UPDATE trade_outreach_tasks
                        SET
                            open_track_token = :open_track_token,
                            updated_at = GETDATE()
                        WHERE id = :task_id
                        """
                    ),
                    {
                        "task_id": task_id,
                        "open_track_token": open_track_token,
                    },
                )
                db.commit()

            tracking_pixel_url = OutreachTaskService._build_tracking_pixel_url(open_track_token)
            html_body = GoogleOAuthService.build_tracking_html_body(
                task["body"],
                tracking_pixel_url,
            )

            if task["auth_type"] == "google_oauth" and task["provider"] == "gmail":
                refresh_token = (task["google_refresh_token"] or "").strip()
                if not refresh_token:
                    raise ValueError("当前 Gmail 发件箱缺少 refresh_token")

                token_data = await GoogleOAuthService.refresh_access_token(refresh_token)
                access_token = token_data.get("access_token")
                expires_in = int(token_data.get("expires_in", 0) or 0)

                if not access_token:
                    raise ValueError("Gmail access_token 刷新失败")

                send_resp = await GoogleOAuthService.gmail_send_message(
                    access_token=access_token,
                    from_email=task["mail_account_email"],
                    to_email=task["customer_email"],
                    subject=task["subject"],
                    body=task["body"],
                    html_body=html_body,
                )

                provider_message_id = send_resp.get("id")
                provider_status = "sent"

                db.execute(
                    text(
                        """
                        UPDATE trade_mail_accounts
                        SET
                            google_access_token = :access_token,
                            google_token_expiry = DATEADD(SECOND, :expires_in, GETDATE()),
                            used_today = COALESCE(used_today, 0) + 1,
                            updated_at = GETDATE()
                        WHERE id = :mail_account_id
                        """
                    ),
                    {
                        "access_token": access_token,
                        "expires_in": expires_in,
                        "mail_account_id": task["mail_account_id"],
                    },
                )
            else:
                raise ValueError("当前只支持 google_oauth + gmail 发件箱发送")

            db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET
                        review_status = 'approved',
                        send_status = 'sent',
                        read_status = 'unread',
                        sent_at = GETDATE(),
                        provider_message_id = :provider_message_id,
                        provider_status = :provider_status,
                        error_message = NULL,
                        updated_at = GETDATE()
                    WHERE id = :task_id
                    """
                ),
                {
                    "task_id": task_id,
                    "provider_message_id": provider_message_id,
                    "provider_status": provider_status,
                },
            )
            db.commit()

        except httpx.HTTPStatusError as e:
            error_text = e.response.text[:1000] if e.response is not None else str(e)
            db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET
                        send_status = 'failed',
                        error_message = :error_message,
                        updated_at = GETDATE()
                    WHERE id = :task_id
                    """
                ),
                {
                    "task_id": task_id,
                    "error_message": f"Gmail API 错误: {error_text}",
                },
            )
            db.commit()
            raise ValueError(f"Gmail API 错误: {error_text}")

        except Exception as e:
            db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET
                        send_status = 'failed',
                        error_message = :error_message,
                        updated_at = GETDATE()
                    WHERE id = :task_id
                    """
                ),
                {
                    "task_id": task_id,
                    "error_message": str(e)[:1000],
                },
            )
            db.commit()
            raise

        return OutreachTaskService._get_task_detail(db, task_id)


# === HOTFIX: restore misplaced class methods ===
def _hotfix_assign_owner_for_customer_tasks(
    db: Session,
    *,
    customer_ids: List[int],
    owner_name: Optional[str] = None,
    owner_id: Optional[str] = None,
    updated_by: Optional[str] = None,
) -> Dict[str, Any]:
    task_columns = _get_table_columns(db, "trade_outreach_tasks")
    if not {"assigned_to_name", "assigned_to_user_id", "updated_by"}.issubset(task_columns):
        raise ValueError("请先执行 v5 负责人字段 SQL 补丁")

    valid_ids = sorted({int(x) for x in (customer_ids or []) if int(x) > 0})
    if not valid_ids:
        raise ValueError("customer_ids 不能为空")

    result = db.execute(
        text(
            """
            UPDATE trade_outreach_tasks
            SET assigned_to_name = :owner_name,
                assigned_to_user_id = :owner_id,
                updated_by = :updated_by,
                updated_at = GETDATE()
            WHERE customer_id IN :customer_ids
            """
        ).bindparams(bindparam("customer_ids", expanding=True)),
        {
            "owner_name": str(owner_name or '').strip() or None,
            "owner_id": str(owner_id or '').strip() or None,
            "updated_by": str(updated_by or '').strip() or None,
            "customer_ids": valid_ids,
        },
    )
    db.commit()
    return {
        "customer_ids": valid_ids,
        "updated_count": int(result.rowcount or 0),
        "owner_name": str(owner_name or '').strip(),
        "owner_id": str(owner_id or '').strip(),
    }


def _hotfix_list_outreach_tasks(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    scene_key: Optional[str] = None,
    status: Optional[str] = None,
    keyword: Optional[str] = None,
    date: Optional[str] = None,
    open_level: Optional[int] = None,
    has_called: Optional[bool] = None,
    has_wechat_added: Optional[bool] = None,
    owner_name: Optional[str] = None,
    unassigned_only: Optional[bool] = None,
) -> Dict[str, Any]:
    page = max(page, 1)
    page_size = max(1, min(page_size, 200))
    offset = (page - 1) * page_size

    where_clauses: List[str] = ["1 = 1"]
    params: Dict[str, Any] = {"limit": page_size, "offset": offset}

    if scene_key:
        where_clauses.append("ot.stage = :scene_key")
        params["scene_key"] = scene_key

    if status:
        where_clauses.append("ot.send_status = :status")
        params["status"] = status

    if keyword:
        where_clauses.append("(c.company_name LIKE :keyword OR c.email LIKE :keyword OR ot.subject LIKE :keyword)")
        params["keyword"] = f"%{keyword}%"

    if date:
        where_clauses.append("CAST(COALESCE(ot.updated_at, ot.created_at) AS DATE) = :date")
        params["date"] = date

    if open_level is not None:
        if int(open_level) <= 0:
            where_clauses.append("COALESCE(ot.open_count, 0) = 0")
        elif int(open_level) == 1:
            where_clauses.append("COALESCE(ot.open_count, 0) = 1")
        elif int(open_level) == 2:
            where_clauses.append("COALESCE(ot.open_count, 0) = 2")
        else:
            where_clauses.append("COALESCE(ot.open_count, 0) >= 3")

    if has_called is True:
        where_clauses.append("COALESCE(ci.call_count, 0) > 0")
    elif has_called is False:
        where_clauses.append("COALESCE(ci.call_count, 0) = 0")

    if has_wechat_added is True:
        where_clauses.append("COALESCE(ci.wechat_count, 0) > 0")
    elif has_wechat_added is False:
        where_clauses.append("COALESCE(ci.wechat_count, 0) = 0")

    if owner_name:
        where_clauses.append("COALESCE(ot.assigned_to_name, c.owner_name, '') = :owner_name")
        params["owner_name"] = owner_name

    if unassigned_only is True:
        where_clauses.append("COALESCE(ot.assigned_to_name, c.owner_name, '') = ''")

    where_sql = " AND ".join(where_clauses)

    base_sql = f"""
        FROM trade_outreach_tasks ot
        LEFT JOIN trade_customers c ON c.id = ot.customer_id
        LEFT JOIN trade_mail_accounts ma ON ma.id = ot.mail_account_id
        LEFT JOIN (
            SELECT
                customer_id,
                SUM(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN 1 ELSE 0 END) AS call_count,
                SUM(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN 1 ELSE 0 END) AS wechat_count,
                MAX(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN created_at END) AS last_called_at,
                MAX(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN created_at END) AS last_wechat_at
            FROM trade_customer_interactions
            GROUP BY customer_id
        ) ci ON ci.customer_id = ot.customer_id
        WHERE {where_sql}
    """

    count_sql = text(f"SELECT COUNT(*) AS total {base_sql}")
    total = int(db.execute(count_sql, params).scalar() or 0)

    list_sql = text(
        f"""
        SELECT
            ot.id,
            ot.customer_id,
            COALESCE(c.company_name, '') AS company_name,
            COALESCE(c.contact_name, '') AS contact_name,
            COALESCE(c.email, '') AS email,
            COALESCE(ot.assigned_to_name, c.owner_name, '') AS owner_name,
            COALESCE(ot.assigned_to_user_id, c.owner_id, '') AS owner_id,
            COALESCE(ot.stage, '') AS scene_key,
            ot.mail_account_id,
            COALESCE(ma.account_name, '') AS mail_account_name,
            COALESCE(ma.email, '') AS mail_account_email,
            COALESCE(ot.subject, '') AS subject,
            COALESCE(ot.body, '') AS body,
            COALESCE(ot.review_status, 'pending') AS review_status,
            COALESCE(ot.send_status, 'draft') AS send_status,
            COALESCE(ot.reply_status, 'none') AS reply_status,
            COALESCE(ot.open_count, 0) AS open_count,
            CASE
                WHEN COALESCE(ot.open_count, 0) >= 3 THEN 3
                WHEN COALESCE(ot.open_count, 0) = 2 THEN 2
                WHEN COALESCE(ot.open_count, 0) = 1 THEN 1
                ELSE 0
            END AS open_level,
            COALESCE(CONVERT(varchar(19), ot.first_opened_at, 120), '') AS first_opened_at,
            COALESCE(CONVERT(varchar(19), ot.last_opened_at, 120), '') AS last_opened_at,
            COALESCE(ci.call_count, 0) AS call_count,
            COALESCE(ci.wechat_count, 0) AS wechat_count,
            COALESCE(CONVERT(varchar(19), ci.last_called_at, 120), '') AS last_called_at,
            COALESCE(CONVERT(varchar(19), ci.last_wechat_at, 120), '') AS last_wechat_at,
            ot.error_message AS error_message,
            COALESCE(CONVERT(varchar(19), COALESCE(ot.updated_at, ot.created_at), 120), '') AS updated_at
        {base_sql}
        ORDER BY COALESCE(ot.updated_at, ot.created_at) DESC, ot.id DESC
        OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
        """
    )
    items = db.execute(list_sql, params).mappings().all()

    return {
        "items": [dict(row) for row in items],
        "total": int(total),
        "page": page,
        "page_size": page_size,
    }


def _hotfix_update_outreach_task(
    db: Session,
    task_id: int,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    existing = db.execute(
        text("SELECT TOP 1 id FROM trade_outreach_tasks WHERE id = :task_id "),
        {"task_id": task_id},
    ).mappings().first()
    if not existing:
        raise ValueError("任务不存在")

    if "mail_account_id" in payload:
        OutreachTaskService._validate_mail_account(db, payload.get("mail_account_id"))

    task_columns = _get_table_columns(db, "trade_outreach_tasks")
    allowed_fields = {
        "subject": "subject",
        "body": "body",
        "mail_account_id": "mail_account_id",
        "review_status": "review_status",
    }
    if "assigned_to_name" in task_columns:
        allowed_fields["assigned_to_name"] = "assigned_to_name"
    if "assigned_to_user_id" in task_columns:
        allowed_fields["assigned_to_user_id"] = "assigned_to_user_id"
    if "updated_by" in task_columns:
        allowed_fields["updated_by"] = "updated_by"

    update_parts: List[str] = []
    params: Dict[str, Any] = {"task_id": task_id}
    for key, column in allowed_fields.items():
        if key in payload:
            update_parts.append(f"{column} = :{key}")
            params[key] = payload[key]

    if not update_parts:
        raise ValueError("没有可更新的字段")

    update_parts.append("updated_at = GETDATE()")
    db.execute(
        text(f"UPDATE trade_outreach_tasks SET {', '.join(update_parts)} WHERE id = :task_id"),
        params,
    )
    db.commit()
    return OutreachTaskService._get_task_detail(db, task_id)


def _hotfix_delete_outreach_task(db: Session, task_id: int) -> Dict[str, Any]:
    existing = db.execute(
        text("SELECT TOP 1 id FROM trade_outreach_tasks WHERE id = :task_id "),
        {"task_id": task_id},
    ).mappings().first()
    if not existing:
        raise ValueError("任务不存在")

    db.execute(text("DELETE FROM trade_email_events WHERE outreach_task_id = :task_id"), {"task_id": task_id})
    db.execute(text("DELETE FROM trade_outreach_tasks WHERE id = :task_id"), {"task_id": task_id})
    db.commit()
    return {"deleted_task_id": task_id, "deleted_task_ids": [task_id], "deleted_count": 1}


def _hotfix_batch_delete_outreach_tasks(db: Session, task_ids: List[int]) -> Dict[str, Any]:
    unique_ids: List[int] = []
    seen = set()
    for task_id in task_ids or []:
        try:
            task_id = int(task_id)
        except Exception:
            continue
        if task_id <= 0 or task_id in seen:
            continue
        seen.add(task_id)
        unique_ids.append(task_id)

    if not unique_ids:
        raise ValueError("task_ids 不能为空")

    db.execute(
        text("DELETE FROM trade_email_events WHERE outreach_task_id IN :task_ids").bindparams(bindparam("task_ids", expanding=True)),
        {"task_ids": unique_ids},
    )
    db.execute(
        text("DELETE FROM trade_outreach_tasks WHERE id IN :task_ids").bindparams(bindparam("task_ids", expanding=True)),
        {"task_ids": unique_ids},
    )
    db.commit()
    return {"deleted_task_ids": unique_ids, "deleted_count": len(unique_ids)}

OutreachTaskService.assign_owner_for_customer_tasks = staticmethod(_hotfix_assign_owner_for_customer_tasks)
OutreachTaskService.list_outreach_tasks = staticmethod(_hotfix_list_outreach_tasks)
OutreachTaskService.update_outreach_task = staticmethod(_hotfix_update_outreach_task)
OutreachTaskService.delete_outreach_task = staticmethod(_hotfix_delete_outreach_task)
OutreachTaskService.batch_delete_outreach_tasks = staticmethod(_hotfix_batch_delete_outreach_tasks)


# === HOTFIX V2: robust task list ===
def _hotfix_list_outreach_tasks_v2(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    scene_key: Optional[str] = None,
    status: Optional[str] = None,
    keyword: Optional[str] = None,
    date: Optional[str] = None,
    open_level: Optional[int] = None,
    has_called: Optional[bool] = None,
    has_wechat_added: Optional[bool] = None,
    owner_name: Optional[str] = None,
    unassigned_only: Optional[bool] = None,
) -> Dict[str, Any]:
    page = max(int(page or 1), 1)
    page_size = max(1, min(int(page_size or 20), 200))
    offset = (page - 1) * page_size

    task_columns = _get_table_columns(db, "trade_outreach_tasks")
    customer_columns = _get_table_columns(db, "trade_customers")

    if "assigned_to_name" in task_columns and "owner_name" in customer_columns:
        owner_name_expr = "COALESCE(ot.assigned_to_name, c.owner_name, '')"
    elif "assigned_to_name" in task_columns:
        owner_name_expr = "COALESCE(ot.assigned_to_name, '')"
    elif "owner_name" in customer_columns:
        owner_name_expr = "COALESCE(c.owner_name, '')"
    else:
        owner_name_expr = "''"

    if "assigned_to_user_id" in task_columns and "owner_id" in customer_columns:
        owner_id_expr = "COALESCE(ot.assigned_to_user_id, c.owner_id, '')"
    elif "assigned_to_user_id" in task_columns:
        owner_id_expr = "COALESCE(ot.assigned_to_user_id, '')"
    elif "owner_id" in customer_columns:
        owner_id_expr = "COALESCE(c.owner_id, '')"
    else:
        owner_id_expr = "''"

    where_clauses: List[str] = ["1 = 1"]
    params: Dict[str, Any] = {"limit": page_size, "offset": offset}

    if scene_key:
        where_clauses.append("ot.stage = :scene_key")
        params["scene_key"] = scene_key

    if status:
        if status in {"draft", "sent", "failed"}:
            where_clauses.append("ot.send_status = :status")
            params["status"] = status
        elif status == "pending":
            where_clauses.append("COALESCE(ot.review_status, 'pending') = 'pending'")
        elif status == "replied":
            where_clauses.append("COALESCE(ot.reply_status, 'none') = 'replied'")
        elif status == "opened":
            where_clauses.append("COALESCE(ot.open_count, 0) > 0")

    if keyword:
        where_clauses.append(
            """
            (
                COALESCE(c.company_name, '') LIKE :keyword
                OR COALESCE(c.contact_name, '') LIKE :keyword
                OR COALESCE(c.email, '') LIKE :keyword
                OR COALESCE(ot.subject, '') LIKE :keyword
            )
            """
        )
        params["keyword"] = f"%{keyword.strip()}%"

    if date:
        where_clauses.append("CAST(COALESCE(ot.updated_at, ot.created_at) AS DATE) = :query_date")
        params["query_date"] = date

    if open_level is not None:
        level = int(open_level)
        if level <= 0:
            where_clauses.append("COALESCE(ot.open_count, 0) = 0")
        elif level == 1:
            where_clauses.append("COALESCE(ot.open_count, 0) = 1")
        elif level == 2:
            where_clauses.append("COALESCE(ot.open_count, 0) = 2")
        else:
            where_clauses.append("COALESCE(ot.open_count, 0) >= 3")

    if has_called is True:
        where_clauses.append("COALESCE(ci.call_count, 0) > 0")
    elif has_called is False:
        where_clauses.append("COALESCE(ci.call_count, 0) = 0")

    if has_wechat_added is True:
        where_clauses.append("COALESCE(ci.wechat_count, 0) > 0")
    elif has_wechat_added is False:
        where_clauses.append("COALESCE(ci.wechat_count, 0) = 0")

    if owner_name:
        where_clauses.append(f"{owner_name_expr} = :owner_name")
        params["owner_name"] = owner_name

    if unassigned_only is True:
        where_clauses.append(f"{owner_name_expr} = ''")

    where_sql = " AND ".join(where_clauses)

    base_sql = f"""
        FROM trade_outreach_tasks ot
        LEFT JOIN trade_customers c ON c.id = ot.customer_id
        LEFT JOIN trade_mail_accounts ma ON ma.id = ot.mail_account_id
        LEFT JOIN (
            SELECT
                customer_id,
                SUM(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN 1 ELSE 0 END) AS call_count,
                SUM(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN 1 ELSE 0 END) AS wechat_count,
                MAX(CASE WHEN interaction_type IN ('phone_call', 'phone_called') THEN created_at END) AS last_called_at,
                MAX(CASE WHEN interaction_type IN ('wechat_added', 'wechat_chatted') THEN created_at END) AS last_wechat_at
            FROM trade_customer_interactions
            GROUP BY customer_id
        ) ci ON ci.customer_id = ot.customer_id
        WHERE {where_sql}
    """

    total = int(db.execute(text(f"SELECT COUNT(*) AS total {base_sql}"), params).scalar() or 0)

    list_sql = text(
        f"""
        SELECT
            ot.id,
            ot.customer_id,
            COALESCE(c.company_name, '') AS company_name,
            COALESCE(c.contact_name, '') AS contact_name,
            COALESCE(c.email, '') AS email,
            {owner_name_expr} AS owner_name,
            {owner_id_expr} AS owner_id,
            COALESCE(ot.stage, '') AS scene_key,
            ot.mail_account_id,
            COALESCE(ma.account_name, '') AS mail_account_name,
            COALESCE(ma.email, '') AS mail_account_email,
            COALESCE(ot.subject, '') AS subject,
            COALESCE(ot.body, '') AS body,
            COALESCE(ot.review_status, 'pending') AS review_status,
            COALESCE(ot.send_status, 'draft') AS send_status,
            COALESCE(ot.reply_status, 'none') AS reply_status,
            COALESCE(ot.open_count, 0) AS open_count,
            CASE
                WHEN COALESCE(ot.open_count, 0) >= 3 THEN 3
                WHEN COALESCE(ot.open_count, 0) = 2 THEN 2
                WHEN COALESCE(ot.open_count, 0) = 1 THEN 1
                ELSE 0
            END AS open_level,
            COALESCE(CONVERT(varchar(19), ot.first_opened_at, 120), '') AS first_opened_at,
            COALESCE(CONVERT(varchar(19), ot.last_opened_at, 120), '') AS last_opened_at,
            COALESCE(ci.call_count, 0) AS call_count,
            COALESCE(ci.wechat_count, 0) AS wechat_count,
            COALESCE(CONVERT(varchar(19), ci.last_called_at, 120), '') AS last_called_at,
            COALESCE(CONVERT(varchar(19), ci.last_wechat_at, 120), '') AS last_wechat_at,
            ot.error_message AS error_message,
            COALESCE(CONVERT(varchar(19), COALESCE(ot.updated_at, ot.created_at), 120), '') AS updated_at
        {base_sql}
        ORDER BY COALESCE(ot.updated_at, ot.created_at) DESC, ot.id DESC
        OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
        """
    )

    items = db.execute(list_sql, params).mappings().all()

    return {
        "items": [dict(row) for row in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }

OutreachTaskService.list_outreach_tasks = staticmethod(_hotfix_list_outreach_tasks_v2)


# === HOTFIX SEND OUTREACH TASK: bind missing class method ===
async def _hotfix_send_outreach_task(db: Session, task_id: int) -> Dict[str, Any]:
    task_sql = text(
        """
        SELECT TOP 1
            ot.id,
            ot.customer_id,
            ot.mail_account_id,
            COALESCE(ot.subject, '') AS subject,
            COALESCE(ot.body, '') AS body,
            COALESCE(ot.review_status, 'pending') AS review_status,
            COALESCE(ot.send_status, 'draft') AS send_status,
            COALESCE(ot.open_track_token, '') AS open_track_token,
            COALESCE(c.company_name, '') AS company_name,
            COALESCE(c.contact_name, '') AS contact_name,
            COALESCE(c.email, '') AS customer_email,
            COALESCE(ma.account_name, '') AS mail_account_name,
            COALESCE(ma.email, '') AS mail_account_email,
            COALESCE(ma.status, 'inactive') AS mail_account_status,
            COALESCE(ma.auth_type, '') AS auth_type,
            COALESCE(ma.provider, '') AS provider,
            COALESCE(ma.google_refresh_token, '') AS google_refresh_token,
            COALESCE(ma.daily_limit, 0) AS daily_limit,
            COALESCE(ma.used_today, 0) AS used_today
        FROM trade_outreach_tasks ot
        LEFT JOIN trade_customers c ON c.id = ot.customer_id
        LEFT JOIN trade_mail_accounts ma ON ma.id = ot.mail_account_id
        WHERE ot.id = :task_id
        
        """
    )
    row = db.execute(task_sql, {"task_id": task_id}).mappings().first()
    if not row:
        raise ValueError("任务不存在")

    task = dict(row)

    if not task["customer_email"]:
        raise ValueError("客户邮箱为空，无法发送")
    if not task["mail_account_id"]:
        raise ValueError("请先选择发送邮箱")
    if task["mail_account_status"] != "active":
        raise ValueError("当前发送邮箱不是 active 状态")
    if not task["subject"].strip():
        raise ValueError("邮件主题为空，无法发送")
    if not task["body"].strip():
        raise ValueError("邮件正文为空，无法发送")
    if int(task["daily_limit"] or 0) > 0 and int(task["used_today"] or 0) >= int(task["daily_limit"] or 0):
        raise ValueError("当前发送邮箱已达到今日发送上限")

    try:
        provider_message_id = None
        provider_status = None

        open_track_token = (task.get("open_track_token") or "").strip()
        if not open_track_token:
            open_track_token = uuid.uuid4().hex
            db.execute(
                text(
                    """
                    UPDATE trade_outreach_tasks
                    SET open_track_token = :open_track_token,
                        updated_at = GETDATE()
                    WHERE id = :task_id
                    """
                ),
                {"task_id": task_id, "open_track_token": open_track_token},
            )
            db.commit()

        tracking_pixel_url = OutreachTaskService._build_tracking_pixel_url(open_track_token)
        html_body = GoogleOAuthService.build_tracking_html_body(
            task["body"],
            tracking_pixel_url,
        )

        if task["auth_type"] == "google_oauth" and task["provider"] == "gmail":
            refresh_token = (task["google_refresh_token"] or "").strip()
            if not refresh_token:
                raise ValueError("当前 Gmail 发件箱缺少 refresh_token")

            token_data = await GoogleOAuthService.refresh_access_token(refresh_token)
            access_token = token_data.get("access_token")
            expires_in = int(token_data.get("expires_in", 0) or 0)

            if not access_token:
                raise ValueError("Gmail access_token 刷新失败")

            send_resp = await GoogleOAuthService.gmail_send_message(
                access_token=access_token,
                from_email=task["mail_account_email"],
                to_email=task["customer_email"],
                subject=task["subject"],
                body=task["body"],
                html_body=html_body,
            )

            provider_message_id = send_resp.get("id")
            provider_status = "sent"

            db.execute(
                text(
                    """
                    UPDATE trade_mail_accounts
                    SET google_access_token = :access_token,
                        google_token_expiry = DATEADD(SECOND, :expires_in, GETDATE()),
                        used_today = COALESCE(used_today, 0) + 1,
                        updated_at = GETDATE()
                    WHERE id = :mail_account_id
                    """
                ),
                {
                    "access_token": access_token,
                    "expires_in": expires_in,
                    "mail_account_id": task["mail_account_id"],
                },
            )
        else:
            raise ValueError("当前只支持 google_oauth + gmail 发件箱发送")

        db.execute(
            text(
                """
                UPDATE trade_outreach_tasks
                SET review_status = 'approved',
                    send_status = 'sent',
                    read_status = 'unread',
                    sent_at = GETDATE(),
                    provider_message_id = :provider_message_id,
                    provider_status = :provider_status,
                    error_message = NULL,
                    updated_at = GETDATE()
                WHERE id = :task_id
                """
            ),
            {
                "task_id": task_id,
                "provider_message_id": provider_message_id,
                "provider_status": provider_status,
            },
        )
        db.commit()

    except httpx.HTTPStatusError as e:
        error_text = e.response.text[:1000] if e.response is not None else str(e)
        db.execute(
            text(
                """
                UPDATE trade_outreach_tasks
                SET send_status = 'failed',
                    error_message = :error_message,
                    updated_at = GETDATE()
                WHERE id = :task_id
                """
            ),
            {"task_id": task_id, "error_message": f"Gmail API 错误: {error_text}"},
        )
        db.commit()
        raise ValueError(f"Gmail API 错误: {error_text}")

    except Exception as e:
        db.execute(
            text(
                """
                UPDATE trade_outreach_tasks
                SET send_status = 'failed',
                    error_message = :error_message,
                    updated_at = GETDATE()
                WHERE id = :task_id
                """
            ),
            {"task_id": task_id, "error_message": str(e)[:1000]},
        )
        db.commit()
        raise

    return OutreachTaskService._get_task_detail(db, task_id)


OutreachTaskService.send_outreach_task = staticmethod(_hotfix_send_outreach_task)

# === HOTFIX: restore _build_tracking_pixel_url on OutreachTaskService ===
def _hotfix_build_tracking_pixel_url(token: str) -> str:
    base_url = (
        os.getenv("TRACKING_BASE_URL", "").strip()
        or os.getenv("PUBLIC_BASE_URL", "").strip()
        or os.getenv("APP_PUBLIC_BASE_URL", "").strip()
        or "http://localhost:8010"
    )
    base_url = base_url.rstrip("/")
    return f"{base_url}/api/email/track/open/{token}"

OutreachTaskService._build_tracking_pixel_url = staticmethod(_hotfix_build_tracking_pixel_url)
