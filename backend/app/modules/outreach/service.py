# app/modules/outreach/service.py

from __future__ import annotations

import json
import uuid
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.email_event import EmailEvent
from app.models.mail_account import MailAccount
from app.models.outreach_task import OutreachTask

from app.modules.outreach.constants import (
    DEFAULT_PRIORITY,
    DEFAULT_STAGE,
    DEFAULT_TASK_TYPE,
    PROCESSING_STATUS_PENDING,
    READ_STATUS_UNREAD,
    REPLY_STATUS_NONE,
    REVIEW_STATUS_PENDING,
    SEND_STATUS_DRAFT,
    VALID_REVIEW_STATUSES,
)
from app.modules.outreach.engine.planner_service import generate_outreach_draft


def _safe_str(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _ensure_customer_exists(db: Session, customer_id: int) -> Customer:
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise ValueError(f"客户不存在: customer_id={customer_id}")
    return customer


def _ensure_mail_account_exists(
    db: Session,
    mail_account_id: Optional[int],
) -> Optional[MailAccount]:
    if not mail_account_id:
        return None

    account = db.query(MailAccount).filter(MailAccount.id == mail_account_id).first()
    if not account:
        raise ValueError(f"发件账号不存在: mail_account_id={mail_account_id}")
    return account


def _create_email_event(
    db: Session,
    outreach_task_id: int,
    customer_id: Optional[int],
    event_type: str,
    event_value: Optional[str] = None,
    event_source: Optional[str] = None,
    raw_payload: Optional[dict] = None,
):
    event = EmailEvent(
        outreach_task_id=outreach_task_id,
        customer_id=customer_id,
        event_type=event_type,
        event_value=event_value,
        event_source=event_source,
        raw_payload=json.dumps(raw_payload, ensure_ascii=False) if raw_payload is not None else None,
    )
    db.add(event)


def _build_task_payload(
    *,
    customer_id: int,
    mail_account_id: Optional[int],
    campaign_id: Optional[int],
    stage: Optional[str],
    task_type: Optional[str],
    priority: Optional[int],
    subject: Optional[str],
    body: Optional[str],
    ai_strategy: Optional[str],
    ai_model: Optional[str],
):
    token = uuid.uuid4().hex

    return {
        "customer_id": customer_id,
        "mail_account_id": mail_account_id,
        "campaign_id": campaign_id,
        "stage": stage or DEFAULT_STAGE,
        "task_type": task_type or DEFAULT_TASK_TYPE,
        "priority": priority or DEFAULT_PRIORITY,
        "subject": (subject or "").strip() or None,
        "body": (body or "").strip() or None,
        "review_status": REVIEW_STATUS_PENDING,
        "send_status": SEND_STATUS_DRAFT,
        "read_status": READ_STATUS_UNREAD,
        "reply_status": REPLY_STATUS_NONE,
        "processing_status": PROCESSING_STATUS_PENDING,
        "open_track_token": token,
        "ai_strategy": (ai_strategy or "").strip() or None,
        "ai_model": (ai_model or "").strip() or None,
    }


def _serialize_task(task: OutreachTask, customer: Optional[Customer] = None) -> dict:
    return {
        "id": task.id,
        "customer_id": task.customer_id,
        "mail_account_id": task.mail_account_id,
        "campaign_id": task.campaign_id,
        "stage": task.stage,
        "task_type": task.task_type,
        "priority": task.priority,
        "subject": task.subject,
        "body": task.body,
        "review_status": task.review_status,
        "send_status": task.send_status,
        "read_status": task.read_status,
        "reply_status": task.reply_status,
        "processing_status": task.processing_status,
        "scheduled_at": task.scheduled_at,
        "sent_at": task.sent_at,
        "provider_message_id": task.provider_message_id,
        "provider_status": task.provider_status,
        "open_track_token": task.open_track_token,
        "open_count": task.open_count,
        "read_at": task.read_at,
        "first_opened_at": task.first_opened_at,
        "last_opened_at": task.last_opened_at,
        "reply_at": task.reply_at,
        "reply_subject": task.reply_subject,
        "reply_excerpt": task.reply_excerpt,
        "error_message": task.error_message,
        "ai_strategy": task.ai_strategy,
        "ai_model": task.ai_model,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "customer": {
            "id": customer.id,
            "company_name": getattr(customer, "company_name", None),
            "email": getattr(customer, "email", None),
            "phone": getattr(customer, "phone", None),
            "website": getattr(customer, "website", None),
            "country": getattr(customer, "country", None),
            "industry": getattr(customer, "industry", None),
            "status": getattr(customer, "status", None),
            "score": getattr(customer, "score", None),
            "main_products": getattr(customer, "main_products", None),
            "ai_summary": getattr(customer, "ai_summary", None),
            "tags": getattr(customer, "tags", None),
        } if customer else None,
    }


def _find_existing_draft_task(
    db: Session,
    customer_id: int,
    stage: str,
    task_type: str,
) -> Optional[OutreachTask]:
    return (
        db.query(OutreachTask)
        .filter(
            OutreachTask.customer_id == customer_id,
            OutreachTask.stage == stage,
            OutreachTask.task_type == task_type,
            OutreachTask.send_status == SEND_STATUS_DRAFT,
        )
        .order_by(OutreachTask.id.desc())
        .first()
    )


def create_outreach_task(
    db: Session,
    *,
    customer_id: int,
    mail_account_id: Optional[int] = None,
    campaign_id: Optional[int] = None,
    stage: Optional[str] = None,
    task_type: Optional[str] = None,
    priority: Optional[int] = None,
    subject: Optional[str] = None,
    body: Optional[str] = None,
    ai_strategy: Optional[str] = None,
    ai_model: Optional[str] = None,
    force_create: bool = False,
) -> dict:
    customer = _ensure_customer_exists(db, customer_id)
    _ensure_mail_account_exists(db, mail_account_id)

    stage = stage or DEFAULT_STAGE
    task_type = task_type or DEFAULT_TASK_TYPE

    if not force_create:
        existing = _find_existing_draft_task(
            db=db,
            customer_id=customer_id,
            stage=stage,
            task_type=task_type,
        )
        if existing:
            return {
                "created": False,
                "skipped": True,
                "reason": "已存在同阶段草稿任务",
                "task": _serialize_task(existing, customer=customer),
            }

    payload = _build_task_payload(
        customer_id=customer_id,
        mail_account_id=mail_account_id,
        campaign_id=campaign_id,
        stage=stage,
        task_type=task_type,
        priority=priority,
        subject=subject,
        body=body,
        ai_strategy=ai_strategy,
        ai_model=ai_model,
    )

    task = OutreachTask(**payload)
    db.add(task)
    db.flush()

    _create_email_event(
        db=db,
        outreach_task_id=task.id,
        customer_id=customer.id,
        event_type="generated",
        event_value=stage,
        event_source="outreach_service",
        raw_payload={
            "subject": task.subject,
            "task_type": task.task_type,
            "stage": task.stage,
            "ai_strategy": task.ai_strategy,
            "ai_model": task.ai_model,
        },
    )

    db.commit()
    db.refresh(task)

    return {
        "created": True,
        "skipped": False,
        "task": _serialize_task(task, customer=customer),
    }


def batch_create_outreach_tasks(
    db: Session,
    *,
    customer_ids: list[int],
    mail_account_id: Optional[int] = None,
    campaign_id: Optional[int] = None,
    stage: Optional[str] = None,
    task_type: Optional[str] = None,
    priority: Optional[int] = None,
    subject: Optional[str] = None,
    body: Optional[str] = None,
    ai_strategy: Optional[str] = None,
    ai_model: Optional[str] = None,
    force_create: bool = False,
) -> dict:
    unique_customer_ids = []
    seen = set()

    for cid in customer_ids:
        if cid in seen:
            continue
        seen.add(cid)
        unique_customer_ids.append(cid)

    results = []
    created_count = 0
    skipped_count = 0
    failed_count = 0

    for customer_id in unique_customer_ids:
        try:
            result = create_outreach_task(
                db=db,
                customer_id=customer_id,
                mail_account_id=mail_account_id,
                campaign_id=campaign_id,
                stage=stage,
                task_type=task_type,
                priority=priority,
                subject=subject,
                body=body,
                ai_strategy=ai_strategy,
                ai_model=ai_model,
                force_create=force_create,
            )

            if result["created"]:
                created_count += 1
            elif result["skipped"]:
                skipped_count += 1

            results.append({
                "customer_id": customer_id,
                "success": True,
                **result,
            })
        except Exception as e:
            db.rollback()
            failed_count += 1
            results.append({
                "customer_id": customer_id,
                "success": False,
                "error": str(e),
            })

    return {
        "total": len(unique_customer_ids),
        "created": created_count,
        "skipped": skipped_count,
        "failed": failed_count,
        "results": results,
    }


def planner_run_for_customer(
    db: Session,
    *,
    customer_id: int,
    mail_account_id: Optional[int] = None,
    campaign_id: Optional[int] = None,
    stage: str = "first_touch",
    task_type: str = "email",
    priority: int = 3,
    force_regenerate: bool = False,
    preferred_identity_key: Optional[str] = None,
) -> dict:
    customer = _ensure_customer_exists(db, customer_id)
    _ensure_mail_account_exists(db, mail_account_id)

    draft = generate_outreach_draft(
        db=db,
        customer=customer,
        scene_key=stage,
        preferred_identity_key=preferred_identity_key,
    )

    subject = draft["subject"]
    body = draft["body"]

    ai_strategy = draft.get("rule_key") or "rule_engine_ai"
    ai_model = draft.get("llm_model") or "llm_unknown"

    existing = _find_existing_draft_task(
        db=db,
        customer_id=customer_id,
        stage=stage,
        task_type=task_type,
    )

    if existing and not force_regenerate:
        if _safe_str(existing.subject) and _safe_str(existing.body):
            return {
                "created": False,
                "updated": False,
                "skipped": True,
                "reason": "已存在可用草稿，未强制重生成",
                "task": _serialize_task(existing, customer=customer),
                "planner_meta": draft,
            }

    if existing and force_regenerate:
        existing.subject = subject
        existing.body = body
        existing.priority = priority
        existing.mail_account_id = mail_account_id
        existing.campaign_id = campaign_id
        existing.ai_strategy = ai_strategy
        existing.ai_model = ai_model

        db.flush()

        _create_email_event(
            db=db,
            outreach_task_id=existing.id,
            customer_id=customer.id,
            event_type="regenerated",
            event_value=stage,
            event_source="planner_engine_ai",
            raw_payload={
                "rule_key": draft.get("rule_key"),
                "rule_name": draft.get("rule_name"),
                "template_key": draft.get("template_key"),
                "knowledge_key": draft.get("knowledge_key"),
                "identity_key": draft.get("identity_key"),
                "identity_name": draft.get("identity_name"),
                "matched_tags": draft.get("matched_tags", []),
                "llm_model": draft.get("llm_model"),
            },
        )

        db.commit()
        db.refresh(existing)

        return {
            "created": False,
            "updated": True,
            "skipped": False,
            "task": _serialize_task(existing, customer=customer),
            "planner_meta": draft,
        }

    result = create_outreach_task(
        db=db,
        customer_id=customer_id,
        mail_account_id=mail_account_id,
        campaign_id=campaign_id,
        stage=stage,
        task_type=task_type,
        priority=priority,
        subject=subject,
        body=body,
        ai_strategy=ai_strategy,
        ai_model=ai_model,
        force_create=False,
    )

    return {
        "created": result["created"],
        "updated": False,
        "skipped": result["skipped"],
        "reason": result.get("reason"),
        "task": result["task"],
        "planner_meta": draft,
    }


def batch_planner_run_for_customers(
    db: Session,
    *,
    customer_ids: list[int],
    mail_account_id: Optional[int] = None,
    campaign_id: Optional[int] = None,
    stage: str = "first_touch",
    task_type: str = "email",
    priority: int = 3,
    force_regenerate: bool = False,
    preferred_identity_key: Optional[str] = None,
) -> dict:
    unique_customer_ids = []
    seen = set()

    for cid in customer_ids:
        if cid in seen:
            continue
        seen.add(cid)
        unique_customer_ids.append(cid)

    results = []
    created_count = 0
    updated_count = 0
    skipped_count = 0
    failed_count = 0

    for customer_id in unique_customer_ids:
        try:
            result = planner_run_for_customer(
                db=db,
                customer_id=customer_id,
                mail_account_id=mail_account_id,
                campaign_id=campaign_id,
                stage=stage,
                task_type=task_type,
                priority=priority,
                force_regenerate=force_regenerate,
                preferred_identity_key=preferred_identity_key,
            )

            if result["created"]:
                created_count += 1
            elif result["updated"]:
                updated_count += 1
            elif result["skipped"]:
                skipped_count += 1

            results.append({
                "customer_id": customer_id,
                "success": True,
                **result,
            })
        except Exception as e:
            db.rollback()
            failed_count += 1
            results.append({
                "customer_id": customer_id,
                "success": False,
                "error": str(e),
            })

    return {
        "total": len(unique_customer_ids),
        "created": created_count,
        "updated": updated_count,
        "skipped": skipped_count,
        "failed": failed_count,
        "results": results,
    }


def get_outreach_tasks(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    keyword: Optional[str] = None,
    customer_id: Optional[int] = None,
    review_status: Optional[str] = None,
    send_status: Optional[str] = None,
    reply_status: Optional[str] = None,
    stage: Optional[str] = None,
):
    query = db.query(OutreachTask, Customer).outerjoin(
        Customer, Customer.id == OutreachTask.customer_id
    )

    if customer_id is not None:
        query = query.filter(OutreachTask.customer_id == customer_id)

    if review_status:
        query = query.filter(OutreachTask.review_status == review_status)

    if send_status:
        query = query.filter(OutreachTask.send_status == send_status)

    if reply_status:
        query = query.filter(OutreachTask.reply_status == reply_status)

    if stage:
        query = query.filter(OutreachTask.stage == stage)

    if keyword:
        like_keyword = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                OutreachTask.subject.like(like_keyword),
                OutreachTask.body.like(like_keyword),
                Customer.company_name.like(like_keyword),
                Customer.email.like(like_keyword),
                Customer.website.like(like_keyword),
            )
        )

    total = query.count()

    rows = (
        query.order_by(OutreachTask.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for task, customer in rows:
        items.append(_serialize_task(task, customer=customer))

    total_pages = (total + page_size - 1) // page_size if total else 0

    return {
        "list": items,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": total_pages,
        },
    }


def get_outreach_task_detail(db: Session, task_id: int) -> dict:
    row = (
        db.query(OutreachTask, Customer)
        .outerjoin(Customer, Customer.id == OutreachTask.customer_id)
        .filter(OutreachTask.id == task_id)
        .first()
    )

    if not row:
        raise ValueError(f"开发信任务不存在: task_id={task_id}")

    task, customer = row

    events = (
        db.query(EmailEvent)
        .filter(EmailEvent.outreach_task_id == task.id)
        .order_by(EmailEvent.id.desc())
        .all()
    )

    return {
        "task": _serialize_task(task, customer=customer),
        "events": [
            {
                "id": event.id,
                "event_type": event.event_type,
                "event_value": event.event_value,
                "event_source": event.event_source,
                "event_time": event.event_time,
                "raw_payload": event.raw_payload,
            }
            for event in events
        ],
    }


def update_outreach_task_draft(
    db: Session,
    *,
    task_id: int,
    subject: Optional[str] = None,
    body: Optional[str] = None,
    priority: Optional[int] = None,
    mail_account_id: Optional[int] = None,
    ai_strategy: Optional[str] = None,
    ai_model: Optional[str] = None,
) -> dict:
    task = db.query(OutreachTask).filter(OutreachTask.id == task_id).first()
    if not task:
        raise ValueError(f"开发信任务不存在: task_id={task_id}")

    customer = db.query(Customer).filter(Customer.id == task.customer_id).first()

    if task.send_status != SEND_STATUS_DRAFT:
        raise ValueError("只有草稿状态的任务才允许修改内容")

    if mail_account_id is not None:
        _ensure_mail_account_exists(db, mail_account_id)
        task.mail_account_id = mail_account_id

    if subject is not None:
        task.subject = subject.strip() or None

    if body is not None:
        task.body = body.strip() or None

    if priority is not None:
        task.priority = priority

    if ai_strategy is not None:
        task.ai_strategy = ai_strategy.strip() or None

    if ai_model is not None:
        task.ai_model = ai_model.strip() or None

    db.flush()

    _create_email_event(
        db=db,
        outreach_task_id=task.id,
        customer_id=task.customer_id,
        event_type="draft_updated",
        event_value="manual_update",
        event_source="outreach_service",
        raw_payload={
            "subject": task.subject,
            "priority": task.priority,
            "mail_account_id": task.mail_account_id,
        },
    )

    db.commit()
    db.refresh(task)

    return _serialize_task(task, customer=customer)


def review_outreach_task(
    db: Session,
    *,
    task_id: int,
    review_status: str,
    remark: Optional[str] = None,
) -> dict:
    if review_status not in VALID_REVIEW_STATUSES:
        raise ValueError(f"review_status 不合法: {review_status}")

    task = db.query(OutreachTask).filter(OutreachTask.id == task_id).first()
    if not task:
        raise ValueError(f"开发信任务不存在: task_id={task_id}")

    customer = db.query(Customer).filter(Customer.id == task.customer_id).first()

    task.review_status = review_status
    db.flush()

    _create_email_event(
        db=db,
        outreach_task_id=task.id,
        customer_id=task.customer_id,
        event_type="reviewed",
        event_value=review_status,
        event_source="outreach_service",
        raw_payload={"remark": remark} if remark else None,
    )

    db.commit()
    db.refresh(task)

    return _serialize_task(task, customer=customer)