"""
[FILE ROLE NOTE] 邮件事件模型
功能: 记录 generated/opened/replied 等邮件事件，是打开次数与时间轴的核心来源。
调用方: 邮件追踪、任务时间轴、统计
依赖: 依赖 trade_outreach_tasks 关联
删除建议: 不能删；打开时间轴与事件统计会失效
"""
from sqlalchemy import Column, BigInteger, String, DateTime, Text
from sqlalchemy.sql import func

from app.core.database import Base


class EmailEvent(Base):
    __tablename__ = "trade_email_events"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    outreach_task_id = Column(BigInteger, nullable=False, index=True)
    customer_id = Column(BigInteger, nullable=True, index=True)

    event_type = Column(String(50), nullable=False, index=True)
    event_value = Column(String(255), nullable=True)
    event_source = Column(String(100), nullable=True)

    event_time = Column(DateTime, nullable=False, server_default=func.now(), index=True)
    raw_payload = Column(Text, nullable=True)

    created_at = Column(DateTime, nullable=False, server_default=func.now())