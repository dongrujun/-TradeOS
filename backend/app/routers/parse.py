from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.parse_service import parse_raw_page_and_save


router = APIRouter(prefix="/parse", tags=["parse"])


class ParsePageRequest(BaseModel):
    raw_page_id: int


@router.post("/raw-page")
def parse_page(payload: ParsePageRequest, db: Session = Depends(get_db)):
    try:
        result = parse_raw_page_and_save(db=db, raw_page_id=payload.raw_page_id)
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))