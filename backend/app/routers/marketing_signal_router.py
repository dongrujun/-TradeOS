from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.marketing_signal_service import (
    batch_enrich_recent_customers,
    check_domain_marketing_signals,
    enrich_customer_marketing_signals,
)


router = APIRouter(
    prefix="/api/marketing-signals",
    tags=["marketing-signals"],
)


class DomainSignalRequest(BaseModel):
    domain: str = Field(..., description="官网域名或完整URL")
    company_name: str | None = Field(default=None, description="公司名称，可选")


@router.post("/check-domain")
def check_domain(payload: DomainSignalRequest):
    """
    旁路查询：只查 domain 的 Google Ads / Business Listings 信号。
    不写数据库，不影响现有链路。
    """
    try:
        data = check_domain_marketing_signals(
            domain=payload.domain,
            company_name=payload.company_name,
        )
        return {
            "success": True,
            "data": data,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/customers/{customer_id}/refresh")
def refresh_customer(
    customer_id: int,
    save: bool = Query(default=True, description="true=写回客户池；false=只查询不保存"),
    db: Session = Depends(get_db),
):
    """
    手动富化某个客户。
    只有主动调用这个接口时，才会查 DataForSEO。
    """
    try:
        data = enrich_customer_marketing_signals(
            db=db,
            customer_id=customer_id,
            save=save,
        )
        return {
            "success": True,
            "data": data,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/customers/batch-refresh")
def batch_refresh_customers(
    limit: int = Query(default=10, ge=1, le=50),
    only_without_signal: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    """
    手动批量富化最近客户。
    不会自动挂入找客户主链路。
    """
    try:
        results = batch_enrich_recent_customers(
            db=db,
            limit=limit,
            only_without_signal=only_without_signal,
        )
        return {
            "success": True,
            "data": {
                "processed": len(results),
                "results": results,
            },
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
