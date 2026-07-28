from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class MailAccountItem(BaseModel):
    id: int
    account_name: str
    email: str
    status: str
    daily_limit: int = 0
    used_today: int = 0


class MailAccountListResponse(BaseModel):
    success: bool = True
    data: List[MailAccountItem]


class OutreachTaskItem(BaseModel):
    id: int
    customer_id: Optional[int] = None
    company_name: str = ""
    contact_name: str = ""
    email: str = ""
    scene_key: str = ""
    mail_account_id: Optional[int] = None
    mail_account_name: Optional[str] = ""
    mail_account_email: Optional[str] = ""
    subject: Optional[str] = ""
    body: Optional[str] = ""
    review_status: Optional[str] = "pending"
    send_status: Optional[str] = "draft"
    reply_status: Optional[str] = "none"
    open_count: Optional[int] = 0
    open_level: Optional[int] = 0
    first_opened_at: Optional[str] = ""
    last_opened_at: Optional[str] = ""
    call_count: Optional[int] = 0
    wechat_count: Optional[int] = 0
    owner_name: Optional[str] = ""
    owner_id: Optional[str] = ""
    last_called_at: Optional[str] = ""
    last_wechat_at: Optional[str] = ""
    updated_at: Optional[str] = ""
    error_message: Optional[str] = None


class OutreachTaskListData(BaseModel):
    items: List[OutreachTaskItem]
    total: int
    page: int
    page_size: int


class OutreachTaskListResponse(BaseModel):
    success: bool = True
    data: OutreachTaskListData


class OutreachTaskUpdateRequest(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None
    mail_account_id: Optional[int] = None
    review_status: Optional[str] = None


class OutreachTaskUpdateResponse(BaseModel):
    success: bool = True
    message: str = "任务更新成功"
    data: OutreachTaskItem


class OutreachTaskSendResponse(BaseModel):
    success: bool = True
    message: str = "任务发送成功"
    data: OutreachTaskItem


class OutreachTaskDeleteData(BaseModel):
    deleted_task_id: Optional[int] = None
    deleted_task_ids: List[int] = Field(default_factory=list)
    deleted_count: int = 0


class OutreachTaskDeleteResponse(BaseModel):
    success: bool = True
    message: str = "任务删除成功"
    data: OutreachTaskDeleteData


class OutreachTaskBatchDeleteRequest(BaseModel):
    task_ids: List[int] = Field(default_factory=list)


class OutreachTaskBatchGenerateRequest(BaseModel):
    scene_key: str = Field(default="first_touch")
    customer_source: str = Field(default="current_scene_customers")
    mail_account_id: Optional[int]
    limit: int = Field(default=10, ge=1, le=200)
    force_regenerate: bool = False
    preferred_identity_key: Optional[str] = None
    remark: Optional[str] = None


class OutreachTaskBatchGenerateData(BaseModel):
    selected_customer_ids: List[int] = Field(default_factory=list)
    total: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0
    results: List[Dict[str, Any]] = Field(default_factory=list)


class OutreachTaskBatchGenerateResponse(BaseModel):
    success: bool = True
    message: str = "批量开发信草稿生成完成"
    data: OutreachTaskBatchGenerateData
