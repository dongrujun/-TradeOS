from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.team_auth import resolve_user_from_db, user_from_headers_or_token

router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"])


class WhatsAppAccountCreate(BaseModel):
    account_name: str = Field(min_length=1, max_length=120)
    phone_number_id: str = Field(min_length=1, max_length=120)
    business_account_id: Optional[str] = Field(default=None, max_length=120)
    access_token: str = Field(min_length=1)
    verify_token: str = Field(min_length=1, max_length=255)
    ai_endpoint: Optional[str] = Field(default=None, max_length=512)
    daily_limit: int = Field(default=100, ge=1, le=100_000)
    remark: Optional[str] = Field(default=None, max_length=500)


def _require_admin(request: Request, db: Session) -> dict[str, Any]:
    user = resolve_user_from_db(db, user_from_headers_or_token(request))
    if not user.get("id"):
        raise HTTPException(status_code=401, detail="请先登录")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可以管理 WhatsApp 账号")
    return user


@router.get("/ping")
def ping():
    return {"success": True, "message": "whatsapp module ok"}


@router.get("/accounts")
def list_accounts(request: Request, db: Session = Depends(get_db)):
    _require_admin(request, db)
    rows = db.execute(
        text(
            """
            SELECT
              id,
              account_name,
              phone_number_id,
              business_account_id,
              ai_endpoint,
              daily_limit,
              used_today,
              status,
              remark,
              created_at,
              updated_at,
              CASE WHEN verify_token IS NULL OR verify_token = '' THEN 0 ELSE 1 END
                AS verify_token_configured
            FROM whatsapp_accounts
            ORDER BY id DESC
            """
        )
    ).mappings().all()
    return {"success": True, "items": [dict(row) for row in rows]}


@router.post("/accounts")
def create_account(
    request: Request,
    payload: WhatsAppAccountCreate,
    db: Session = Depends(get_db),
):
    _require_admin(request, db)
    try:
        db.execute(
            text(
                """
                INSERT INTO whatsapp_accounts
                (
                  account_name,
                  phone_number_id,
                  business_account_id,
                  access_token,
                  verify_token,
                  ai_endpoint,
                  daily_limit,
                  remark,
                  status
                )
                VALUES
                (
                  :account_name,
                  :phone_number_id,
                  :business_account_id,
                  :access_token,
                  :verify_token,
                  :ai_endpoint,
                  :daily_limit,
                  :remark,
                  'active'
                )
                """
            ),
            payload.model_dump(),
        )
        db.commit()
        return {"success": True, "message": "WhatsApp 账号绑定成功"}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/accounts/{account_id}/disable")
def disable_account(
    account_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    _require_admin(request, db)
    try:
        result = db.execute(
            text(
                """
                UPDATE whatsapp_accounts
                SET status = 'inactive'
                WHERE id = :account_id
                """
            ),
            {"account_id": account_id},
        )
        if not result.rowcount:
            raise HTTPException(status_code=404, detail="WhatsApp 账号不存在")
        db.commit()
        return {"success": True, "message": "WhatsApp 账号已停用"}
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
