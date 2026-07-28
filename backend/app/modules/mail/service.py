# app/modules/mail/service.py

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.mail_account import MailAccount
from app.modules.mail.sender import send_plain_email


def get_mail_account_or_raise(db: Session, mail_account_id: int) -> MailAccount:
    account = db.query(MailAccount).filter(MailAccount.id == mail_account_id).first()
    if not account:
        raise ValueError(f"发件账号不存在: mail_account_id={mail_account_id}")
    return account


def ensure_mail_account_sendable(account: MailAccount):
    status = (account.status or "").strip().lower()
    if status != "active":
        raise ValueError("发件账号未启用，不能发送")

    daily_limit = int(account.daily_limit or 0)
    used_today = int(account.used_today or 0)

    if daily_limit > 0 and used_today >= daily_limit:
        raise ValueError("发件账号当日发送额度已用尽")


def send_email_by_mail_account(
    db: Session,
    *,
    mail_account_id: int,
    to_email: str,
    subject: str,
    body: str,
    reply_to: str | None = None,
) -> dict:
    account = get_mail_account_or_raise(db, mail_account_id)
    ensure_mail_account_sendable(account)

    result = send_plain_email(
        smtp_host=(account.smtp_host or "").strip(),
        smtp_port=int(account.smtp_port or 0),
        smtp_user=(account.smtp_user or "").strip() or (account.email or "").strip(),
        smtp_pass=(account.smtp_pass or "").strip(),
        secure=bool(account.secure),
        from_email=(account.email or "").strip(),
        from_name=(account.account_name or "").strip() or (account.email or "").strip(),
        to_email=to_email,
        subject=subject,
        body=body,
        reply_to=reply_to,
    )

    account.used_today = int(account.used_today or 0) + 1
    db.flush()

    return {
        "mail_account_id": account.id,
        "provider_message_id": result["provider_message_id"],
        "provider_status": result["provider_status"],
        "from_email": account.email,
        "to_email": to_email,
    }