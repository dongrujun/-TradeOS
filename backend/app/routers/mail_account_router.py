from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.schemas.outreach_task_schema import MailAccountListResponse
from app.services.outreach_task_service import OutreachTaskService

# 如果你的 get_db 不在这个路径，只改这一行
from app.core.database import get_db

router = APIRouter(prefix="/api/mail-accounts", tags=["mail-accounts"])


@router.get("/active", response_model=MailAccountListResponse)
def get_active_mail_accounts(db: Session = Depends(get_db)) -> MailAccountListResponse:
    items = OutreachTaskService.list_active_mail_accounts(db)
    return MailAccountListResponse(success=True, data=items)