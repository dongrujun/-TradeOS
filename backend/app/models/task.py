from sqlalchemy import Column, Integer, String, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base
from sqlalchemy.sql import func

class Task(Base):
    __tablename__ = "trade_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    keyword = Column(String(255), nullable=False)
    country = Column(String(100), nullable=False)
    status = Column(String(20), default="pending")  # 任务状态（例如，pending, in-progress, completed）
    progress = Column(Integer, default=0)  # 任务进度，0到100
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())

    # 如果需要，可以在这里加入一个关联客户的字段，方便查看
    # trade_customers = relationship("Customer", back_populates="tasks")