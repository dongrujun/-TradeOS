from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.merge_service import merge_company_by_domain


router = APIRouter(prefix="/companies", tags=["companies"])


class MergeCompanyRequest(BaseModel):
    domain: str


@router.post("/merge-by-domain")
def merge_company(payload: MergeCompanyRequest, db: Session = Depends(get_db)):
    try:
        result = merge_company_by_domain(db=db, domain=payload.domain.strip().lower())
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))