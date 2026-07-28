from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.fetch_service import fetch_and_save_page


router = APIRouter(prefix="/crawl", tags=["crawl"])


class FetchPageRequest(BaseModel):
    url: str
    source_type: str = "manual"


@router.post("/fetch")
def fetch_page(payload: FetchPageRequest, db: Session = Depends(get_db)):
    try:
        result = fetch_and_save_page(
            db=db,
            url=payload.url,
            source_type=payload.source_type,
        )
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))