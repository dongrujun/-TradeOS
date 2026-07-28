from sqlalchemy.orm import Session
from app.models.task import Task

def create_task(db: Session, keyword: str, country: str) -> Task:
    # 创建任务，初始状态为 "pending"（待处理），进度为 0
    task = Task(keyword=keyword, country=country, status="pending", progress=0)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task

def update_task_progress(db: Session, task_id: int, progress: int):
    # 更新任务进度
    task = db.query(Task).filter(Task.id == task_id).first()
    if task:
        task.progress = progress
        task.status = "in-progress" if progress < 100 else "completed"
        db.commit()
        db.refresh(task)
        return task
    return None

def get_task_status(db: Session, task_id: int) -> Task:
    # 获取任务状态和进度
    return db.query(Task).filter(Task.id == task_id).first()