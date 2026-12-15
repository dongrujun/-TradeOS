import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional, Dict, Any

from fastapi import Header, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings


TOKEN_TTL_SECONDS = int(os.getenv("TEAM_AUTH_TOKEN_TTL_SECONDS", str(7 * 24 * 3600)))


def _secret() -> bytes:
    raw = (
        os.getenv("TEAM_AUTH_SECRET")
        or os.getenv("SECRET_KEY")
        or settings.DB_PASSWORD
    )
    if raw:
        return raw.encode("utf-8")
    if settings.APP_ENV.lower() in {"development", "test"}:
        return b"tradeos-development-secret-change-me"
    raise RuntimeError("生产环境必须配置 TEAM_AUTH_SECRET 或 SECRET_KEY")


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("utf-8").rstrip("=")


def _b64_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("utf-8"))


def make_token(user: Dict[str, Any]) -> str:
    payload = {
        "id": user.get("id"),
        "username": user.get("username"),
        "display_name": user.get("display_name") or user.get("username"),
        "role": user.get("role") or "sales",
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    company = (user.get("company_code") or "").strip()
    if company:
        payload["company_code"] = company
    erp_user = (user.get("erp_user_code") or "").strip()
    if erp_user:
        payload["erp_user_code"] = erp_user
    payload_b64 = _b64_encode(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_secret(), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def parse_token(token: str) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    payload_b64, sig = token.rsplit(".", 1)
    expected = hmac.new(_secret(), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(_b64_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp") or 0) < int(time.time()):
        return None
    return payload


def password_hash(raw: str) -> str:
    raw = raw or ""
    iterations = 260_000
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", raw.encode("utf-8"), salt.encode("utf-8"), iterations
    ).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def verify_password(raw: str, stored: str) -> bool:
    raw = raw or ""
    stored = stored or ""

    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, iterations, salt, expected = stored.split("$", 3)
            actual = hashlib.pbkdf2_hmac(
                "sha256", raw.encode("utf-8"), salt.encode("utf-8"), int(iterations)
            ).hex()
            return hmac.compare_digest(actual, expected)
        except (TypeError, ValueError):
            return False

    # Backward compatibility for existing deployments. New passwords always use PBKDF2.
    sha = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return hmac.compare_digest(stored, raw) or hmac.compare_digest(stored, sha) or hmac.compare_digest(stored, "sha256$" + sha)


def user_from_headers_or_token(
    request: Request,
    x_user_id: Optional[str] = None,
    x_user_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    兼容两种方式：
    1. 新登录：Authorization: Bearer <token>
    2. 老前端临时测试：X-User-Id / X-User-Name

    注意：这个函数会被普通函数直接调用，不能依赖 FastAPI Header() 注入。
    所以这里必须直接从 request.headers 读取。
    """
    auth = request.headers.get("authorization") or request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        payload = parse_token(auth.split(" ", 1)[1].strip())
        if payload:
            return {
                "id": payload.get("id"),
                "username": payload.get("username"),
                "display_name": payload.get("display_name") or payload.get("username") or "未知用户",
                "role": payload.get("role") or "sales",
            }

    def clean_header_value(value):
        if value is None:
            return None
        value = str(value).strip()
        if not value:
            return None
        # 防止 FastAPI Header 对象被字符串化后进入业务数据
        if value.startswith("annotation=") or "json_schema_extra" in value:
            return None
        return value

    header_user_id = (
        clean_header_value(x_user_id)
        or clean_header_value(request.headers.get("X-User-Id"))
        or clean_header_value(request.headers.get("x-user-id"))
    )

    header_user_name = (
        clean_header_value(x_user_name)
        or clean_header_value(request.headers.get("X-User-Name"))
        or clean_header_value(request.headers.get("x-user-name"))
    )

    if header_user_id or header_user_name:
        return {
            "id": int(header_user_id) if str(header_user_id or "").isdigit() else None,
            "username": header_user_name or "",
            "display_name": header_user_name or "临时用户",
            "role": "sales",
        }

    return {
        "id": None,
        "username": "",
        "display_name": "未登录用户",
        "role": "guest",
    }



def resolve_user_from_db(db: Session, user: Dict[str, Any]) -> Dict[str, Any]:
    """
    用 user_id / username 回查 trade_app_users，解决中文用户名通过 Header 传输乱码的问题。
    前端只要传 token 或 X-User-Id，后端自动补 display_name。
    """
    if not user:
        return {
            "id": None,
            "username": "",
            "display_name": "未登录用户",
            "role": "guest",
        }

    uid = user.get("id")
    username = user.get("username")

    row = None

    if uid:
        try:
            row = db.execute(
                text(
                    """
                    SELECT TOP 1 id, username, display_name, role, status
                    FROM trade_app_users
                    WHERE id = :id
                    
                    """
                ),
                {"id": uid},
            ).mappings().fetchone()
        except Exception:
            row = None

    if not row and username:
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
        except Exception:
            row = None

    if row:
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"] or row["username"],
            "role": row["role"] or "sales",
            "status": row["status"] or "active",
        }

    return user


def table_columns(db: Session, table_name: str) -> set[str]:
    rows = db.execute(
        text(
            """
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_CATALOG = DB_NAME()
              AND TABLE_NAME = :table_name
            """
        ),
        {"table_name": table_name},
    ).fetchall()
    return {str(r[0]) for r in rows}


def table_exists(db: Session, table_name: str) -> bool:
    row = db.execute(
        text(
            """
            SELECT COUNT(*)
            FROM information_schema.TABLES
            WHERE TABLE_CATALOG = DB_NAME()
              AND TABLE_NAME = :table_name
            """
        ),
        {"table_name": table_name},
    ).fetchone()
    return bool(row and int(row[0] or 0) > 0)


def insert_action_log(
    db: Session,
    *,
    user: Dict[str, Any],
    action_type: str,
    action_target: Optional[str] = None,
    target_id: Optional[int] = None,
    customer_id: Optional[int] = None,
    task_id: Optional[int] = None,
    action_result: Optional[str] = None,
    remark: Optional[str] = None,
):
    if not table_exists(db, "trade_user_action_logs"):
        return

    cols = table_columns(db, "trade_user_action_logs")
    data = {
        "user_id": user.get("id"),
        "user_name": user.get("display_name") or user.get("username"),
        "action_type": action_type,
        "action_target": action_target,
        "target_id": target_id,
        "customer_id": customer_id,
        "task_id": task_id,
        "action_result": action_result,
        "remark": remark,
    }
    data = {k: v for k, v in data.items() if k in cols}

    if not data:
        return

    keys = list(data.keys())
    sql = f"""
        INSERT INTO trade_user_action_logs ({", ".join(keys)})
        VALUES ({", ".join(":" + k for k in keys)})
    """
    db.execute(text(sql), data)
