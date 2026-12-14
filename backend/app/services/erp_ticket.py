"""Verify ERP-issued TradeOS bootstrap tickets (HMAC JWT)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict, Optional


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("utf-8"))


def ticket_secret() -> bytes:
    raw = (
        os.getenv("TRADEOS_ERP_TICKET_SECRET")
        or os.getenv("TradeOS__TicketSigningKey")
        or ""
    ).strip()
    if len(raw) < 16:
        # 与 WebERP.API 本机默认一致，便于联调；生产必须显式配置。
        raw = "tradeos-dev-ticket-key-change-me"
    return raw.encode("utf-8")


def verify_erp_ticket(ticket: str) -> Optional[Dict[str, Any]]:
    """Validate HS256 JWT from /api/tradeos/bootstrap. Returns claims or None."""
    if not ticket or ticket.count(".") != 2:
        return None
    header_b64, payload_b64, sig_b64 = ticket.split(".")
    signing_input = f"{header_b64}.{payload_b64}".encode("utf-8")
    expected = hmac.new(ticket_secret(), signing_input, hashlib.sha256).digest()
    try:
        got = _b64url_decode(sig_b64)
    except Exception:
        return None
    if not hmac.compare_digest(expected, got):
        return None
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None
    if str(payload.get("typ") or "") != "tradeos_ticket":
        return None
    exp = int(payload.get("exp") or 0)
    if exp and exp < int(time.time()):
        return None
    company = str(payload.get("company") or "").strip()
    user = str(payload.get("user") or "").strip()
    if not company or not user:
        return None
    return payload
