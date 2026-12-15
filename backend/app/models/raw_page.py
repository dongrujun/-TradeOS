from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime
from sqlalchemy.sql import func
from app.core.database import Base


class RawPage(Base):
    __tablename__ = "trade_raw_pages"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    url = Column(Text, nullable=False)
    domain = Column(String(255), nullable=False, index=True)
    source_type = Column(String(50), nullable=True)
    status_code = Column(Integer, nullable=True)
    raw_html = Column(Text, nullable=True)
    content_hash = Column(String(64), nullable=True, index=True)
    fetched_at = Column(DateTime, nullable=False, server_default=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())