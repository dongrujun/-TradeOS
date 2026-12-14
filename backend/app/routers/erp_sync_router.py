"""[FILE ROLE NOTE] ERP 客户同步接口

功能: 把外贸 ERP（WebERP）的客户主数据只读拉进本系统缓存，并提供查询。
      方向固定：ERP -> TradeOS，单向；不修改 ERP 任何数据。
调用方: 前端/脚本；ERP 客户页签
依赖: app/integrations/erp_client.py、app/models/erp_customer.py
删除建议: 删掉后只影响 ERP 客户同步；本系统自有客户池不受影响。
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.team_auth import resolve_user_from_db, user_from_headers_or_token
from app.integrations import erp_client
from app.models.erp_customer import ErpCustomerCache

router = APIRouter(prefix="/api/integrations/erp", tags=["integrations-erp"])


def _require_user(request: Request, db: Session) -> Dict[str, Any]:
    """与「企业大脑」同口径：ERP 客户主数据只给登录用户看。"""
    user = resolve_user_from_db(db, user_from_headers_or_token(request))
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="请先登录后再查看 ERP 客户")
    return user


class SyncRequest(BaseModel):
    page_size: int = 500
    max_pages: int = 20
    # 例：f_cus_no <> '' AND ISNULL(bStop,0)=0
    where: Optional[str] = None


@router.get("/status")
def erp_status(request: Request, db: Session = Depends(get_db)):
    _require_user(request, db)
    total = db.query(func.count(ErpCustomerCache.id)).scalar() or 0
    last = db.query(func.max(ErpCustomerCache.synced_at)).scalar()
    return {
        "success": True,
        "data": {
            "config": erp_client.describe_config(),
            "cached_customers": int(total),
            "last_synced_at": last.isoformat(sep=" ") if last else None,
            "direction": "ERP -> TradeOS（只读）",
            "source_table": erp_client.ERP_CUSTOMER_TABLE,
        },
    }


@router.post("/sync-customers")
def sync_customers(
    request: Request,
    payload: SyncRequest | None = None,
    db: Session = Depends(get_db),
):
    """从 ERP 拉客户主数据写入缓存表。只读 ERP，不改 ERP。"""
    _require_user(request, db)
    payload = payload or SyncRequest()
    company = (settings.ERP_COMPANY_CODE or "").strip()

    try:
        rows = erp_client.fetch_customers(
            page_size=payload.page_size,
            max_pages=payload.max_pages,
            where=payload.where,
        )
    except erp_client.ErpNotConfigured as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except erp_client.ErpRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    existing = {
        row.erp_cus_no: row
        for row in db.query(ErpCustomerCache).filter(ErpCustomerCache.erp_company == company).all()
    }

    inserted = updated = skipped = 0
    for raw in rows:
        data = erp_client.normalize_customer(raw)
        cus_no = data.get("erp_cus_no")
        if not cus_no:
            skipped += 1
            continue
        data["erp_company"] = company
        data["raw_json"] = json.dumps(raw, ensure_ascii=False)[:1000000]
        target = existing.get(cus_no)
        if target is None:
            obj = ErpCustomerCache(**data)
            db.add(obj)
            existing[cus_no] = obj
            inserted += 1
        else:
            for field, value in data.items():
                setattr(target, field, value)
            target.synced_at = func.now()
            updated += 1

    db.commit()
    return {
        "success": True,
        "data": {
            "fetched": len(rows),
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped,
            "company": company,
        },
        "message": "ERP 客户已同步到本地缓存（ERP 数据未被修改）",
    }


@router.get("/customers")
def list_cached_customers(
    request: Request,
    keyword: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    _require_user(request, db)
    query = db.query(ErpCustomerCache)
    keyword = (keyword or "").strip()
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(
            (ErpCustomerCache.erp_cus_no.like(like))
            | (ErpCustomerCache.erp_cus_name.like(like))
            | (ErpCustomerCache.country.like(like))
        )

    total = query.count()
    rows = (
        query.order_by(ErpCustomerCache.erp_cus_no.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    items: list[Dict[str, Any]] = [row.to_dict() for row in rows]
    return {
        "success": True,
        "data": {"items": items, "total": total, "page": page, "page_size": page_size},
    }
