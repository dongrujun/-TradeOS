from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.enterprise_db import (
    enterprise_mode_enabled,
    open_enterprise_session,
)
from app.core.request_context import set_company_code
from app.core.team_auth import (
    make_token,
    password_hash,
    verify_password,
    user_from_headers_or_token,
    resolve_user_from_db,
)
from app.services.erp_session_store import put as put_erp_session
from app.services.erp_ticket import verify_erp_ticket


router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str
    company_code: Optional[str] = None


class ErpExchangeRequest(BaseModel):
    ticket: str


def _open_db_for_company(company: str) -> Session:
    company = (company or "").strip()
    if enterprise_mode_enabled():
        if not company:
            raise HTTPException(status_code=400, detail="缺少企业代码")
        set_company_code(company)
        return open_enterprise_session(company)
    return SessionLocal()


@router.post("/erp-exchange")
def erp_exchange(payload: ErpExchangeRequest):
    """Exchange ERP bootstrap ticket → TradeOS session (+ store LLM access server-side)."""
    claims = verify_erp_ticket((payload.ticket or "").strip())
    if not claims:
        raise HTTPException(status_code=401, detail="ERP 换票失败：ticket 无效或已过期")

    company = str(claims.get("company") or "").strip()
    user_code = str(claims.get("user") or "").strip()
    display = str(claims.get("name") or user_code).strip() or user_code
    if not company or not user_code:
        raise HTTPException(status_code=401, detail="ERP 换票失败：ticket 缺少企业或用户")
    username = f"{company}__{user_code}"

    db = _open_db_for_company(company)
    try:
        row = db.execute(
            text(
                """
                SELECT TOP 1 id, username, display_name, role, status
                FROM trade_app_users
                WHERE username = :username
                """
            ),
            {"username": username},
        ).mappings().fetchone()

        if not row:
            db.execute(
                text(
                    """
                    INSERT INTO trade_app_users (username, display_name, password_hash, role, status)
                    VALUES (:username, :display_name, :password_hash, :role, N'active')
                    """
                ),
                {
                    "username": username,
                    "display_name": display,
                    "password_hash": password_hash("!erp-sso-no-password!"),
                    "role": "sales",
                },
            )
            db.commit()
            row = db.execute(
                text(
                    """
                    SELECT TOP 1 id, username, display_name, role, status
                    FROM trade_app_users
                    WHERE username = :username
                    """
                ),
                {"username": username},
            ).mappings().fetchone()
        else:
            db.execute(
                text(
                    """
                    UPDATE trade_app_users
                    SET display_name = :display_name, status = N'active'
                    WHERE id = :id
                    """
                ),
                {"display_name": display, "id": row["id"]},
            )
            db.commit()
            row = db.execute(
                text(
                    """
                    SELECT TOP 1 id, username, display_name, role, status
                    FROM trade_app_users
                    WHERE id = :id
                    """
                ),
                {"id": row["id"]},
            ).mappings().fetchone()

        if not row:
            raise HTTPException(status_code=500, detail="无法创建或更新本地用户")

        user = {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "status": row["status"],
            "company_code": company,
            "erp_user_code": user_code,
        }
        token = make_token(user)
        put_erp_session(
            token,
            {
                "company_code": company,
                "erp_user_code": user_code,
                "conversation_id": str(claims.get("conversation_id") or ""),
                "llm_access_token": str(claims.get("llm_access") or ""),
                "llm_base_url": str(claims.get("llm_base") or ""),
                "llm_exp": claims.get("llm_exp"),
                "erp_access_token": str(claims.get("erp_access") or ""),
            },
        )
        return {
            "success": True,
            "data": {
                "token": token,
                "user": user,
                "company_code": company,
                "conversation_id": claims.get("conversation_id"),
                "llm_base_url": claims.get("llm_base"),
                "llm_expires_at": claims.get("llm_exp"),
            },
            "message": "ERP 登录已接入 TradeOS",
        }
    finally:
        db.close()


@router.post("/login")
def login(payload: LoginRequest):
    username = (payload.username or "").strip()
    password = payload.password or ""

    if not username or not password:
        raise HTTPException(status_code=400, detail="账号和密码不能为空")

    company = (payload.company_code or "").strip()
    if not company and "__" in username:
        company = username.split("__", 1)[0].strip()
    if enterprise_mode_enabled() and not company:
        import os

        company = (os.getenv("TRADEOS_DEV_COMPANY", "") or "").strip()
    if enterprise_mode_enabled() and not company:
        raise HTTPException(
            status_code=400,
            detail="企业独库模式登录需提供 company_code，或使用 company__user 账号格式",
        )

    db = _open_db_for_company(company) if enterprise_mode_enabled() else SessionLocal()
    try:
        row = db.execute(
            text(
                """
                SELECT TOP 1 id, username, display_name, password_hash, role, status
                FROM trade_app_users
                WHERE username = :username
                """
            ),
            {"username": username},
        ).mappings().fetchone()

        if not row:
            raise HTTPException(status_code=401, detail="账号或密码错误")

        if str(row.get("status") or "") != "active":
            raise HTTPException(status_code=403, detail="账号已停用")

        if not verify_password(password, row.get("password_hash") or ""):
            raise HTTPException(status_code=401, detail="账号或密码错误")

        user = {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "role": row["role"],
            "status": row["status"],
            "company_code": company,
        }

        return {
            "success": True,
            "data": {
                "token": make_token(user),
                "user": user,
            },
            "message": "登录成功",
        }
    finally:
        db.close()


@router.get("/me")
def me(request: Request, db: Session = Depends(get_db)):
    user = resolve_user_from_db(db, user_from_headers_or_token(request))
    return {
        "success": True,
        "data": {
            "user": user,
        },
    }
