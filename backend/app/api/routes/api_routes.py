from fastapi import APIRouter, Query
from app.services.task_service import create_task, get_task_status, update_task_progress

router = APIRouter()


@router.post("/agent/start-task")
async def start_task(
    keyword: str = Query(..., description="搜索关键词"),
    country: str = Query(..., description="国家"),
):
    task = create_task(keyword, country)
    return {
        "success": True,
        "task_id": task.id,
        "data": {
            "id": task.id,
            "keyword": task.keyword,
            "country": task.country,
            "status": task.status,
            "progress": task.progress,
        },
    }


@router.get("/agent/task-status/{task_id}")
async def task_status(task_id: int):
    task = get_task_status(task_id)
    if not task:
        return {"success": False, "message": "任务未找到"}

    return {
        "success": True,
        "data": {
            "id": task.id,
            "progress": task.progress,
            "status": task.status,
            "keyword": task.keyword,
            "country": task.country,
        },
    }


@router.post("/agent/update-task-progress/{task_id}")
async def update_task(task_id: int, progress: int, status: str | None = None):
    task = update_task_progress(task_id, progress, status)
    if not task:
        return {"success": False, "message": "任务未找到"}

    return {
        "success": True,
        "data": {
            "id": task.id,
            "progress": task.progress,
            "status": task.status,
        },
    }