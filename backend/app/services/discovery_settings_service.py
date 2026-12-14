"""Enterprise discovery search-pipeline settings (no third-party secrets in DB)."""
from __future__ import annotations

import os
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tables import DISCOVERY_SETTINGS

ALLOWED_ENGINES = ("dataforseo", "brightdata")
SETTINGS_ROW_ID = 1

DEFAULTS: dict[str, Any] = {
    "primary_engine": "dataforseo",
    "fallback_engine": "brightdata",
    "enable_dataforseo": True,
    "enable_brightdata": True,
    "max_search_pages": 12,
    "max_candidates": 120,
    "max_ai_reviews": 60,
    "use_ai_review": True,
    "billing_enabled": True,
}


def _clamp_int(value: Any, default: int, lo: int, hi: int) -> int:
    try:
        n = int(value)
    except Exception:
        n = default
    return max(lo, min(hi, n))


def _as_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return int(value) != 0
    s = str(value).strip().lower()
    if s in ("1", "true", "yes", "on"):
        return True
    if s in ("0", "false", "no", "off", ""):
        return False
    return default


def _norm_engine(value: Any, default: str | None = None, allow_empty: bool = False) -> str | None:
    raw = (str(value).strip().lower() if value is not None else "") or ""
    if not raw:
        return None if allow_empty else default
    if raw in ("none", "off", "disabled", "-"):
        return None if allow_empty else default
    if raw not in ALLOWED_ENGINES:
        raise ValueError(f"unsupported engine: {raw}")
    return raw


def platform_key_status() -> dict[str, bool]:
    dfs_login = os.getenv("DATAFORSEO_LOGIN", "").strip()
    dfs_password = os.getenv("DATAFORSEO_PASSWORD", "").strip()
    return {
        "dataforseo_configured": bool(dfs_login and dfs_password),
        "brightdata_configured": bool(
            (settings.BRIGHTDATA_API_KEY or "").strip()
            and (settings.BRIGHTDATA_ZONE or "").strip()
        ),
    }


def _row_to_dict(row: Any) -> dict[str, Any]:
    if row is None:
        return dict(DEFAULTS)
    mapping = row._mapping if hasattr(row, "_mapping") else None
    get = (lambda k: mapping.get(k) if mapping is not None else getattr(row, k, None))
    primary = _norm_engine(get("primary_engine"), DEFAULTS["primary_engine"])
    fallback = _norm_engine(get("fallback_engine"), None, allow_empty=True)
    if fallback == primary:
        fallback = None
    return {
        "primary_engine": primary or DEFAULTS["primary_engine"],
        "fallback_engine": fallback,
        "enable_dataforseo": _as_bool(get("enable_dataforseo"), True),
        "enable_brightdata": _as_bool(get("enable_brightdata"), True),
        "max_search_pages": _clamp_int(get("max_search_pages"), 12, 1, 80),
        "max_candidates": _clamp_int(get("max_candidates"), 120, 20, 500),
        "max_ai_reviews": _clamp_int(get("max_ai_reviews"), 60, 0, 300),
        "use_ai_review": _as_bool(get("use_ai_review"), True),
        "billing_enabled": _as_bool(get("billing_enabled"), True),
        "updated_at": str(get("updated_at") or "") or None,
        "updated_by": (str(get("updated_by") or "").strip() or None),
    }


def ensure_settings_row(db: Session) -> None:
    exists = db.execute(
        text(f"SELECT 1 AS ok FROM dbo.{DISCOVERY_SETTINGS} WHERE id = :id"),
        {"id": SETTINGS_ROW_ID},
    ).first()
    if exists:
        return
    db.execute(
        text(
            f"""
            INSERT INTO dbo.{DISCOVERY_SETTINGS}
                (id, primary_engine, fallback_engine, enable_dataforseo, enable_brightdata,
                 max_search_pages, max_candidates, max_ai_reviews, use_ai_review, billing_enabled, updated_at)
            VALUES
                (:id, :primary_engine, :fallback_engine, :enable_dataforseo, :enable_brightdata,
                 :max_search_pages, :max_candidates, :max_ai_reviews, :use_ai_review, :billing_enabled, SYSUTCDATETIME())
            """
        ),
        {
            "id": SETTINGS_ROW_ID,
            "primary_engine": DEFAULTS["primary_engine"],
            "fallback_engine": DEFAULTS["fallback_engine"],
            "enable_dataforseo": 1,
            "enable_brightdata": 1,
            "max_search_pages": DEFAULTS["max_search_pages"],
            "max_candidates": DEFAULTS["max_candidates"],
            "max_ai_reviews": DEFAULTS["max_ai_reviews"],
            "use_ai_review": 1,
            "billing_enabled": 1,
        },
    )
    db.commit()


