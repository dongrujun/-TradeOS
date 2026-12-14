"""DB session factory: enterprise独库（按 company）或遗留单库。"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

from app.core.config import settings
from app.core.logger import logger

Base = declarative_base()

# 遗留共享库 engine（迁移期 / 未开企业独库时）
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db():
    """Yield a Session bound to the current enterprise DB (or legacy shared)."""
    from app.core.enterprise_db import (
        enterprise_mode_enabled,
        open_enterprise_session,
        resolve_request_company,
    )

    if enterprise_mode_enabled():
        company = resolve_request_company()
        if not company:
            raise HTTPException(
                status_code=401,
                detail="缺少企业上下文：请从 ERP 嵌入换票登录，或设置 TRADEOS_DEV_COMPANY",
            )
        db = open_enterprise_session(company)
        try:
            yield db
        finally:
            db.close()
        return

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def legacy_db_ping() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("legacy db ping failed: %s", exc)
        return False
