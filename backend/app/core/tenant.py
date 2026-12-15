"""Tenant (ERP company) scoping helpers."""
from __future__ import annotations

from sqlalchemy.orm import Query

from app.core.logger import logger
from app.core.request_context import get_company_code


def current_tenant_company() -> str:
    return (get_company_code() or "").strip()


def ensure_tenant_columns() -> None:
    """Legacy shared-DB helper. Enterprise mode uses ensure_trade_schema per company."""
    from app.core.enterprise_db import enterprise_mode_enabled

    if enterprise_mode_enabled():
        return
    from sqlalchemy import text
    from app.core.database import engine

    ddl = """
    IF OBJECT_ID(N'dbo.trade_customers', N'U') IS NULL
    BEGIN
        RETURN;
    END
    IF COL_LENGTH('dbo.trade_customers', 'tenant_company_code') IS NULL
    BEGIN
        ALTER TABLE dbo.trade_customers ADD tenant_company_code NVARCHAR(64) NULL;
    END
    IF NOT EXISTS (
        SELECT 1 FROM sys.indexes
        WHERE name = N'idx_trade_customers_tenant_company'
          AND object_id = OBJECT_ID(N'dbo.trade_customers')
    )
    BEGIN
        CREATE INDEX idx_trade_customers_tenant_company ON dbo.trade_customers (tenant_company_code);
    END
    """
    try:
        with engine.begin() as conn:
            conn.execute(text(ddl))
    except Exception as exc:
        logger.warning("ensure_tenant_columns skipped/failed: %s", exc)


def apply_tenant_filter_orm(query: Query, column) -> Query:
    """In shared-DB era filter by company; enterprise独库 naturally isolates — still stamp/filter safely."""
    from app.core.enterprise_db import enterprise_mode_enabled

    if enterprise_mode_enabled():
        return query
    company = current_tenant_company()
    if not company:
        return query
    return query.filter((column == company) | (column.is_(None)) | (column == ""))


def tenant_sql_clause(alias: str = "c") -> tuple[str, dict]:
    from app.core.enterprise_db import enterprise_mode_enabled

    if enterprise_mode_enabled():
        return "1=1", {}
    company = current_tenant_company()
    if not company:
        return "1=1", {}
    return (
        f"(COALESCE({alias}.tenant_company_code, '') = '' OR {alias}.tenant_company_code = :tenant_company_code)",
        {"tenant_company_code": company},
    )


def stamp_tenant_fields(payload: dict) -> dict:
    company = current_tenant_company()
    if company and "tenant_company_code" not in payload:
        payload = dict(payload)
        payload["tenant_company_code"] = company
    return payload
