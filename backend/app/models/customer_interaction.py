"""
[FILE ROLE NOTE] 客户互动事件模型
功能: 记录电话、微信、人工跟进等客户交互事件，是客户推进时间轴的重要来源。
调用方: 客户抽屉、快捷动作、任务时间轴
依赖: 依赖 trade_customers 关联
删除建议: 不建议删；推进事件会丢失
"""
from sqlalchemy import Column, BigInteger, String, Text, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.core.database import Base


class CustomerInteraction(Base):
    __tablename__ = "trade_customer_interactions"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    customer_id = Column(
        BigInteger,
        ForeignKey("trade_customers.id"),
        nullable=False,
        index=True,
    )
    interaction_type = Column(String(50), nullable=False)
    content = Column(Text, nullable=True)
    direction = Column(String(20), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())