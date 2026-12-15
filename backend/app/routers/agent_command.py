from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.team_auth import insert_action_log, resolve_user_from_db, user_from_headers_or_token
from app.services.agent_command_service import (
    submit_agent_command,
    get_discovery_task_list,
    get_discovery_task_detail,
    get_discovery_task_summary,
    delete_discovery_task,
    retry_discovery_task,
    force_fail_discovery_task,
)


def _extract_discovery_task_id(value):
    """
    从 submit_agent_command 返回结果里提取 discovery task id。
    兼容：
    - task_id
    - discovery_task_id
    - execution_result.task_id
    - task.id
    - data.task_id
    - 任意嵌套 dict/list 中的 task_id
    """
    if value is None:
        return None

    if isinstance(value, dict):
        for key in ("task_id", "discovery_task_id"):
            raw = value.get(key)
            if str(raw or "").isdigit():
                return int(raw)

        # 常见结构：execution_result.task_id
        execution_result = value.get("execution_result")
        if isinstance(execution_result, dict):
            found = _extract_discovery_task_id(execution_result)
            if found:
                return found

        task = value.get("task")
        if isinstance(task, dict):
            found = _extract_discovery_task_id(task)
            if found:
                return found

        data = value.get("data")
        if isinstance(data, dict):
            found = _extract_discovery_task_id(data)
            if found:
                return found

        # 递归兜底
        for child in value.values():
            if isinstance(child, (dict, list)):
                found = _extract_discovery_task_id(child)
                if found:
                    return found

        raw_id = value.get("id")
        if str(raw_id or "").isdigit():
            return int(raw_id)

    if isinstance(value, list):
        for item in value:
            found = _extract_discovery_task_id(item)
            if found:
                return found

    return None


def _attach_discovery_task_user(db: Session, result: dict, user: dict):
    task_id = _extract_discovery_task_id(result)
    user_id = user.get("id")
    user_name = user.get("display_name") or user.get("username") or "未知用户"

    if not task_id:
        insert_action_log(
            db,
            user=user,
            action_type="discovery_task_created",
            action_target="discovery_task",
            action_result="created_no_task_id",
            remark="创建找客户任务，但返回结果未识别到 task_id",
        )
        db.commit()
        return

    try:
        db.execute(
            text(
                """
                UPDATE trade_discovery_tasks
                SET created_by_user_id = :user_id,
                    created_by_user_name = :user_name
                WHERE id = :task_id
                """
            ),
            {
                "user_id": user_id,
                "user_name": user_name,
                "task_id": task_id,
            },
        )
    except Exception:
        # 字段不存在或表结构差异时，不影响主流程，只保留行为日志
        pass

    insert_action_log(
        db,
        user=user,
        action_type="discovery_task_created",
        action_target="discovery_task",
        target_id=task_id,
        action_result="created",
        remark="AI 助手创建找客户任务",
    )

    db.commit()


router = APIRouter(prefix="/agent", tags=["agent-command"])


class AgentCommandRequest(BaseModel):
    message: str


@router.post("/command")
def agent_command(
    request: Request,
    payload: AgentCommandRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        user = resolve_user_from_db(db, user_from_headers_or_token(request))

        result = submit_agent_command(
            db=db,
            message=payload.message,
            background_tasks=background_tasks,
        )

        _attach_discovery_task_user(db, result, user)

        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/tasks/summary")
def discovery_task_summary(db: Session = Depends(get_db)):
    try:
        result = get_discovery_task_summary(db=db)
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/tasks")
def discovery_task_list(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        result = get_discovery_task_list(
            db=db,
            page=page,
            page_size=page_size,
            status=status,
        )
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/delete")
def discovery_task_delete(task_id: int, db: Session = Depends(get_db)):
    try:
        result = delete_discovery_task(db=db, task_id=task_id)
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@router.post("/tasks/{task_id}/force-fail")
def discovery_task_force_fail(task_id: int, db: Session = Depends(get_db)):
    try:
        result = force_fail_discovery_task(
            db=db,
            task_id=task_id,
            reason="manual force stop from frontend",
        )
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/retry")
def discovery_task_retry(
    task_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    try:
        result = retry_discovery_task(
            db=db,
            task_id=task_id,
            background_tasks=background_tasks,
        )
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/tasks/{task_id}")
def discovery_task_detail(task_id: int, db: Session = Depends(get_db)):
    try:
        result = get_discovery_task_detail(db=db, task_id=task_id)
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))