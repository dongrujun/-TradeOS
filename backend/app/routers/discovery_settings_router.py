from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.request_context import get_company_code
from app.services.discovery_settings_service import (
    get_discovery_settings,
    update_discovery_settings,
)

router = APIRouter(prefix="/discovery", tags=["discovery-settings"])


class DiscoverySettingsUpdate(BaseModel):
    primary_engine: str | None = None
    fallback_engine: str | None = None
    enable_dataforseo: bool | None = None
    enable_brightdata: bool | None = None
    max_search_pages: int | None = Field(default=None, ge=1, le=80)
    max_candidates: int | None = Field(default=None, ge=20, le=500)
    max_ai_reviews: int | None = Field(default=None, ge=0, le=300)
    use_ai_review: bool | None = None
    billing_enabled: bool | None = None


@router.get("/settings")
def read_settings(db: Session = Depends(get_db)):
    try:
        data = get_discovery_settings(db)
        return {"success": True, "data": data}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/settings")
def put_settings(payload: DiscoverySettingsUpdate, db: Session = Depends(get_db)):
    try:
        body = payload.model_dump(exclude_unset=True)
        data = update_discovery_settings(
            db,
            body,
            updated_by=(get_company_code() or "")[:120] or None,
        )
        return {"success": True, "data": data}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
