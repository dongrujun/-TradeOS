"""[FILE ROLE NOTE] 外贸 ERP（WebERP）只读对接客户端

功能: 调 ERP 已有接口取客户主数据，写进本系统缓存表，供 TradeOS 页面读取。
      只读，不向 ERP 写任何数据，也不新增/修改 ERP 的接口。
调用方: app/routers/erp_sync_router.py
依赖: 设置项 ERP_API_BASE / ERP_COMPANY_CODE / ERP_USERNAME / ERP_PASSWORD（见 .env）
删除建议: 删掉后只影响“ERP 客户同步”，本系统自身的客户池不受影响。

ERP 侧用到的两个现成接口（不改它们）：
  POST {base}/Account/login    {CompanyCode, UserCode, Password}  -> Data.token
  POST {base}/Public/query     {TableName, WhereClause, OrderByClause, PageIndex, PageSize, AuthId}
      返回 {Data: [...], message: {TotalCount, TotalPages}}
      说明：AuthId 留空即不做表级权限校验；用 admin 或系统管理员账号同样直通。
"""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

import requests

from app.core.config import settings
from app.core.logger import logger

# 客户主数据表（外贸库）：f_cus_no 客户代码，f_cus_dsp 客户名称
ERP_CUSTOMER_TABLE = "rp_cusmas"

_token_lock = threading.Lock()
_token_cache: Dict[str, Any] = {"token": "", "expires_at": 0.0}


class ErpNotConfigured(RuntimeError):
    """缺少 ERP 连接配置。"""


class ErpRequestError(RuntimeError):
    """ERP 接口调用失败。"""


def is_configured() -> bool:
    if (settings.ERP_TOKEN or "").strip():
        return True
    return bool(
        (settings.ERP_API_BASE or "").strip()
        and (settings.ERP_COMPANY_CODE or "").strip()
        and (settings.ERP_USERNAME or "").strip()
        and (settings.ERP_PASSWORD or "").strip()
    )


def describe_config() -> Dict[str, Any]:
    return {
        "configured": is_configured(),
        "api_base": (settings.ERP_API_BASE or "").strip(),
        "company_code": (settings.ERP_COMPANY_CODE or "").strip(),
        "user": (settings.ERP_USERNAME or "").strip(),
        "password_set": bool((settings.ERP_PASSWORD or "").strip()),
        "static_token_set": bool((settings.ERP_TOKEN or "").strip()),
        "origin_header": (settings.ERP_ORIGIN or "").strip(),
        "customer_table": ERP_CUSTOMER_TABLE,
    }


def _base_url() -> str:
    base = (settings.ERP_API_BASE or "").strip().rstrip("/")
    if not base:
        raise ErpNotConfigured("未配置 ERP_API_BASE，例如 http://localhost:5000/api")
    return base


