# app/modules/mail/sender.py

from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Optional


def _bool_secure(value) -> bool:
    if value in (True, 1, "1", "true", "True", "yes", "on"):
        return True
    return False


def send_plain_email(
    *,
    smtp_host: str,
    smtp_port: int,
    smtp_user: Optional[str],
    smtp_pass: Optional[str],
    secure: bool,
    from_email: str,
    from_name: Optional[str],
    to_email: str,
    subject: str,
    body: str,
    reply_to: Optional[str] = None,
) -> dict:
    if not smtp_host:
        raise ValueError("smtp_host 不能为空")
    if not smtp_port:
        raise ValueError("smtp_port 不能为空")
    if not from_email:
        raise ValueError("from_email 不能为空")
    if not to_email:
        raise ValueError("to_email 不能为空")
    if not subject or not subject.strip():
        raise ValueError("subject 不能为空")
    if not body or not body.strip():
        raise ValueError("body 不能为空")

    secure = _bool_secure(secure)
    login_user = (smtp_user or from_email or "").strip()
    login_pass = (smtp_pass or "").strip()

    if not login_user or not login_pass:
        raise ValueError("SMTP 账号或密码为空，无法发送")

    msg = EmailMessage()
    msg["Subject"] = subject.strip()
    msg["From"] = formataddr((from_name or "", from_email))
    msg["To"] = to_email.strip()
    if reply_to:
        msg["Reply-To"] = reply_to.strip()

    domain = from_email.split("@")[-1] if "@" in from_email else None
    message_id = make_msgid(domain=domain)
    msg["Message-ID"] = message_id
    msg.set_content(body.strip())

    if secure and int(smtp_port) == 465:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(smtp_host, int(smtp_port), context=context, timeout=30) as server:
            server.login(login_user, login_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, int(smtp_port), timeout=30) as server:
            server.ehlo()
            if secure:
                context = ssl.create_default_context()
                server.starttls(context=context)
                server.ehlo()
            server.login(login_user, login_pass)
            server.send_message(msg)

    return {
        "provider_message_id": message_id.strip("<>"),
        "provider_status": "sent",
    }