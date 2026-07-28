from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.company_profile_enrich_service import enrich_company_profile_by_id

router = APIRouter(prefix="/company-profile", tags=["company-profile"])


class EnrichCompanyProfileRequest(BaseModel):
    company_profile_id: int


@router.post("/enrich")
def enrich_company_profile(payload: EnrichCompanyProfileRequest, db: Session = Depends(get_db)):
    try:
        result = enrich_company_profile_by_id(
            db=db,
            company_profile_id=payload.company_profile_id,
        )
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))