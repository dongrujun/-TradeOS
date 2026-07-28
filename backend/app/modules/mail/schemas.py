# app/modules/outreach/schemas.py

from pydantic import BaseModel, Field
from typing import Optional, List


class CreateOutreachTaskRequest(BaseModel):
    customer_id: int
    mail_account_id: Optional[int] = None
    campaign_id: Optional[int] = None

    stage: str = Field(default="first_touch")
    task_type: str = Field(default="email")
    priority: int = Field(default=3, ge=1, le=5)

    subject: Optional[str] = None
    body: Optional[str] = None

    ai_strategy: Optional[str] = None
    ai_model: Optional[str] = None

    force_create: bool = False


class BatchCreateOutreachTasksRequest(BaseModel):
    customer_ids: List[int]
    mail_account_id: Optional[int] = None
    campaign_id: Optional[int] = None

    stage: str = Field(default="first_touch")
    task_type: str = Field(default="email")
    priority: int = Field(default=3, ge=1, le=5)

    subject: Optional[str] = None
    body: Optional[str] = None

    ai_strategy: Optional[str] = None
    ai_model: Optional[str] = None

    force_create: bool = False


class UpdateOutreachTaskDraftRequest(BaseModel):
    subject: Optional[str] = None
    body: Optional[str] = None
    priority: Optional[int] = Field(default=None, ge=1, le=5)
    mail_account_id: Optional[int] = None
    ai_strategy: Optional[str] = None
    ai_model: Optional[str] = None


class ReviewOutreachTaskRequest(BaseModel):
    review_status: str
    remark: Optional[str] = None


class PlannerPreviewRequest(BaseModel):
    customer_id: int
    stage: str = Field(default="first_touch")


class PlannerRunRequest(BaseModel):
    customer_id: int
    mail_account_id: Optional[int] = None
    campaign_id: Optional[int] = None
    stage: str = Field(default="first_touch")
    task_type: str = Field(default="email")
    priority: int = Field(default=3, ge=1, le=5)
    force_regenerate: bool = False


class BatchPlannerRunRequest(BaseModel):
    customer_ids: List[int]
    mail_account_id: Optional[int] = None
    campaign_id: Optional[int] = None
    stage: str = Field(default="first_touch")
    task_type: str = Field(default="email")
    priority: int = Field(default=3, ge=1, le=5)
    force_regenerate: bool = False


class QueueOutreachTaskRequest(BaseModel):
    mail_account_id: Optional[int] = None


class BatchQueueOutreachTasksRequest(BaseModel):
    task_ids: List[int]
    mail_account_id: Optional[int] = None


class SendOutreachTaskRequest(BaseModel):
    mail_account_id: Optional[int] = None


class BatchSendOutreachTasksRequest(BaseModel):
    task_ids: List[int]
    mail_account_id: Optional[int] = None