from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.agent_discovery_service import discover_customers_by_keyword

router = APIRouter(prefix="/agent", tags=["agent"])


class DiscoverCustomersRequest(BaseModel):
    keyword: str
    country: str | None = None
    source_engine: str = "brightdata"


@router.post("/discover-customers")
def discover_customers(
    payload: DiscoverCustomersRequest,
    db: Session = Depends(get_db),
):
    try:
        result = discover_customers_by_keyword(
            db=db,
            keyword=payload.keyword,
            country=payload.country,
            source_engine=payload.source_engine,
        )
        return {
            "success": True,
            "data": result,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))