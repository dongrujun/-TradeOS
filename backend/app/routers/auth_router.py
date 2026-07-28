from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.team_auth import make_token, verify_password, user_from_headers_or_token, resolve_user_from_db


router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    username = (payload.username or "").strip()
    password = payload.password or ""

    if not username or not password:
        raise HTTPException(status_code=400, detail="账号和密码不能为空")

    row = db.execute(
        text(
            """
            SELECT id, username, display_name, password_hash, role, status
            FROM app_users
            WHERE username = :username
            LIMIT 1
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
    }

    return {
        "success": True,
        "data": {
            "token": make_token(user),
            "user": user,
        },
        "message": "登录成功",
    }


@router.get("/me")
def me(request: Request, db: Session = Depends(get_db)):
    user = resolve_user_from_db(db, user_from_headers_or_token(request))
    return {
        "success": True,
        "data": {
            "user": user,
        },
    }
