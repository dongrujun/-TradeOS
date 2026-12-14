"""Mirror ERP AI wallet into enterprise DB trade_ai_wallet for local visibility."""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.tables import AI_WALLET

logger = logging.getLogger("HX TradeOS")

ROW_ID = 1


def ensure_ai_wallet_row(db: Session) -> None:
    db.execute(
        text(
            f"""
            IF NOT EXISTS (SELECT 1 FROM dbo.{AI_WALLET} WHERE id = :id)
            INSERT INTO dbo.{AI_WALLET} (id, available_minor, currency, billing_ready, source)
            VALUES (:id, 0, N'CNY', 0, N'init')
            """
        ),
        {"id": ROW_ID},
    )
    db.commit()


def upsert_ai_wallet_snapshot(db: Session, wallet: dict[str, Any]) -> dict[str, Any]:
    """Write quote_wallet() result into enterprise DB. Never raises to callers."""
    try:
        ensure_ai_wallet_row(db)
        avail = wallet.get("availableMinor")
        try:
            avail_i = int(avail) if avail is not None else 0
        except Exception:
            avail_i = 0
        per = wallet.get("perCallYuan")
        try:
            per_f = float(per) if per is not None else None
        except Exception:
            per_f = None
        err = wallet.get("priceError")
        err_s = (str(err)[:500] if err else None)
        ai_en = wallet.get("aiEnabled")
        ai_i = None if ai_en is None else (1 if ai_en else 0)
        ready = 1 if wallet.get("billingReady") else 0
        if wallet.get("wallet_unreachable"):
            ready = 0
        db.execute(
            text(
                f"""
                UPDATE dbo.{AI_WALLET}
                   SET available_minor = :avail,
                       currency = :ccy,
                       per_call_yuan = :per,
                       billing_ready = :ready,
                       ai_enabled = :ai,
                       price_error = :err,
                       synced_at = SYSUTCDATETIME(),
                       source = N'erp_quote'
                 WHERE id = :id
                """
            ),
            {
                "id": ROW_ID,
                "avail": avail_i,
                "ccy": str(wallet.get("currency") or "CNY")[:8],
                "per": per_f,
                "ready": ready,
                "ai": ai_i,
                "err": err_s,
            },
        )
        db.commit()
        return read_ai_wallet_snapshot(db)
    except Exception as exc:
        logger.warning("upsert ai_wallet snapshot failed: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return {}


def read_ai_wallet_snapshot(db: Session) -> dict[str, Any]:
    try:
        ensure_ai_wallet_row(db)
        row = db.execute(
            text(
                f"""
                SELECT available_minor, currency, per_call_yuan, billing_ready,
                       ai_enabled, price_error, synced_at, source
                  FROM dbo.{AI_WALLET}
                 WHERE id = :id
                """
            ),
            {"id": ROW_ID},
        ).mappings().first()
        if not row:
            return {}
        synced = row.get("synced_at")
        return {
            "available_minor": int(row["available_minor"] or 0),
            "currency": row.get("currency") or "CNY",
            "per_call_yuan": float(row["per_call_yuan"]) if row.get("per_call_yuan") is not None else None,
            "billing_ready": bool(row.get("billing_ready")),
            "ai_enabled": None if row.get("ai_enabled") is None else bool(row.get("ai_enabled")),
            "price_error": row.get("price_error"),
            "synced_at": synced.isoformat(sep=" ", timespec="seconds") if synced else None,
            "source": row.get("source"),
            "table": AI_WALLET,
        }
    except Exception as exc:
        logger.warning("read ai_wallet snapshot failed: %s", exc)
        return {}
