"""Fetch platform SERP credentials from ERP management DB only (找客户平台配置).

No .env fallback for Login/Password/Token — keys must be filled in ERP admin.
TRADEOS_DISCOVERY_BILLING_URL + TRADEOS_DISCOVERY_INTERNAL_KEY are still required
to reach the ERP internal providers API.
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any

import httpx

from app.core.config import settings

_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {"at": 0.0, "data": None}
_TTL_SEC = 60.0


def _empty(*, source: str = "erp") -> dict[str, Any]:
    return {
        "dataforseo": {
            "configured": False,
            "login": None,
            "password": None,
        },
        "brightdata": {
            "configured": False,
            "apiToken": None,
            "zone": None,
        },
        "importyeti": {
            "configured": False,
            "apiKey": None,
        },
        "volza": {
            "configured": False,
            "apiKey": None,
        },
        "wondev": {
            "configured": False,
            "apiKey": None,
        },
        "modelConfigurationId": None,
        "source": source,
    }


def _billing_base() -> str:
    return (
        (os.getenv("TRADEOS_DISCOVERY_BILLING_URL") or "").strip()
        or (settings.ERP_API_BASE or "").strip()
    ).rstrip("/")


def _internal_key() -> str:
    return (os.getenv("TRADEOS_DISCOVERY_INTERNAL_KEY") or "").strip()


def _fetch_from_erp() -> dict[str, Any] | None:
    base = _billing_base()
    key = _internal_key()
    if not base or not key:
        return None
    url = f"{base}/api/internal/tradeos-discovery/providers"
    # Strip trailing /api from ERP_API_BASE-style values so path is not doubled.
    if base.lower().endswith("/api"):
        url = f"{base[:-4]}/api/internal/tradeos-discovery/providers"
    origin = "http://a.hx268.com"
    try:
        with httpx.Client(timeout=12.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                headers={
                    "Accept": "application/json",
                    "X-Internal-Key": key,
                    "Origin": origin,
                    "Referer": origin + "/",
                },
            )
        if resp.status_code >= 400:
            return None
        data = resp.json()
        if not isinstance(data, dict):
            return None
        dfs = data.get("dataforseo") or {}
        bd = data.get("brightdata") or {}
        iy = data.get("importyeti") or {}
        volza = data.get("volza") or {}
        won = data.get("wondev") or {}
        login = str(dfs.get("login") or "").strip() or None
        password = str(dfs.get("password") or "").strip() or None
        token = str(bd.get("apiToken") or "").strip() or None
        zone = str(bd.get("zone") or "").strip() or None
        iy_key = str(iy.get("apiKey") or "").strip() or None
        volza_key = str(volza.get("apiKey") or "").strip() or None
        won_key = str(won.get("apiKey") or "").strip() or None
        return {
            "dataforseo": {
                "configured": bool(dfs.get("configured") and login and password),
                "login": login,
                "password": password,
            },
            "brightdata": {
                "configured": bool(bd.get("configured") and token and zone),
                "apiToken": token,
                "zone": zone,
            },
            "importyeti": {
                "configured": bool(iy.get("configured") and iy_key),
                "apiKey": iy_key,
            },
            "volza": {
                "configured": bool(volza.get("configured") and volza_key),
                "apiKey": volza_key,
            },
            "wondev": {
                "configured": bool(won.get("configured") and won_key),
                "apiKey": won_key,
            },
            "modelConfigurationId": data.get("modelConfigurationId"),
            "source": "erp",
        }
    except Exception:
        return None


def get_platform_serp_credentials(*, force_refresh: bool = False) -> dict[str, Any]:
    now = time.monotonic()
    with _LOCK:
        if (
            not force_refresh
            and _CACHE["data"] is not None
            and (now - float(_CACHE["at"])) < _TTL_SEC
        ):
            return dict(_CACHE["data"])
        erp = _fetch_from_erp()
        data = dict(erp) if erp is not None else _empty(source="erp_unavailable")
        _CACHE["at"] = now
        _CACHE["data"] = data
        return dict(data)


def invalidate_platform_serp_credentials() -> None:
    with _LOCK:
        _CACHE["at"] = 0.0
        _CACHE["data"] = None


def platform_key_status() -> dict[str, bool]:
    creds = get_platform_serp_credentials()
    return {
        "dataforseo_configured": bool((creds.get("dataforseo") or {}).get("configured")),
        "brightdata_configured": bool((creds.get("brightdata") or {}).get("configured")),
        "importyeti_configured": bool((creds.get("importyeti") or {}).get("configured")),
        "volza_configured": bool((creds.get("volza") or {}).get("configured")),
        "wondev_configured": bool((creds.get("wondev") or {}).get("configured")),
    }


def get_dataforseo_auth() -> tuple[str, str]:
    dfs = (get_platform_serp_credentials().get("dataforseo") or {})
    login = str(dfs.get("login") or "").strip()
    password = str(dfs.get("password") or "").strip()
    if not login or not password:
        raise ValueError("DATAFORSEO Login/Password missing（请在 ERP「找客户平台配置」填写，不再使用 .env）")
    return login, password


def get_brightdata_auth() -> tuple[str, str]:
    bd = (get_platform_serp_credentials().get("brightdata") or {})
    token = str(bd.get("apiToken") or "").strip()
    zone = str(bd.get("zone") or "").strip()
    if not token or not zone:
        raise ValueError("Bright Data Token/Zone missing（请在 ERP「找客户平台配置」填写，不再使用 .env）")
    return token, zone
