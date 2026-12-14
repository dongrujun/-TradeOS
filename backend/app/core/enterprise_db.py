"""Resolve per-company enterprise DB via platform Svs_MoreDataSource (ERP 同口径)."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.logger import logger

_lock = threading.RLock()
# company_code -> (engine, sessionmaker, expires_at, db_name)
_cache: Dict[str, Tuple[Engine, Any, float, str]] = {}
_platform_engine: Optional[Engine] = None
_schema_ready: set[str] = set()


@dataclass(frozen=True)
class EnterpriseMapping:
    company_code: str
    host: str
    port: str
    db_name: str
    db_type: str
    db_user: str
    db_pwd: str


def enterprise_mode_enabled() -> bool:
    """True when platform main DB is configured for MoreDataSource lookup."""
    if (os_getenv_flag("TRADEOS_ENTERPRISE_DB", "") or "").lower() in ("0", "false", "no", "off"):
        return False
    return bool(settings.PLATFORM_DATABASE_URL or settings.platform_mssql_configured())


def os_getenv_flag(name: str, default: str = "") -> str:
    import os

    return os.getenv(name, default).strip()


def _platform_engine_get() -> Engine:
    global _platform_engine
    with _lock:
        if _platform_engine is not None:
            return _platform_engine
        url = settings.build_platform_mssql_url()
        if not url:
            raise RuntimeError("未配置平台主库（TRADEOS_PLATFORM_* / ConnectionStrings__MainDatabase）")
        _platform_engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_recycle=1800,
            pool_size=2,
            max_overflow=4,
            echo=False,
        )
        return _platform_engine


def lookup_more_data_source(company_code: str) -> EnterpriseMapping:
    code = (company_code or "").strip()
    if not code:
        raise ValueError("company_code 为空")

    eng = _platform_engine_get()
    sql = text(
        """
        SELECT CusCode, IpAddress, IpPort, DBName, DBType, DBUser, DBPwd
        FROM Svs_MoreDataSource
        WHERE CusCode = :code
        """
    )
    with eng.connect() as conn:
        rows = conn.execute(sql, {"code": code}).mappings().fetchall()
    if not rows:
        raise LookupError(f"企业代码不存在于 Svs_MoreDataSource: {code}")
    if len(rows) > 1:
        raise LookupError(f"Svs_MoreDataSource 企业代码重复: {code} ({len(rows)} 行)")
    r = rows[0]
    host = str(r.get("IpAddress") or "").strip()
    port = str(r.get("IpPort") or "").strip() or "1433"
    db_name = str(r.get("DBName") or "").strip()
    db_type = str(r.get("DBType") or "MSSQL").strip().upper() or "MSSQL"
    db_user = str(r.get("DBUser") or "").strip()
    db_pwd = str(r.get("DBPwd") or "")
    if not host or not db_name or not db_user:
        raise LookupError(f"企业 {code} 映射字段不完整（IpAddress/DBName/DBUser）")
    return EnterpriseMapping(
        company_code=code,
        host=host,
        port=port,
        db_name=db_name,
        db_type=db_type,
        db_user=db_user,
        db_pwd=db_pwd,
    )


def _mssql_url_from_mapping(m: EnterpriseMapping) -> str:
    server = f"{m.host},{m.port}" if m.port and m.port != "1433" else m.host
    parts = [
        f"DRIVER={{{settings.ODBC_DRIVER}}}",
        f"SERVER={server}",
        f"DATABASE={m.db_name}",
        f"UID={m.db_user}",
        f"PWD={m.db_pwd}",
        "TrustServerCertificate=yes",
        "MARS_Connection=yes",
    ]
    return "mssql+pyodbc:///?odbc_connect=" + quote_plus(";".join(parts))


def _build_enterprise_url(m: EnterpriseMapping) -> str:
    if m.db_type in ("POSTGRESQL", "POSTGRES"):
        user = quote_plus(m.db_user)
        pwd = quote_plus(m.db_pwd)
        return f"postgresql+psycopg2://{user}:{pwd}@{m.host}:{m.port}/{m.db_name}"
    return _mssql_url_from_mapping(m)


def invalidate_enterprise_cache(company_code: Optional[str] = None) -> None:
    with _lock:
        if company_code:
            key = company_code.strip()
            item = _cache.pop(key, None)
            _schema_ready.discard(key)
            if item:
                try:
                    item[0].dispose()
                except Exception:
                    pass
            return
        for key, item in list(_cache.items()):
            try:
                item[0].dispose()
            except Exception:
                pass
        _cache.clear()
        _schema_ready.clear()


def get_enterprise_engine(company_code: str) -> Engine:
    code = (company_code or "").strip()
    if not code:
        raise ValueError("company_code 为空")
    ttl = float(os_getenv_flag("TRADEOS_ENTERPRISE_ENGINE_TTL", "1800") or "1800")
    now = time.time()
    with _lock:
        hit = _cache.get(code)
        if hit and hit[2] > now:
            return hit[0]

    mapping = lookup_more_data_source(code)
    url = _build_enterprise_url(mapping)
    eng = create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=3,
        max_overflow=6,
        echo=False,
    )
    sm = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    with _lock:
        old = _cache.get(code)
        _cache[code] = (eng, sm, now + ttl, mapping.db_name)
        if old and old[0] is not eng:
            try:
                old[0].dispose()
            except Exception:
                pass
    logger.info(
        "enterprise engine ready company=%s db=%s host=%s",
        code,
        mapping.db_name,
        mapping.host,
    )
    return eng


def get_enterprise_sessionmaker(company_code: str):
    get_enterprise_engine(company_code)
    with _lock:
        return _cache[company_code.strip()][1]


def ensure_trade_schema(company_code: str) -> None:
    """Create trade_* tables on enterprise DB if missing (idempotent)."""
    code = (company_code or "").strip()
    if not code:
        return
    with _lock:
        if code in _schema_ready:
            return
    eng = get_enterprise_engine(code)
    from app.core.database import Base
    import app.models  # noqa: F401 — register mappers

    Base.metadata.create_all(bind=eng)
    # trade_app_users may be raw SQL only — ensure via DDL
    from app.core.tables import APP_USERS

    ddl = f"""
    IF OBJECT_ID(N'dbo.{APP_USERS}', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.{APP_USERS} (
            id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
            username NVARCHAR(120) NOT NULL,
            display_name NVARCHAR(120) NULL,
            password_hash NVARCHAR(255) NOT NULL,
            role NVARCHAR(50) NOT NULL CONSTRAINT DF_{APP_USERS}_role DEFAULT N'sales',
            status NVARCHAR(50) NOT NULL CONSTRAINT DF_{APP_USERS}_status DEFAULT N'active',
            created_at DATETIME2 NOT NULL CONSTRAINT DF_{APP_USERS}_created DEFAULT SYSUTCDATETIME(),
            updated_at DATETIME2 NULL
        );
        CREATE UNIQUE INDEX UX_{APP_USERS}_username ON dbo.{APP_USERS}(username);
    END
    """
    try:
        with eng.begin() as conn:
            conn.execute(text(ddl))
    except Exception as exc:
        logger.warning("ensure trade_app_users failed company=%s: %s", code, exc)
    with _lock:
        _schema_ready.add(code)


def open_enterprise_session(company_code: str) -> Session:
    ensure_trade_schema(company_code)
    sm = get_enterprise_sessionmaker(company_code)
    return sm()


def resolve_request_company() -> str:
    """Company for current request: context → TRADEOS_DEV_COMPANY."""
    from app.core.request_context import get_company_code

    company = (get_company_code() or "").strip()
    if company:
        return company
    return (os_getenv_flag("TRADEOS_DEV_COMPANY", "") or "").strip()
