from sqlalchemy import Column, BigInteger, String, DateTime
from sqlalchemy.sql import func
from app.core.database import Base


class SourceTask(Base):
    __tablename__ = "trade_source_tasks"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    task_type = Column(String(50), nullable=False)
    keyword = Column(String(255), nullable=False)
    country = Column(String(100), nullable=True)
    source_engine = Column(String(50), nullable=True)
    status = Column(String(50), nullable=False, default="pending")
    next_run_at = Column(DateTime, nullable=True)
    last_run_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )