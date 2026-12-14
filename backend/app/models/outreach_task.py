"""
[FILE ROLE NOTE] 开发信任务模型
功能: 开发信任务主表 ORM 模型，包含发送状态、审核状态、打开统计、负责人等核心字段。
调用方: 任务中心、发送流程、时间轴
依赖: 被 outreach_task_service 等引用
删除建议: 不能删；任务主数据会断
"""
from sqlalchemy import Column, BigInteger, String, Integer, DateTime, Text
from sqlalchemy.sql import func

from app.core.database import Base


class OutreachTask(Base):
    __tablename__ = "trade_outreach_tasks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    customer_id = Column(BigInteger, nullable=False, index=True)
    mail_account_id = Column(BigInteger, nullable=True, index=True)

    campaign_id = Column(BigInteger, nullable=True, index=True)

    stage = Column(String(50), nullable=False, default="first_touch", index=True)
    task_type = Column(String(50), nullable=False, default="email", index=True)

    priority = Column(Integer, nullable=False, default=3, index=True)

    subject = Column(String(500), nullable=True)
    body = Column(Text, nullable=True)

    review_status = Column(String(50), nullable=False, default="pending", index=True)
    send_status = Column(String(50), nullable=False, default="draft", index=True)
    read_status = Column(String(50), nullable=False, default="unread", index=True)
    reply_status = Column(String(50), nullable=False, default="none", index=True)
    processing_status = Column(String(50), nullable=False, default="pending", index=True)

    scheduled_at = Column(DateTime, nullable=True)
    sent_at = Column(DateTime, nullable=True)

    provider_message_id = Column(String(255), nullable=True, index=True)
    provider_status = Column(String(100), nullable=True)

    open_track_token = Column(String(255), nullable=True, unique=True, index=True)

    open_count = Column(Integer, nullable=False, default=0)
    read_at = Column(DateTime, nullable=True)
    first_opened_at = Column(DateTime, nullable=True)
    last_opened_at = Column(DateTime, nullable=True)

    reply_at = Column(DateTime, nullable=True)
    reply_subject = Column(String(500), nullable=True)
    reply_excerpt = Column(Text, nullable=True)

    error_message = Column(Text, nullable=True)

    assigned_to_user_id = Column(String(64), nullable=True, index=True)
    assigned_to_name = Column(String(100), nullable=True, index=True)
    updated_by = Column(String(100), nullable=True)

    ai_strategy = Column(String(100), nullable=True)
    ai_model = Column(String(100), nullable=True)

    created_at = Column(DateTime, nullable=False, server_default=func.now(), index=True)
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())