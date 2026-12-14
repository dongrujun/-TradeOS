"""Charge TradeOS SERP pages against the ERP AI wallet (same BillingAi account)."""
from __future__ import annotations

import hashlib
import os
from typing import Any

import httpx

from app.core.config import settings
from app.core.request_context import get_company_code


class DiscoveryBillingError(Exception):
    def __init__(self, message: str, *, code: str = "BILLING_ERROR", status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status
        self.message = message


def _billing_base() -> str:
    base = (
        (os.getenv("TRADEOS_DISCOVERY_BILLING_URL") or "").strip()
        or (settings.ERP_API_BASE or "").strip()
    ).rstrip("/")
    # ERP_API_BASE 常带 /api；计费 path 已含 /api/...
    if base.lower().endswith("/api"):
        base = base[:-4].rstrip("/")
    return base


def _internal_key() -> str:
    return (os.getenv("TRADEOS_DISCOVERY_INTERNAL_KEY") or "").strip()


def billing_configured() -> bool:
    return bool(_billing_base() and _internal_key())


def make_request_key(task_id: int | str, engine: str, page_index: int) -> str:
    """32-hex Guid-N style key (MD5) for ERP Reserve idempotency."""
    raw = f"tradeos-serp|{task_id}|{(engine or '').strip().lower()}|{int(page_index)}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _post(path: str, body: dict[str, Any], timeout: float = 30.0) -> dict[str, Any]:
    import time

    base = _billing_base()
    key = _internal_key()
    if not base or not key:
        raise DiscoveryBillingError(
            "找客户计费未配置（缺少 TRADEOS_DISCOVERY_BILLING_URL / INTERNAL_KEY）",
            code="TRADEOS_DISCOVERY_UNCONFIGURED",
            status=503,
        )
    url = f"{base}{path if path.startswith('/') else '/' + path}"
    # ERP CSRF 白名单以 a.hx268.com 为准；勿用 127.0.0.1 作 Origin（易 403）
    origin = "http://a.hx268.com"
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Internal-Key": key,
        "Origin": origin,
        "Referer": origin + "/",
    }
    last_status = 0
    raw = ""
    data: Any = None
    # IIS 偶发 502：短重试
    for attempt in range(4):
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.post(url, headers=headers, json=body)
        last_status = resp.status_code
        raw = (resp.text or "")[:800]
        try:
            data = resp.json()
        except Exception:
            data = {"message": raw or f"HTTP {resp.status_code}"}
        if resp.status_code in (502, 503, 504) and attempt < 3:
            time.sleep(0.4 * (attempt + 1))
            continue
        break
    if last_status >= 400:
        code = str((data or {}).get("code") or "BILLING_HTTP")
        msg = str((data or {}).get("message") or raw or f"HTTP {last_status}")
        if "非法请求来源" in msg or "非法请求来源" in raw:
            code = "CSRF"
        raise DiscoveryBillingError(msg, code=code, status=last_status)
    return data if isinstance(data, dict) else {"data": data}


def quote_wallet(company_code: str | None = None) -> dict[str, Any]:
    code = (company_code or get_company_code() or "").strip()
    if not code:
        raise DiscoveryBillingError("缺少企业代码，无法查询 AI 余额", code="COMPANY_REQUIRED")
    if not billing_configured():
        return {
            "companyCode": code,
            "billingReady": False,
            "wallet_unreachable": True,
            "availableMinor": None,
            "perCallYuan": None,
            "priceReady": False,
            "priceError": "计费 InternalKey/URL 未配置",
            "currency": "CNY",
        }
    try:
        data = _post("/api/internal/tradeos-discovery/quote", {"companyCode": code})
        return {
            "companyCode": data.get("companyCode") or code,
            "aiEnabled": bool(data.get("aiEnabled")),
            "availableMinor": data.get("availableMinor"),
            "currency": data.get("currency") or "CNY",
            "perCallYuan": data.get("perCallYuan"),
            "priceId": data.get("priceId"),
            "model": data.get("model"),
            "priceReady": bool(data.get("priceReady")),
            "priceError": data.get("priceError"),
            "billingReady": bool(data.get("billingReady")),
            "wallet_unreachable": False,
        }
    except DiscoveryBillingError as exc:
        return {
            "companyCode": code,
            "billingReady": False,
            "wallet_unreachable": True,
            "availableMinor": None,
            "perCallYuan": None,
            "priceReady": False,
            "priceError": exc.message,
            "currency": "CNY",
            "errorCode": exc.code,
        }


def assert_can_search_one_page(company_code: str | None = None) -> dict[str, Any]:
    """Fail fast when wallet cannot cover one SERP page."""
    q = quote_wallet(company_code)
    if q.get("wallet_unreachable"):
        raise DiscoveryBillingError(
            f"无法读取 AI 余额：{q.get('priceError') or 'wallet_unreachable'}",
            code=str(q.get("errorCode") or "WALLET_UNREACHABLE"),
            status=503,
        )
    if not q.get("billingReady"):
        err = q.get("priceError") or "找客户搜索计费未就绪"
        if not q.get("aiEnabled"):
            err = "本企业 AI 功能未开启，无法扣费搜索"
        raise DiscoveryBillingError(err, code="BILLING_NOT_READY", status=409)
    available = q.get("availableMinor")
    per = q.get("perCallYuan")
    try:
        need = int(round(float(per) * 100))
    except Exception:
        need = 1
    try:
        avail = int(available)
    except Exception:
        avail = 0
    if avail < need:
        raise DiscoveryBillingError(
            f"AI余额不足（可用 {avail / 100:.2f} 元，每页搜索约 {float(per):.2f} 元），请充值后再找客户",
            code="AI_BALANCE_INSUFFICIENT",
            status=402,
        )
    return q


def charge_serp_page(
    *,
    task_id: int,
    engine: str,
    page_index: int,
    company_code: str | None = None,
    user_code: str | None = None,
    pages: int = 1,
) -> dict[str, Any]:
    code = (company_code or get_company_code() or "").strip()
    if not code:
        raise DiscoveryBillingError("缺少企业代码，无法扣费", code="COMPANY_REQUIRED")
    request_key = make_request_key(task_id, engine, page_index)
    result = _post(
        "/api/internal/tradeos-discovery/charge",
        {
            "companyCode": code,
            "requestKey": request_key,
            "engine": (engine or "").strip().lower(),
            "pages": max(1, min(20, int(pages or 1))),
            "taskId": int(task_id),
            "userCode": (user_code or "")[:64] or None,
        },
    )
    # Best-effort: refresh enterprise-DB snapshot after charge
    try:
        from app.core.enterprise_db import open_enterprise_session
        from app.services.ai_wallet_snapshot_service import upsert_ai_wallet_snapshot

        bal = result.get("balanceAfterMinor")
        live = quote_wallet(code)
        if bal is not None and live.get("availableMinor") is None:
            live["availableMinor"] = bal
        with open_enterprise_session(code) as edb:
            upsert_ai_wallet_snapshot(edb, live)
    except Exception:
        pass
    return result
