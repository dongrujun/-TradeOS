from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
import io

from app.core.database import get_db
from app.services.customer_build_service import build_customer_from_company
from app.services.customer_query_service import (
    get_customers_list,
    build_customers_csv,
)

router = APIRouter(prefix="/customers", tags=["customers"])


class BuildCustomerRequest(BaseModel):
    company_profile_id: int


@router.post("/build-from-company")
def build_customer(payload: BuildCustomerRequest, db: Session = Depends(get_db)):
    try:
        result = build_customer_from_company(
            db=db,
            company_profile_id=payload.company_profile_id,
        )
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/list")
def list_customers(
    page: int = Query(default=1),
    page_size: int = Query(default=100),
    db: Session = Depends(get_db),
):
    try:
        result = get_customers_list(
            db=db,
            page=page,
            page_size=page_size,
        )
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/export-csv")
def export_customers_csv(db: Session = Depends(get_db)):
    try:
        csv_text = build_customers_csv(db=db)
        buffer = io.BytesIO(csv_text.encode("utf-8-sig"))

        return StreamingResponse(
            buffer,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": "attachment; filename=customers_export.csv"
            },
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))