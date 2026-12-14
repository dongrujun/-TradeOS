from sqlalchemy import Column, BigInteger, String, DateTime, Integer, Boolean, text
from sqlalchemy.sql import func

from app.core.database import Base


class DiscoveryTask(Base):
    __tablename__ = "trade_discovery_tasks"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)

    keyword = Column(String(255), nullable=False)
    country = Column(String(100), nullable=True)
    source_engine = Column(String(50), nullable=True, default="mock")

    status = Column(
        String(50),
        nullable=False,
        default="queued",
        server_default=text("'queued'")
    )

    current_step = Column(String(50), nullable=True)

    progress_percent = Column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0")
    )

    latest_message = Column(String(255), nullable=True)

    total_found = Column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0")
    )

    total_parsed = Column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0")
    )

    total_built = Column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0")
    )

    error_message = Column(String(500), nullable=True)

    is_archived = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0")
    )

    # 旧字段，先保留，避免历史逻辑报错
    start_index = Column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0")
    )

    created_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )