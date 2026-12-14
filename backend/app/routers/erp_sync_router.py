"""[FILE ROLE NOTE] ERP 客户同步接口

功能: 把外贸 ERP（WebERP）的客户主数据只读拉进本系统缓存，并提供查询。
      方向固定：ERP -> TradeOS，单向；不修改 ERP 任何数据（回写见 push 接口，须显式确认）。
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.request_context import get_company_code
from app.core.team_auth import resolve_user_from_db, user_from_headers_or_token
from app.integrations import erp_client
from app.models.erp_customer import ErpCustomerCache

router = APIRouter(prefix="/api/integrations/erp", tags=["integrations-erp"])


def _require_user(request: Request, db: Session) -> Dict[str, Any]:
    user = resolve_user_from_db(db, user_from_headers_or_token(request))
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="请先登录后再查看 ERP 客户")
    return user


def _resolve_company(user: Dict[str, Any]) -> str:
    company = (
        get_company_code()
        or str(user.get("company_code") or "").strip()
        or erp_client.session_company_code()
        or (settings.ERP_COMPANY_CODE or "").strip()
    )
    if not company:
        raise HTTPException(
            status_code=400,
            detail="无法确定企业代码：请从 ERP「客户增长」菜单进入，或配置 ERP_COMPANY_CODE",
        )
    return company


class SyncRequest(BaseModel):
    page_size: int = 500
    max_pages: int = 20
    where: Optional[str] = None


class PushCustomerRequest(BaseModel):
    """显式确认后回写 ERP 客户（阶段 4）。"""
    confirm: bool = False
    erp_cus_no: str = Field(..., min_length=1)
    erp_cus_name: str = Field(..., min_length=1)
    contact_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    country: Optional[str] = None
    address: Optional[str] = None


@router.get("/status")
def erp_status(request: Request, db: Session = Depends(get_db)):
    user = _require_user(request, db)
    company = ""
    try:
        company = _resolve_company(user)
    except HTTPException:
        company = (settings.ERP_COMPANY_CODE or "").strip()

    q = db.query(ErpCustomerCache)
    if company:
        q = q.filter(ErpCustomerCache.erp_company == company)
    total = q.with_entities(func.count(ErpCustomerCache.id)).scalar() or 0
    last_q = db.query(func.max(ErpCustomerCache.synced_at))
    if company:
        last_q = last_q.filter(ErpCustomerCache.erp_company == company)
    last = last_q.scalar()
    cfg = erp_client.describe_config()
    if company:
        cfg["company_code"] = company
    return {
        "success": True,
        "data": {
            "config": cfg,
            "cached_customers": int(total),
            "last_synced_at": last.isoformat(sep=" ") if last else None,
            "direction": "ERP -> TradeOS（只读）",
            "source_table": erp_client.ERP_CUSTOMER_TABLE,
            "company_code": company or None,
        },
    }


@router.post("/sync-trade_customers")
def sync_customers(
    request: Request,
    payload: SyncRequest | None = None,
    db: Session = Depends(get_db),
):
    """从 ERP 拉客户主数据写入缓存表。只读 ERP，不改 ERP。"""
    user = _require_user(request, db)
    payload = payload or SyncRequest()
    company = _resolve_company(user)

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
    user = _require_user(request, db)
    company = _resolve_company(user)
    query = db.query(ErpCustomerCache).filter(ErpCustomerCache.erp_company == company)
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
        "data": {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "company": company,
        },
    }


@router.post("/push-customer")
def push_customer(
    request: Request,
    payload: PushCustomerRequest,
    db: Session = Depends(get_db),
):
    """显式确认后，经现成 /Public/save 写回 ERP 客户（禁止静默写）。"""
    import requests

    user = _require_user(request, db)
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="必须 confirm=true 才会写入 ERP")
    company = _resolve_company(user)
    bearer = erp_client.session_erp_bearer() or erp_client.get_token()
    url = erp_client._base_url() + "/Public/save"
    body = {
        "TableName": "rp_cusmas",
        "Data": {
            "f_cus_no": payload.erp_cus_no.strip(),
            "f_cus_dsp": payload.erp_cus_name.strip(),
            "f_contactc": (payload.contact_name or "").strip(),
            "f_phone": (payload.phone or "").strip(),
            "f_Email": (payload.email or "").strip(),
            "CountryName": (payload.country or "").strip(),
            "f_addric": (payload.address or "").strip(),
        },
    }
    try:
        resp = requests.post(
            url,
            json=body,
            timeout=settings.ERP_TIMEOUT,
            headers=erp_client._headers({"Authorization": f"Bearer {bearer}"}),
        )
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail=f"调用 ERP 保存失败: {exc}") from exc
    if resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"ERP 保存失败 HTTP {resp.status_code}: {resp.text[:400]}",
        )
    return {
        "success": True,
        "data": {"company": company, "erp_cus_no": payload.erp_cus_no, "erp_response": resp.json() if resp.content else None},
        "message": "已请求写入 ERP 客户（请在 ERP 侧核对）",
    }
