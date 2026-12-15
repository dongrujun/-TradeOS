from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.company_intelligence_service import (
    list_company_intelligence_by_task,
    run_company_intelligence_for_discovered_website,
)


router = APIRouter(
    prefix="/api/company-intelligence",
    tags=["company-intelligence"],
)


class DiscoveredWebsiteRefreshRequest(BaseModel):
    task_id: int | None = None
    discovered_website_id: int | None = None
    company_name: str | None = None
    domain: str = Field(..., description="域名")
    candidate_url: str | None = None
    website: str | None = None
    source_engine: str | None = None
    include_customs: bool = False


@router.get("/tasks/{task_id}/websites")
def task_websites(
    task_id: int,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    try:
        data = list_company_intelligence_by_task(db, task_id=task_id, limit=limit, offset=offset)
        return {"success": True, "data": data}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/discovered-websites/{discovered_website_id}/refresh")
def refresh_discovered_website(
    discovered_website_id: int,
    include_customs: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    try:
        row = db.execute(text("""
            SELECT TOP 1 id, task_id, domain, candidate_url, title, source_engine
            FROM trade_discovered_websites
            WHERE id=:id
            
        """), {"id": discovered_website_id}).mappings().first()

        if not row:
            raise ValueError(f"discovered website not found: {discovered_website_id}")

        data = run_company_intelligence_for_discovered_website(
            db,
            task_id=row["task_id"],
            discovered_website_id=row["id"],
            company_name=row.get("title"),
            domain=row["domain"],
            candidate_url=row["candidate_url"],
            website=row["candidate_url"],
            source_engine=row.get("source_engine"),
            include_customs=include_customs,
        )
        return {"success": True, "data": data}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/refresh-domain")
def refresh_domain(payload: DiscoveredWebsiteRefreshRequest, db: Session = Depends(get_db)):
    try:
        data = run_company_intelligence_for_discovered_website(
            db,
            task_id=payload.task_id,
            discovered_website_id=payload.discovered_website_id,
            company_name=payload.company_name,
            domain=payload.domain,
            candidate_url=payload.candidate_url,
            website=payload.website,
            source_engine=payload.source_engine,
            include_customs=payload.include_customs,
        )
        return {"success": True, "data": data}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/customers/{customer_id}/refresh")
def refresh_customer_after_enrich_intelligence(
    customer_id: int,
    include_customs: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    from app.services.company_intelligence_service import run_company_intelligence_for_customer_after_enrich

    try:
        data = run_company_intelligence_for_customer_after_enrich(
            db,
            customer_id=customer_id,
            include_customs=include_customs,
        )
        return {"success": True, "data": data}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/customers/{customer_id}/report")
def get_customer_intelligence_report(customer_id: int, db: Session = Depends(get_db)):
    row = db.execute(text("""
        SELECT TOP 1 *
        FROM company_intelligence_reports
        WHERE customer_id=:customer_id
        
    """), {"customer_id": customer_id}).mappings().first()

    return {
        "success": True,
        "data": dict(row) if row else None,
    }


class WebsiteIntelligenceRequest(BaseModel):
    website: str = Field(..., description="官网 URL，例如 https://www.eflowvalve.com")
    include_customs: bool = False


@router.post("/website/refresh")
def refresh_by_website_after_enrich(payload: WebsiteIntelligenceRequest, db: Session = Depends(get_db)):
    """
    前端只传 website。
    后端自动解析 customer / company_profile。
    只对 AI 富化后正式入库的公司做广告背调。
    """
    from app.services.company_intelligence_service import run_company_intelligence_by_website_after_enrich

    try:
        data = run_company_intelligence_by_website_after_enrich(
            db,
            website=payload.website,
            include_customs=payload.include_customs,
        )
        return {
            "success": bool(data.get("success")),
            "data": data,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/website/report")
def get_report_by_website(website: str, db: Session = Depends(get_db)):
    from app.services.company_intelligence_service import normalize_domain

    domain = normalize_domain(website)

    row = db.execute(text("""
        SELECT TOP 1 *
        FROM company_intelligence_reports
        WHERE domain=:domain
        ORDER BY updated_at DESC, id DESC
        
    """), {"domain": domain}).mappings().first()

    return {
        "success": True,
        "data": dict(row) if row else None,
    }


@router.get("/website/summary")
def get_website_intelligence_summary(website: str, db: Session = Depends(get_db)):
    from app.services.company_intelligence_service import get_company_intelligence_summary_by_website

    data = get_company_intelligence_summary_by_website(db, website=website)

    return {
        "success": True,
        "data": data,
    }


@router.get("/customers/{customer_id}/summary")
def get_customer_intelligence_summary(customer_id: int, db: Session = Depends(get_db)):
    from app.services.company_intelligence_service import get_company_intelligence_summary_by_customer_id

    data = get_company_intelligence_summary_by_customer_id(db, customer_id=customer_id)

    return {
        "success": True,
        "data": data,
    }
