from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.customer_contact_enrich_service import enrich_customer_contact_by_customer_id

router = APIRouter(prefix="/customer-contact", tags=["customer-contact"])


class EnrichCustomerContactRequest(BaseModel):
    customer_id: int


@router.post("/enrich")
def enrich_customer_contact(payload: EnrichCustomerContactRequest, db: Session = Depends(get_db)):
    try:
        result = enrich_customer_contact_by_customer_id(
            db=db,
            customer_id=payload.customer_id,
        )
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))