from sqlalchemy import Column, BigInteger, String, DateTime
from sqlalchemy.sql import func
from app.core.database import Base


class DiscoveryTask(Base):
    __tablename__ = "trade_discovery_tasks"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    keyword = Column(String(255), nullable=False)
    country = Column(String(100), nullable=True)
    source_engine = Column(String(50), nullable=True, default="mock")
    status = Column(String(50), nullable=True, default="pending")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )