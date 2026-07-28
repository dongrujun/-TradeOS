from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.discovery_task import DiscoveryTask
from app.models.customer import Customer
from app.services.customer_build_service import create_or_update_customer


def _safe_setattr(obj, field: str, value):
    if hasattr(obj, field):
        setattr(obj, field, value)


def _safe_getattr(obj, field: str, default=None):
    return getattr(obj, field, default) if hasattr(obj, field) else default


def create_task(db: Session, keyword: str, task_type: str = "discovery", extra_data: dict | None = None) -> dict:
    """
    兼容 api_routes.py 的老调用方式
    """
    task = DiscoveryTask()

    _safe_setattr(task, "keyword", keyword)
    _safe_setattr(task, "task_type", task_type)
    _safe_setattr(task, "status", "pending")
    _safe_setattr(task, "progress", 0)

    if extra_data is not None:
        if hasattr(task, "extra_data"):
            task.extra_data = extra_data
        elif hasattr(task, "meta_json"):
            task.meta_json = extra_data
        elif hasattr(task, "payload_json"):
            task.payload_json = extra_data

    db.add(task)
    db.commit()
    db.refresh(task)

    return {
        "id": _safe_getattr(task, "id"),
        "keyword": _safe_getattr(task, "keyword"),
        "task_type": _safe_getattr(task, "task_type"),
        "status": _safe_getattr(task, "status"),
        "progress": _safe_getattr(task, "progress", 0),
    }


def get_task_status(db: Session, task_id: int) -> dict:
    task = db.query(DiscoveryTask).filter(DiscoveryTask.id == task_id).first()
    if not task:
        raise ValueError(f"Task not found: {task_id}")

    result_data = None
    for field in ["result_json", "result_data", "output_json", "response_json"]:
        if hasattr(task, field):
            result_data = getattr(task, field)
            break

    extra_data = None
    for field in ["extra_data", "meta_json", "payload_json"]:
        if hasattr(task, field):
            extra_data = getattr(task, field)
            break

    return {
        "id": _safe_getattr(task, "id"),
        "keyword": _safe_getattr(task, "keyword"),
        "task_type": _safe_getattr(task, "task_type"),
        "status": _safe_getattr(task, "status"),
        "progress": _safe_getattr(task, "progress", 0),
        "error_message": _safe_getattr(task, "error_message"),
        "extra_data": extra_data,
        "result": result_data,
        "created_at": _safe_getattr(task, "created_at"),
        "updated_at": _safe_getattr(task, "updated_at"),
    }


def update_task_progress(
    db: Session,
    task_id: int,
    progress: int | None = None,
    status: str | None = None,
    error_message: str | None = None,
    result: dict | list | str | None = None,
) -> dict:
    task = db.query(DiscoveryTask).filter(DiscoveryTask.id == task_id).first()
    if not task:
        raise ValueError(f"Task not found: {task_id}")

    if progress is not None and hasattr(task, "progress"):
        task.progress = progress

    if status is not None and hasattr(task, "status"):
        task.status = status

    if error_message is not None and hasattr(task, "error_message"):
        task.error_message = error_message

    if result is not None:
        for field in ["result_json", "result_data", "output_json", "response_json"]:
            if hasattr(task, field):
                setattr(task, field, result)
                break

    db.add(task)
    db.commit()
    db.refresh(task)

    return {
        "id": _safe_getattr(task, "id"),
        "status": _safe_getattr(task, "status"),
        "progress": _safe_getattr(task, "progress", 0),
        "error_message": _safe_getattr(task, "error_message"),
    }


def build_deep_scrape_signal(parsed: dict) -> dict:
    """
    只负责输出工作流信号，不在这里直接爬。
    """
    return {
        "trigger_deep_scrape": 1 if parsed.get("trigger_deep_scrape") else 0,
        "deep_scrape_reason": "score_gt_80_but_no_email" if parsed.get("trigger_deep_scrape") else None,
    }


def ingest_parsed_result(db: Session, parsed: dict, existing_customer: Customer | None = None) -> Customer:
    signal = build_deep_scrape_signal(parsed)

    merged = dict(parsed)
    merged.update(signal)

    customer = create_or_update_customer(
        db=db,
        customer=existing_customer,
        parsed=merged,
    )
    return customer