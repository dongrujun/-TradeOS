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


def _ensure_discovery_settings_table(eng) -> None:
    """Additive: always safe to re-run (new installs + hot updates)."""
    from app.core.tables import DISCOVERY_SETTINGS

    ddl = f"""
    IF OBJECT_ID(N'dbo.{DISCOVERY_SETTINGS}', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.{DISCOVERY_SETTINGS} (
            id INT NOT NULL CONSTRAINT PK_{DISCOVERY_SETTINGS} PRIMARY KEY,
            primary_engine NVARCHAR(32) NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_primary DEFAULT N'dataforseo',
            fallback_engine NVARCHAR(32) NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_fallback DEFAULT N'brightdata',
            enable_dataforseo INT NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_en_dfs DEFAULT 1,
            enable_brightdata INT NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_en_bd DEFAULT 1,
            max_search_pages INT NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_pages DEFAULT 12,
            max_candidates INT NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_cand DEFAULT 120,
            max_ai_reviews INT NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_ai DEFAULT 60,
            use_ai_review INT NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_use_ai DEFAULT 1,
            billing_enabled INT NOT NULL CONSTRAINT DF_{DISCOVERY_SETTINGS}_bill DEFAULT 1,
            updated_at DATETIME2 NULL,
            updated_by NVARCHAR(120) NULL
        );
        INSERT INTO dbo.{DISCOVERY_SETTINGS}
            (id, primary_engine, fallback_engine, enable_dataforseo, enable_brightdata,
             max_search_pages, max_candidates, max_ai_reviews, use_ai_review, billing_enabled, updated_at)
        VALUES
            (1, N'dataforseo', N'brightdata', 1, 1, 12, 120, 60, 1, 1, SYSUTCDATETIME());
    END
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'billing_enabled') IS NULL
    BEGIN
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD billing_enabled INT NOT NULL
            CONSTRAINT DF_{DISCOVERY_SETTINGS}_bill DEFAULT 1;
    END
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'dataforseo_login_enc') IS NULL
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD dataforseo_login_enc NVARCHAR(MAX) NULL;
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'dataforseo_password_enc') IS NULL
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD dataforseo_password_enc NVARCHAR(MAX) NULL;
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'brightdata_api_token_enc') IS NULL
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD brightdata_api_token_enc NVARCHAR(MAX) NULL;
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'brightdata_zone') IS NULL
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD brightdata_zone NVARCHAR(200) NULL;
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'model_configuration_id') IS NULL
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD model_configuration_id NVARCHAR(100) NULL;
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'include_ecommerce') IS NULL
    BEGIN
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD include_ecommerce INT NOT NULL
            CONSTRAINT DF_{DISCOVERY_SETTINGS}_ecom DEFAULT 0;
    END
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'include_customs') IS NULL
    BEGIN
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD include_customs INT NOT NULL
            CONSTRAINT DF_{DISCOVERY_SETTINGS}_customs DEFAULT 0;
    END
    IF COL_LENGTH(N'dbo.{DISCOVERY_SETTINGS}', N'customs_markets') IS NULL
    BEGIN
        ALTER TABLE dbo.{DISCOVERY_SETTINGS} ADD customs_markets NVARCHAR(120) NULL;
    END
    """
    with eng.begin() as conn:
        conn.execute(text(ddl))


def _ensure_ai_wallet_table(eng) -> None:
    """Enterprise-DB snapshot of ERP AI wallet (for query / 找客户页展示)."""
    from app.core.tables import AI_WALLET

    ddl = f"""
    IF OBJECT_ID(N'dbo.{AI_WALLET}', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.{AI_WALLET} (
            id INT NOT NULL CONSTRAINT PK_{AI_WALLET} PRIMARY KEY,
            available_minor BIGINT NOT NULL CONSTRAINT DF_{AI_WALLET}_avail DEFAULT (0),
            currency NVARCHAR(8) NOT NULL CONSTRAINT DF_{AI_WALLET}_ccy DEFAULT (N'CNY'),
            per_call_yuan DECIMAL(18,6) NULL,
            billing_ready INT NOT NULL CONSTRAINT DF_{AI_WALLET}_ready DEFAULT (0),
            ai_enabled INT NULL,
            price_error NVARCHAR(500) NULL,
            synced_at DATETIME2 NULL,
            source NVARCHAR(40) NULL
        );
        INSERT INTO dbo.{AI_WALLET} (id, available_minor, currency, billing_ready, synced_at, source)
        VALUES (1, 0, N'CNY', 0, NULL, N'init');
    END
    """
    with eng.begin() as conn:
        conn.execute(text(ddl))


