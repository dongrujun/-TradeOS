from sqlalchemy import Column, BigInteger, String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.sql import func
from app.core.database import Base


class ParsedPage(Base):
    __tablename__ = "parsed_pages"

    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    raw_page_id = Column(BigInteger, ForeignKey("raw_pages.id"), nullable=False, index=True)
    page_type = Column(String(50), nullable=True)
    title = Column(String(500), nullable=True)
    meta_description = Column(Text, nullable=True)
    clean_text = Column(Text, nullable=True)
    emails_json = Column(JSON, nullable=True)
    phones_json = Column(JSON, nullable=True)
    socials_json = Column(JSON, nullable=True)
    keyword_hits_json = Column(JSON, nullable=True)
    parsed_at = Column(DateTime, nullable=False, server_default=func.now())
    created_at = Column(DateTime, nullable=False, server_default=func.now())