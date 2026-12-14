from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.request_context import get_company_code
from app.core.tables import DISCOVERED_WEBSITES, DISCOVERY_TASKS
from app.services.discovery_settings_service import (
    get_discovery_settings,
    update_discovery_settings,
)
from app.services.discovery_billing_service import quote_wallet
from app.services.ai_wallet_snapshot_service import (
    read_ai_wallet_snapshot,
    upsert_ai_wallet_snapshot,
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
    include_ecommerce: bool | None = None
    include_customs: bool | None = None
    customs_markets: list[str] | None = None


@router.get("/settings")
def read_settings(db: Session = Depends(get_db)):
    try:
        data = get_discovery_settings(db)
        return {"success": True, "data": data}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/wallet")
def read_wallet(db: Session = Depends(get_db)):
    """Refresh ERP AI wallet into enterprise DB snapshot and return both."""
    try:
        live = quote_wallet()
        snap = upsert_ai_wallet_snapshot(db, live)
        if not snap:
            snap = read_ai_wallet_snapshot(db)
        return {
            "success": True,
            "data": {
                "available_minor": live.get("availableMinor"),
                "currency": live.get("currency") or "CNY",
                "per_call_yuan": live.get("perCallYuan"),
                "billing_ready": bool(live.get("billingReady")),
                "price_ready": bool(live.get("priceReady")),
                "price_error": live.get("priceError"),
                "wallet_unreachable": bool(live.get("wallet_unreachable")),
                "ai_enabled": live.get("aiEnabled"),
                "enterprise_snapshot": snap,
            },
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/candidates")
def list_candidates(
    db: Session = Depends(get_db),
    only_with_contact: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
):
    """List discovered websites; default keeps only reachable-contact leads."""
    try:
        contact_sql = ""
        if only_with_contact:
            contact_sql = """
              AND (
                    (contact_email IS NOT NULL AND contact_email <> '')
                 OR (contact_phone IS NOT NULL AND contact_phone <> '')
                 OR (contact_whatsapp IS NOT NULL AND contact_whatsapp <> '')
              )
            """
        rows = db.execute(
            text(
                f"""
                SELECT TOP (:limit)
                       id, task_id, domain, title, candidate_url, is_selected,
                       confidence_score, contact_email, contact_phone, contact_whatsapp,
                       created_at
                  FROM dbo.{DISCOVERED_WEBSITES}
                 WHERE 1=1
                   {contact_sql}
                 ORDER BY id DESC
                """
            ),
            {"limit": limit},
        ).mappings().all()
        tasks = db.execute(
            text(
                f"""
                SELECT TOP 20
                       id, status, total_found, keyword, source_engine,
                       latest_message, created_at
                  FROM dbo.{DISCOVERY_TASKS}
                 ORDER BY id DESC
                """
            )
        ).mappings().all()

        def _fmt(row):
            d = dict(row)
            created = d.get("created_at")
            if created is not None and hasattr(created, "isoformat"):
                d["created_at"] = created.isoformat(sep=" ", timespec="seconds")
            return d

        return {
            "success": True,
            "data": {
                "only_with_contact": only_with_contact,
                "sites": [_fmt(r) for r in rows],
                "tasks": [_fmt(t) for t in tasks],
            },
        }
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
