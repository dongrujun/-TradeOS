from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.google_oauth_service import GoogleOAuthService

router = APIRouter(prefix="/api/google/oauth", tags=["google-oauth"])


def _build_callback_html(
    *,
    success: bool,
    title: str,
    message: str,
    payload: dict,
) -> str:
    payload_json = json.dumps(payload, ensure_ascii=False)

    status_color = "#16a34a" if success else "#dc2626"
    status_bg = "#f0fdf4" if success else "#fef2f2"
    border_color = "#bbf7d0" if success else "#fecaca"

    return f"""
    <html>
      <head>
        <meta charset="utf-8" />
        <title>{title}</title>
        <style>
          body {{
            font-family: Arial, sans-serif;
            background: #f6f8fb;
            padding: 40px;
            color: #0f172a;
          }}
          .card {{
            max-width: 640px;
            margin: 40px auto;
            background: #fff;
            border: 1px solid #e2e8f0;
            border-radius: 20px;
            padding: 28px;
            box-shadow: 0 10px 30px rgba(15,23,42,.08);
          }}
          .badge {{
            display: inline-flex;
            align-items: center;
            min-height: 34px;
            padding: 0 12px;
            border-radius: 999px;
            background: {status_bg};
            color: {status_color};
            border: 1px solid {border_color};
            font-size: 13px;
            font-weight: 700;
            margin-bottom: 14px;
          }}
          h1 {{
            margin: 0 0 12px;
            font-size: 24px;
            line-height: 1.3;
          }}
          p {{
            margin: 8px 0;
            line-height: 1.8;
            color: #334155;
          }}
          .tips {{
            margin-top: 18px;
            padding: 14px 16px;
            border-radius: 14px;
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            color: #475569;
            font-size: 13px;
          }}
          .btn {{
            margin-top: 20px;
            min-width: 160px;
            height: 44px;
            padding: 0 18px;
            border-radius: 14px;
            border: none;
            background: linear-gradient(135deg, #2563eb, #0ea5e9);
            color: #fff;
            font-size: 14px;
            font-weight: 800;
            cursor: pointer;
          }}
        </style>
      </head>
      <body>
        <div class="card">
          <div class="badge">{'授权成功' if success else '授权失败'}</div>
          <h1>{title}</h1>
          <p>{message}</p>
          <div id="tips" class="tips">如果窗口没有自动关闭，请手动关闭并返回首页工作台。</div>
          <button class="btn" onclick="window.close()">关闭窗口</button>
        </div>

        <script>
          (function () {{
            const payload = {payload_json};

            try {{
              if (window.opener && !window.opener.closed) {{
                window.opener.postMessage(payload, window.location.origin);

                const tips = document.getElementById("tips");
                if (tips) {{
                  tips.innerText = payload.success
                    ? "授权成功，结果已同步到首页，窗口即将自动关闭。"
                    : "授权失败，错误信息已同步到首页。";
                }}

                setTimeout(function () {{
                  window.close();
                }}, 1200);
              }}
            }} catch (error) {{
              console.error("postMessage failed:", error);
            }}
          }})();
        </script>
      </body>
    </html>
    """


@router.get("/url")
async def get_google_oauth_url():
    try:
        url = GoogleOAuthService.build_auth_url()
        if not url:
            raise HTTPException(status_code=400, detail="Google OAuth 配置缺失")
        return {
            "success": True,
            "data": {
                "auth_url": url
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取 Google OAuth 链接失败: {str(e)}")


@router.get("/callback")
async def google_oauth_callback(
    code: str = Query(...),
    db: Session = Depends(get_db),
):
    try:
        token_data = await GoogleOAuthService.exchange_code_for_token(code)
        access_token = token_data.get("access_token")
        refresh_token = token_data.get("refresh_token")
        expires_in = token_data.get("expires_in", 0)

        if not access_token:
            raise ValueError("Google access_token 获取失败")

        if not refresh_token:
            raise ValueError("Google refresh_token 获取失败，请确认 prompt=consent 且 access_type=offline")

        userinfo = await GoogleOAuthService.fetch_userinfo(access_token)
        email = (userinfo.get("email") or "").strip()

        if not email:
            raise ValueError("无法获取 Google 邮箱地址")

        account = GoogleOAuthService.upsert_mail_account(
            db,
            email=email,
            refresh_token=refresh_token,
            access_token=access_token,
            expires_in=expires_in,
            account_name=email,
        )

        return HTMLResponse(
            _build_callback_html(
                success=True,
                title="Gmail 授权成功",
                message=f"邮箱 {account['email']} 已成功接入系统，现在可以返回首页直接发信。",
                payload={
                    "type": "google-oauth-success",
                    "success": True,
                    "email": account["email"],
                    "account_id": account["id"],
                    "status": account["status"],
                },
            )
        )
    except Exception as e:
        return HTMLResponse(
            _build_callback_html(
                success=False,
                title="Gmail 授权失败",
                message=f"错误信息：{str(e)}",
                payload={
                    "type": "google-oauth-error",
                    "success": False,
                    "message": str(e),
                },
            ),
            status_code=200,
        )