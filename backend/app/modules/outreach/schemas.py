# app/modules/outreach/schemas.py

from typing import List, Optional

from pydantic import BaseModel, Field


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


class PlannerRunRequest(BaseModel):
    customer_id: int
    mail_account_id: Optional[int] = None
    campaign_id: Optional[int] = None
    stage: str = Field(default="first_touch")
    task_type: str = Field(default="email")
    priority: int = Field(default=3, ge=1, le=5)
    force_regenerate: bool = False
    preferred_identity_key: Optional[str] = None


class BatchPlannerRunRequest(BaseModel):
    customer_ids: List[int]
    mail_account_id: Optional[int] = None
    campaign_id: Optional[int] = None
    stage: str = Field(default="first_touch")
    task_type: str = Field(default="email")
    priority: int = Field(default=3, ge=1, le=5)
    force_regenerate: bool = False
    preferred_identity_key: Optional[str] = None