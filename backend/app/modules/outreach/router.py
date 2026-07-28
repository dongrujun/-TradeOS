# app/modules/outreach/router.py

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.outreach.schemas import (
    BatchCreateOutreachTasksRequest,
    BatchPlannerRunRequest,
    CreateOutreachTaskRequest,
    PlannerRunRequest,
    ReviewOutreachTaskRequest,
    UpdateOutreachTaskDraftRequest,
)
from app.modules.outreach.service import (
    batch_create_outreach_tasks,
    batch_planner_run_for_customers,
    create_outreach_task,
    get_outreach_task_detail,
    get_outreach_tasks,
    planner_run_for_customer,
    review_outreach_task,
    update_outreach_task_draft,
)

router = APIRouter(prefix="/outreach", tags=["outreach"])


@router.post("/tasks")
def create_task(payload: CreateOutreachTaskRequest, db: Session = Depends(get_db)):
    try:
        result = create_outreach_task(
            db=db,
            customer_id=payload.customer_id,
            mail_account_id=payload.mail_account_id,
            campaign_id=payload.campaign_id,
            stage=payload.stage,
            task_type=payload.task_type,
            priority=payload.priority,
            subject=payload.subject,
            body=payload.body,
            ai_strategy=payload.ai_strategy,
            ai_model=payload.ai_model,
            force_create=payload.force_create,
        )
        return {
            "success": True,
            "data": result,
            "message": "开发信任务创建成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/batch-create")
def batch_create_tasks(
    payload: BatchCreateOutreachTasksRequest,
    db: Session = Depends(get_db),
):
    try:
        result = batch_create_outreach_tasks(
            db=db,
            customer_ids=payload.customer_ids,
            mail_account_id=payload.mail_account_id,
            campaign_id=payload.campaign_id,
            stage=payload.stage,
            task_type=payload.task_type,
            priority=payload.priority,
            subject=payload.subject,
            body=payload.body,
            ai_strategy=payload.ai_strategy,
            ai_model=payload.ai_model,
            force_create=payload.force_create,
        )
        return {
            "success": True,
            "data": result,
            "message": "批量开发信任务处理完成",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/planner-run")
def planner_run(payload: PlannerRunRequest, db: Session = Depends(get_db)):
    try:
        result = planner_run_for_customer(
            db=db,
            customer_id=payload.customer_id,
            mail_account_id=payload.mail_account_id,
            campaign_id=payload.campaign_id,
            stage=payload.stage,
            task_type=payload.task_type,
            priority=payload.priority,
            force_regenerate=payload.force_regenerate,
            preferred_identity_key=payload.preferred_identity_key,
        )
        return {
            "success": True,
            "data": result,
            "message": "开发信草稿生成完成",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/planner-run/batch")
def batch_planner_run(
    payload: BatchPlannerRunRequest,
    db: Session = Depends(get_db),
):
    try:
        result = batch_planner_run_for_customers(
            db=db,
            customer_ids=payload.customer_ids,
            mail_account_id=payload.mail_account_id,
            campaign_id=payload.campaign_id,
            stage=payload.stage,
            task_type=payload.task_type,
            priority=payload.priority,
            force_regenerate=payload.force_regenerate,
            preferred_identity_key=payload.preferred_identity_key,
        )
        return {
            "success": True,
            "data": result,
            "message": "批量开发信草稿生成完成",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/tasks")
def list_tasks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    keyword: Optional[str] = Query(default=None),
    customer_id: Optional[int] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    send_status: Optional[str] = Query(default=None),
    reply_status: Optional[str] = Query(default=None),
    stage: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        result = get_outreach_tasks(
            db=db,
            page=page,
            page_size=page_size,
            keyword=keyword,
            customer_id=customer_id,
            review_status=review_status,
            send_status=send_status,
            reply_status=reply_status,
            stage=stage,
        )
        return {
            "success": True,
            "data": result,
            "message": "开发信任务列表获取成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/tasks/{task_id}")
def task_detail(task_id: int, db: Session = Depends(get_db)):
    try:
        result = get_outreach_task_detail(db=db, task_id=task_id)
        return {
            "success": True,
            "data": result,
            "message": "开发信任务详情获取成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/tasks/{task_id}/draft")
def update_task_draft(
    task_id: int,
    payload: UpdateOutreachTaskDraftRequest,
    db: Session = Depends(get_db),
):
    try:
        result = update_outreach_task_draft(
            db=db,
            task_id=task_id,
            subject=payload.subject,
            body=payload.body,
            priority=payload.priority,
            mail_account_id=payload.mail_account_id,
            ai_strategy=payload.ai_strategy,
            ai_model=payload.ai_model,
        )
        return {
            "success": True,
            "data": result,
            "message": "开发信草稿更新成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/tasks/{task_id}/review")
def review_task(
    task_id: int,
    payload: ReviewOutreachTaskRequest,
    db: Session = Depends(get_db),
):
    try:
        result = review_outreach_task(
            db=db,
            task_id=task_id,
            review_status=payload.review_status,
            remark=payload.remark,
        )
        return {
            "success": True,
            "data": result,
            "message": "开发信任务审核成功",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))