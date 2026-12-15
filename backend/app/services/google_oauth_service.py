from __future__ import annotations

import base64
import html
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


class GoogleOAuthService:
    @staticmethod
    def build_auth_url(state: Optional[str] = None) -> str:
        client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()

        if not client_id or not redirect_uri:
            return ""

        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "access_type": "offline",
            "prompt": "consent",
            "scope": "openid email profile https://www.googleapis.com/auth/gmail.send",
        }

        if state:
            params["state"] = state

        return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"

    @staticmethod
    async def exchange_code_for_token(code: str) -> Dict[str, Any]:
        client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
        redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "").strip()

        if not client_id or not client_secret or not redirect_uri:
            raise ValueError("Google OAuth 环境变量未配置完整")

        payload = {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(GOOGLE_TOKEN_URL, data=payload)
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def refresh_access_token(refresh_token: str) -> Dict[str, Any]:
        client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()

        if not client_id or not client_secret:
            raise ValueError("Google OAuth 环境变量未配置完整")

        payload = {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(GOOGLE_TOKEN_URL, data=payload)
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    async def fetch_userinfo(access_token: str) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {access_token}"
        }

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(GOOGLE_USERINFO_URL, headers=headers)
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    def _text_to_html(body: str) -> str:
        safe_body = html.escape((body or "").strip())
        if not safe_body:
            return "<p></p>"

        paragraphs = safe_body.split("\n\n")
        html_parts = []

        for paragraph in paragraphs:
            paragraph = paragraph.replace("\n", "<br>")
            html_parts.append(
                f'<p style="margin:0 0 14px 0; line-height:1.8; color:#111827; font-size:14px;">{paragraph}</p>'
            )

        return "".join(html_parts)

    @staticmethod
    def build_tracking_html_body(body: str, tracking_pixel_url: str) -> str:
        content_html = GoogleOAuthService._text_to_html(body)
        pixel_html = (
            f'<img src="{html.escape(tracking_pixel_url, quote=True)}" '
            f'width="1" height="1" '
            f'style="display:block;width:1px;height:1px;border:0;opacity:0;" alt="" />'
        )

        return f"""
<!DOCTYPE html>
<html lang="zh-CN">
  <body style="margin:0;padding:24px;background:#ffffff;font-family:Arial,'PingFang SC','Microsoft YaHei',sans-serif;">
    <div style="max-width:680px;margin:0 auto;">
      {content_html}
      {pixel_html}
    </div>
  </body>
</html>
""".strip()

    @staticmethod
    async def gmail_send_message(
        *,
        access_token: str,
        from_email: str,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
    ) -> Dict[str, Any]:
        if html_body:
            message = MIMEMultipart("alternative")
            message["to"] = to_email
            message["from"] = from_email
            message["subject"] = subject
            message.attach(MIMEText(body, "plain", "utf-8"))
            message.attach(MIMEText(html_body, "html", "utf-8"))
        else:
            message = MIMEText(body, "plain", "utf-8")
            message["to"] = to_email
            message["from"] = from_email
            message["subject"] = subject

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        payload = {
            "raw": raw
        }

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            return resp.json()

    @staticmethod
    def upsert_mail_account(
        db: Session,
        *,
        email: str,
        refresh_token: str,
        access_token: str,
        expires_in: int,
        account_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        select_sql = text(
            """
            SELECT TOP 1 id
            FROM trade_mail_accounts
            WHERE email = :email
            
            """
        )

        row = db.execute(select_sql, {"email": email}).mappings().first()

        if row:
            update_sql = text(
                """
                UPDATE trade_mail_accounts
                SET
                    account_name = :account_name,
                    status = 'active',
                    auth_type = 'google_oauth',
                    provider = 'gmail',
                    secure = 1,
                    google_refresh_token = :refresh_token,
                    google_access_token = :access_token,
                    google_token_expiry = DATEADD(SECOND, :expires_in, GETDATE()),
                    updated_at = GETDATE()
                WHERE id = :id
                """
            )
            db.execute(
                update_sql,
                {
                    "id": row["id"],
                    "account_name": account_name or email,
                    "refresh_token": refresh_token,
                    "access_token": access_token,
                    "expires_in": int(expires_in or 0),
                },
            )
            db.commit()

            return {
                "id": row["id"],
                "email": email,
                "account_name": account_name or email,
                "status": "active",
            }

        insert_sql = text(
            """
            INSERT INTO trade_mail_accounts (
                account_name,
                email,
                status,
                daily_limit,
                used_today,
                auth_type,
                provider,
                secure,
                google_refresh_token,
                google_access_token,
                google_token_expiry,
                created_at,
                updated_at
            )
            VALUES (
                :account_name,
                :email,
                'active',
                200,
                0,
                'google_oauth',
                'gmail',
                1,
                :refresh_token,
                :access_token,
                DATEADD(SECOND, :expires_in, GETDATE()),
                GETDATE(),
                GETDATE()
            )
            """
        )

        result = db.execute(
            insert_sql,
            {
                "account_name": account_name or email,
                "email": email,
                "refresh_token": refresh_token,
                "access_token": access_token,
                "expires_in": int(expires_in or 0),
            },
        )
        db.commit()

        return {
            "id": result.lastrowid,
            "email": email,
            "account_name": account_name or email,
            "status": "active",
        }