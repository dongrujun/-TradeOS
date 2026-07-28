from sqlalchemy import Column, BigInteger, String, DateTime, ForeignKey
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.sql import func
from app.core.database import Base


class AIAnalysisLog(Base):
    __tablename__ = "ai_analysis_logs"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    company_profile_id = Column(
        BigInteger,
        ForeignKey("company_profiles.id"),
        nullable=False,
        index=True,
    )
    analysis_type = Column(String(50), nullable=False)
    prompt_version = Column(String(50), nullable=True)
    input_hash = Column(String(64), nullable=True, index=True)
    result_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())