def _headers(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """统一请求头。

    ERP 的 CSRF 中间件对非 GET 请求校验 Origin/Referer：不在白名单里直接 403
    「非法请求来源」，而且响应体为空，从错误信息上完全看不出是来源校验。
    这里固定带上配置里的白名单来源（默认 http://127.0.0.1）。
    """
    headers: Dict[str, str] = {"Accept": "application/json"}
    origin = (settings.ERP_ORIGIN or "").strip()
    if origin:
        headers["Origin"] = origin
        headers["Referer"] = origin.rstrip("/") + "/"
    if extra:
        headers.update(extra)
    return headers


def get_token(force: bool = False) -> str:
    """取 ERP 访问令牌。优先用静态 ERP_TOKEN，否则用账号密码登录并缓存。"""
    static = (settings.ERP_TOKEN or "").strip()
    if static:
        return static

    if not is_configured():
        raise ErpNotConfigured(
            "未配置 ERP 对接参数：需要 ERP_API_BASE + ERP_COMPANY_CODE + ERP_USERNAME + ERP_PASSWORD，"
            "或直接提供 ERP_TOKEN"
        )

    now = time.time()
    with _token_lock:
        if not force and _token_cache["token"] and _token_cache["expires_at"] > now:
            return _token_cache["token"]

        url = f"{_base_url()}/Account/login"
        payload = {
            "CompanyCode": settings.ERP_COMPANY_CODE.strip(),
            "UserCode": settings.ERP_USERNAME.strip(),
            "Password": settings.ERP_PASSWORD,
        }
        try:
            resp = requests.post(url, json=payload, timeout=settings.ERP_TIMEOUT, headers=_headers())
        except requests.RequestException as exc:
            raise ErpRequestError(f"连接 ERP 登录接口失败: {exc}") from exc

        if resp.status_code != 200:
            raise ErpRequestError(f"ERP 登录失败 HTTP {resp.status_code}: {resp.text[:300]}")

        data = resp.json() or {}
        body = data.get("data") or data.get("Data") or {}
        token = (
            body.get("token")
            or body.get("Token")
            or data.get("token")
            or data.get("Token")
            or ""
        )
        if not token:
            raise ErpRequestError(f"ERP 登录返回里没有 token: {str(data)[:300]}")

        # 令牌有效期未知，保守缓存 20 分钟；401 时再强制刷新一次
        _token_cache["token"] = token
        _token_cache["expires_at"] = now + 20 * 60
        logger.info("ERP 登录成功: company=%s user=%s", settings.ERP_COMPANY_CODE, settings.ERP_USERNAME)
        return token


def query_table(
    table: str,
    where: str = "1=1",
    order_by: str = "nAutoID DESC",
    page_index: int = 1,
    page_size: int = 200,
    auth_id: str = "",
    _retry_on_401: bool = True,
) -> Dict[str, Any]:
    """通用表查询，对应 ERP 的 POST /Public/query。"""
    url = f"{_base_url()}/Public/query"
    payload = {
        "TableName": table,
        "WhereClause": where or "1=1",
        "OrderByClause": order_by or "",
        "PageIndex": max(1, page_index),
        "PageSize": max(1, min(page_size, 2000)),
        "AuthId": auth_id or "",
    }
    headers = _headers({"Authorization": f"Bearer {get_token()}"})
    try:
        resp = requests.post(url, json=payload, timeout=settings.ERP_TIMEOUT, headers=headers)
    except requests.RequestException as exc:
        raise ErpRequestError(f"调用 ERP 查询接口失败: {exc}") from exc

    if resp.status_code == 401 and _retry_on_401 and not (settings.ERP_TOKEN or "").strip():
        get_token(force=True)
        return query_table(table, where, order_by, page_index, page_size, auth_id, False)

    if resp.status_code != 200:
        raise ErpRequestError(f"ERP 查询失败 HTTP {resp.status_code}: {resp.text[:300]}")

    data = resp.json() or {}
    rows = data.get("Data")
    if rows is None:
        rows = data.get("data")
    if rows is None:
        rows = []
    message = data.get("message") or data.get("Message") or {}
    return {
        "rows": rows if isinstance(rows, list) else [],
        "total": _as_int(
            message.get("TotalCount", message.get("totalCount")) if isinstance(message, dict) else None
        ),
        "raw_message": message,
    }


def fetch_customers(
    page_size: int = 500,
    max_pages: int = 20,
    where: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """分页拉取 ERP 客户主数据，返回扁平字典列表。"""
    rows: List[Dict[str, Any]] = []
    clause = where if where is not None else "1=1"
    for page in range(1, max_pages + 1):
        result = query_table(
            ERP_CUSTOMER_TABLE,
            where=clause,
            order_by="f_cus_no",
            page_index=page,
            page_size=page_size,
        )
        batch = result["rows"]
        rows.extend(batch)
        if len(batch) < page_size:
            break
    return rows


def _as_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def normalize_customer(row: Dict[str, Any]) -> Dict[str, Any]:
    """把 ERP 客户行整成缓存表字段。

    列名以 ERP 实际表为准（本机核对 QieXinHX.dbo.rp_cusmas）：
      f_cus_no 客户代码、f_cus_dsp 客户名称、CusName 简称、CountryName 国家、
      f_contactc 联系人、f_phone 电话、f_cellphone 手机、f_fax 传真、f_Email 邮箱、
      f_addric 地址、cLevel 等级、f_saleman 业务员、f_ccy_dsp 币别、bUsed 是否启用。
    不同企业库列可能略有出入，所以每个字段都留了别名兜底；ERP 返回大小写不固定，统一小写取值。
    """
    lower = {str(k).lower(): v for k, v in (row or {}).items()}

    def pick(*names: str) -> Optional[str]:
        for name in names:
            value = lower.get(name.lower())
            if value is None:
                continue
            text = str(value).strip()
            if text:
                return text
        return None

    def pick_int(*names: str) -> Optional[int]:
        for name in names:
            value = lower.get(name.lower())
            if value is None:
                continue
            if isinstance(value, bool):  # ERP 的 bit 列到 JSON 里是 true/false
                return 1 if value else 0
            try:
                return int(float(str(value).strip()))
            except (TypeError, ValueError):
                continue
        return None

    return {
        "erp_cus_no": pick("f_cus_no", "f_cusno", "cus_no", "customerno"),
        "erp_cus_name": pick("f_cus_dsp", "f_cus_name", "cus_name", "customername"),
        "short_name": pick("cusname", "f_cus_sname", "f_short_name", "cshortname"),
        "country": pick("countryname", "f_country", "f_cus_country", "country"),
        "contact_name": pick("f_contactc", "f_link_man", "f_cus_man", "contactname"),
        "phone": pick("f_phone", "f_tel", "f_cus_tel", "phone"),
        "mobile": pick("f_cellphone", "f_mobile", "mobile"),
        "fax": pick("f_fax", "fax"),
        "email": pick("f_email", "email"),
        "address": pick("f_addric", "f_address", "f_cus_add", "address"),
        "level": pick("clevel", "f_level", "level"),
        "saleman": pick("f_saleman", "saleman"),
        "currency": pick("f_ccy_dsp", "f_ccy_no", "currency"),
        "is_used": pick_int("bused", "b_used"),
    }
