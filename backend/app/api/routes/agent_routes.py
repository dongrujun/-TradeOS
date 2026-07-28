from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.core.database import get_db # [cite: 215]
from app.services.task_service import (
    create_task, 
    get_task_status, 
    update_task_progress, 
    start_real_discovery # 现在可以正常导入了
)

router = APIRouter()

class TaskRequest(BaseModel):
    keyword: str  # 支持空格分隔
    country: str = "global"

@router.post("/agent/discover-customers")
async def discover_customers(
    request: TaskRequest, 
    background_tasks: BackgroundTasks, 
    db: Session = Depends(get_db)
):
    try:
        # 1. 登记任务
        task = create_task(db, request.keyword, request.country)
        
        # 2. 开启后台搜寻引擎（不阻塞前端响应）
        background_tasks.add_task(start_real_discovery, db, task.id, request.keyword)
        
        return {
            "success": True, 
            "task_id": task.id,
            "message": "TradeOS 引擎已接收指令，正在执行全网搜寻..."
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/agent/task-status/{task_id}")
async def task_status(task_id: int, db: Session = Depends(get_db)):
    task = get_task_status(db, task_id)
    if task:
        return {"success": True, "data": {"progress": task.progress, "status": task.status}}
    return {"success": False, "message": "任务未找到"}