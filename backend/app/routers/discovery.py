from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.website_discovery_service import (
    create_discovery_task,
    run_discovery_task,
)
from app.services.discovery_ingest_service import ingest_selected_websites

router = APIRouter(prefix="/discovery", tags=["discovery"])


class CreateDiscoveryTaskRequest(BaseModel):
    keyword: str
    country: str | None = None
    source_engine: str = "mock"


@router.post("/tasks")
def create_task(payload: CreateDiscoveryTaskRequest, db: Session = Depends(get_db)):
    try:
        result = create_discovery_task(
            db=db,
            keyword=payload.keyword,
            country=payload.country,
            source_engine=payload.source_engine,
        )
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/run")
def run_task(task_id: int, db: Session = Depends(get_db)):
    try:
        result = run_discovery_task(db=db, task_id=task_id)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/tasks/{task_id}/ingest-selected")
def ingest_task_selected(task_id: int, db: Session = Depends(get_db)):
    try:
        result = ingest_selected_websites(db=db, task_id=task_id)
        return {"success": True, "data": result}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))