def get_discovery_settings(db: Session) -> dict[str, Any]:
    ensure_settings_row(db)
    row = db.execute(
        text(
            f"""
            SELECT primary_engine, fallback_engine, enable_dataforseo, enable_brightdata,
                   max_search_pages, max_candidates, max_ai_reviews, use_ai_review,
                   billing_enabled, updated_at, updated_by
              FROM dbo.{DISCOVERY_SETTINGS}
             WHERE id = :id
            """
        ),
        {"id": SETTINGS_ROW_ID},
    ).first()
    cfg = _row_to_dict(row)
    keys = platform_key_status()
    from app.services.discovery_billing_service import quote_wallet

    wallet = quote_wallet()
    return {
        **cfg,
        "platform_keys": keys,
        "serp_per_call_yuan": wallet.get("perCallYuan"),
        "wallet": {
            "available_minor": wallet.get("availableMinor"),
            "currency": wallet.get("currency") or "CNY",
            "billing_ready": bool(wallet.get("billingReady")),
            "price_ready": bool(wallet.get("priceReady")),
            "price_error": wallet.get("priceError"),
            "wallet_unreachable": bool(wallet.get("wallet_unreachable")),
            "ai_enabled": wallet.get("aiEnabled"),
        },
        "engines": [
            {
                "id": "dataforseo",
                "label": "DataForSEO",
                "enabled": cfg["enable_dataforseo"],
                "key_configured": keys["dataforseo_configured"],
            },
            {
                "id": "brightdata",
                "label": "Bright Data",
                "enabled": cfg["enable_brightdata"],
                "key_configured": keys["brightdata_configured"],
            },
        ],
    }


def update_discovery_settings(
    db: Session,
    payload: dict[str, Any],
    updated_by: str | None = None,
) -> dict[str, Any]:
    ensure_settings_row(db)
    current = get_discovery_settings(db)

    primary = _norm_engine(
        payload.get("primary_engine", current["primary_engine"]),
        DEFAULTS["primary_engine"],
    )
    fallback = _norm_engine(
        payload.get("fallback_engine", current.get("fallback_engine")),
        None,
        allow_empty=True,
    )
    if "fallback_engine" in payload and (
        payload.get("fallback_engine") is None
        or str(payload.get("fallback_engine") or "").strip() == ""
    ):
        fallback = None
    if fallback == primary:
        fallback = None

    enable_dataforseo = _as_bool(
        payload.get("enable_dataforseo", current["enable_dataforseo"]), True
    )
    enable_brightdata = _as_bool(
        payload.get("enable_brightdata", current["enable_brightdata"]), True
    )
    if not enable_dataforseo and not enable_brightdata:
        raise ValueError("至少启用一条搜索链路")

    if primary == "dataforseo" and not enable_dataforseo:
        raise ValueError("主链路 DataForSEO 已关闭，请先启用或更换主链路")
    if primary == "brightdata" and not enable_brightdata:
        raise ValueError("主链路 Bright Data 已关闭，请先启用或更换主链路")
    if fallback == "dataforseo" and not enable_dataforseo:
        fallback = None
    if fallback == "brightdata" and not enable_brightdata:
        fallback = None

    max_search_pages = _clamp_int(
        payload.get("max_search_pages", current["max_search_pages"]), 12, 1, 80
    )
    max_candidates = _clamp_int(
        payload.get("max_candidates", current["max_candidates"]), 120, 20, 500
    )
    max_ai_reviews = _clamp_int(
        payload.get("max_ai_reviews", current["max_ai_reviews"]), 60, 0, 300
    )
    use_ai_review = _as_bool(payload.get("use_ai_review", current["use_ai_review"]), True)
    billing_enabled = _as_bool(
        payload.get("billing_enabled", current.get("billing_enabled", True)), True
    )

    db.execute(
        text(
            f"""
            UPDATE dbo.{DISCOVERY_SETTINGS}
               SET primary_engine = :primary_engine,
                   fallback_engine = :fallback_engine,
                   enable_dataforseo = :enable_dataforseo,
                   enable_brightdata = :enable_brightdata,
                   max_search_pages = :max_search_pages,
                   max_candidates = :max_candidates,
                   max_ai_reviews = :max_ai_reviews,
                   use_ai_review = :use_ai_review,
                   billing_enabled = :billing_enabled,
                   updated_at = SYSUTCDATETIME(),
                   updated_by = :updated_by
             WHERE id = :id
            """
        ),
        {
            "id": SETTINGS_ROW_ID,
            "primary_engine": primary,
            "fallback_engine": fallback,
            "enable_dataforseo": 1 if enable_dataforseo else 0,
            "enable_brightdata": 1 if enable_brightdata else 0,
            "max_search_pages": max_search_pages,
            "max_candidates": max_candidates,
            "max_ai_reviews": max_ai_reviews,
            "use_ai_review": 1 if use_ai_review else 0,
            "billing_enabled": 1 if billing_enabled else 0,
            "updated_by": (updated_by or "")[:120] or None,
        },
    )
    db.commit()
    return get_discovery_settings(db)