def ensure_trade_schema(company_code: str) -> None:
    """Create trade_* tables on enterprise DB if missing (idempotent)."""
    code = (company_code or "").strip()
    if not code:
        return
    eng = get_enterprise_engine(code)
    try:
        _ensure_discovery_settings_table(eng)
    except Exception as exc:
        logger.warning("ensure discovery_settings failed company=%s: %s", code, exc)
    try:
        _ensure_ai_wallet_table(eng)
    except Exception as exc:
        logger.warning("ensure ai_wallet failed company=%s: %s", code, exc)

    with _lock:
        if code in _schema_ready:
            return
    from app.core.database import Base
    import app.models  # noqa: F401 — register mappers

    Base.metadata.create_all(bind=eng)
    # trade_app_users / action logs + CRM raw-SQL columns beyond ORM
    from app.core.tables import APP_USERS, USER_ACTION_LOGS, CUSTOMERS, DISCOVERED_WEBSITES

    extra_discovered_cols = [
        ("contact_email", "NVARCHAR(255) NULL"),
        ("contact_phone", "NVARCHAR(80) NULL"),
        ("contact_whatsapp", "NVARCHAR(80) NULL"),
    ]
    for col, typ in extra_discovered_cols:
        try:
            with eng.begin() as conn:
                conn.execute(
                    text(
                        f"""
                        IF COL_LENGTH('dbo.{DISCOVERED_WEBSITES}', '{col}') IS NULL
                        BEGIN
                            ALTER TABLE dbo.{DISCOVERED_WEBSITES} ADD [{col}] {typ};
                        END
                        """
                    )
                )
        except Exception as exc:
            logger.warning("ensure %s.%s failed company=%s: %s", DISCOVERED_WEBSITES, col, code, exc)

    extra_customer_cols = [
        ("contact_name", "NVARCHAR(120) NULL"),
        ("contact_role", "NVARCHAR(120) NULL"),
        ("contact_department", "NVARCHAR(120) NULL"),
        ("discovery_task_id", "BIGINT NULL"),
        ("discovery_task_keyword", "NVARCHAR(255) NULL"),
        ("discovery_task_user_id", "BIGINT NULL"),
        ("discovery_task_user_name", "NVARCHAR(120) NULL"),
        ("assign_status", "NVARCHAR(50) NULL"),
        ("transferable", "INT NULL"),
        ("is_official_site", "INT NULL"),
        ("root_domain", "NVARCHAR(255) NULL"),
        ("source_page_type", "NVARCHAR(80) NULL"),
        ("customs_query_name", "NVARCHAR(255) NULL"),
        ("company_name_raw", "NVARCHAR(255) NULL"),
        ("company_name_normalized", "NVARCHAR(255) NULL"),
        ("company_name_confidence", "FLOAT NULL"),
        ("company_name_guard_status", "NVARCHAR(50) NULL"),
        ("company_name_guard_notes", "NVARCHAR(MAX) NULL"),
        ("website_guard_status", "NVARCHAR(50) NULL"),
        ("last_phone_result", "NVARCHAR(100) NULL"),
        ("last_wechat_result", "NVARCHAR(100) NULL"),
        ("last_action_by_user_id", "BIGINT NULL"),
        ("last_action_by_user_name", "NVARCHAR(120) NULL"),
    ]
    alter_bits = []
    for col, typ in extra_customer_cols:
        alter_bits.append(
            f"""
            IF COL_LENGTH('dbo.{CUSTOMERS}', '{col}') IS NULL
            BEGIN
                ALTER TABLE dbo.{CUSTOMERS} ADD [{col}] {typ};
            END
            """
        )
    alters = "\n".join(alter_bits)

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
    IF OBJECT_ID(N'dbo.{USER_ACTION_LOGS}', N'U') IS NULL
    BEGIN
        CREATE TABLE dbo.{USER_ACTION_LOGS} (
            id BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
            user_id BIGINT NULL,
            user_name NVARCHAR(100) NULL,
            action_type NVARCHAR(80) NOT NULL,
            action_target NVARCHAR(80) NULL,
            target_id BIGINT NULL,
            customer_id BIGINT NULL,
            task_id BIGINT NULL,
            action_result NVARCHAR(100) NULL,
            remark NVARCHAR(MAX) NULL,
            created_at DATETIME2(0) NOT NULL CONSTRAINT DF_{USER_ACTION_LOGS}_created DEFAULT GETDATE()
        );
        CREATE INDEX idx_{USER_ACTION_LOGS}_customer ON dbo.{USER_ACTION_LOGS}(customer_id);
        CREATE INDEX idx_{USER_ACTION_LOGS}_user ON dbo.{USER_ACTION_LOGS}(user_id);
    END
    {alters}
    """
    try:
        with eng.begin() as conn:
            conn.execute(text(ddl))
    except Exception as exc:
        logger.warning("ensure trade schema extras failed company=%s: %s", code, exc)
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
