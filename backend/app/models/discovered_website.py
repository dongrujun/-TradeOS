from sqlalchemy import Column, BigInteger, String, DateTime, Integer
from sqlalchemy.sql import func
from app.core.database import Base


class DiscoveredWebsite(Base):
    __tablename__ = "trade_discovered_websites"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    task_id = Column(BigInteger, nullable=True, index=True)
    keyword = Column(String(255), nullable=False)
    candidate_url = Column(String(500), nullable=False)
    domain = Column(String(255), nullable=True, index=True)
    title = Column(String(500), nullable=True)
    source_engine = Column(String(50), nullable=True)
    is_platform = Column(Integer, nullable=True, default=0)
    is_selected = Column(Integer, nullable=True, default=0)
    confidence_score = Column(Integer, nullable=True, default=0)
    global_rank = Column(Integer, nullable=True)
    contact_email = Column(String(255), nullable=True)
    contact_phone = Column(String(80), nullable=True)
    contact_whatsapp = Column(String(80), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())