def resolve_engine_chain(cfg: dict[str, Any] | None = None) -> list[str]:
    """Return ordered engines that are enabled in enterprise config (keys checked later)."""
    cfg = cfg or dict(DEFAULTS)
    keys = platform_key_status()
    enable = {
        "dataforseo": bool(cfg.get("enable_dataforseo", True)),
        "brightdata": bool(cfg.get("enable_brightdata", True)),
    }
    chain: list[str] = []
    primary = _norm_engine(cfg.get("primary_engine"), DEFAULTS["primary_engine"])
    fallback = _norm_engine(cfg.get("fallback_engine"), None, allow_empty=True)
    for eng in (primary, fallback):
        if not eng or eng in chain:
            continue
        if not enable.get(eng):
            continue
        chain.append(eng)
    # If primary disabled, still try any remaining enabled engines
    if not chain:
        for eng in ALLOWED_ENGINES:
            if enable.get(eng):
                chain.append(eng)
    # Annotate which lack keys (caller may still want to try and surface error)
    return chain


def engine_has_platform_key(engine: str) -> bool:
    keys = platform_key_status()
    if engine == "dataforseo":
        return keys["dataforseo_configured"]
    if engine == "brightdata":
        return keys["brightdata_configured"]
    return False


def merge_requirements_with_settings(
    requirements: dict[str, Any] | None,
    cfg: dict[str, Any] | None,
) -> dict[str, Any]:
    req = dict(requirements or {})
    cfg = cfg or dict(DEFAULTS)
    # Enterprise budget overrides defaults when requirements omit / use soft defaults
    if "max_search_pages" not in req or req.get("max_search_pages") is None:
        req["max_search_pages"] = cfg.get("max_search_pages", 12)
    if "max_candidates" not in req or req.get("max_candidates") is None:
        req["max_candidates"] = cfg.get("max_candidates", 120)
    if "max_ai_reviews" not in req or req.get("max_ai_reviews") is None:
        req["max_ai_reviews"] = cfg.get("max_ai_reviews", 60)
    if "use_ai_review" not in req:
        req["use_ai_review"] = bool(cfg.get("use_ai_review", True))
    # Prefer enterprise budget as ceiling when both present
    req["max_search_pages"] = min(
        _clamp_int(req.get("max_search_pages"), 12, 1, 80),
        _clamp_int(cfg.get("max_search_pages"), 12, 1, 80),
    )
    req["max_candidates"] = min(
        _clamp_int(req.get("max_candidates"), 120, 20, 500),
        _clamp_int(cfg.get("max_candidates"), 120, 20, 500),
    )
    req["max_ai_reviews"] = min(
        _clamp_int(req.get("max_ai_reviews"), 60, 0, 300),
        _clamp_int(cfg.get("max_ai_reviews"), 60, 0, 300),
    )
    if not cfg.get("use_ai_review", True):
        req["use_ai_review"] = False
    return req
