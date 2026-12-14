from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime, JSON
from sqlalchemy.sql import func
from app.core.database import Base


class CompanyProfile(Base):
    __tablename__ = "trade_company_profiles"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    company_name = Column(String(255), nullable=True)
    domain = Column(String(255), unique=True, nullable=False)

    official_site_url = Column(Text, nullable=True)
    source_page_url = Column(Text, nullable=True)
    alibaba_url = Column(Text, nullable=True)

    country = Column(String(100), nullable=True)
    city = Column(String(100), nullable=True)
    province = Column(String(100), nullable=True)
    address_line = Column(String(255), nullable=True)
    postal_code = Column(String(50), nullable=True)

    industry = Column(String(100), nullable=True)
    company_type = Column(String(50), nullable=True)
    company_size = Column(String(100), nullable=True)
    founded_year = Column(String(20), nullable=True)

    contact_email = Column(String(255), nullable=True)
    contact_phone = Column(String(100), nullable=True)
    contact_name = Column(String(255), nullable=True)
    contact_role = Column(String(255), nullable=True)
    contact_department = Column(String(255), nullable=True)

    whatsapp = Column(String(100), nullable=True)
    linkedin_url = Column(Text, nullable=True)

    about_summary = Column(Text, nullable=True)
    ai_summary = Column(Text, nullable=True)

    export_signal_score = Column(Integer, nullable=False, default=0)
    hiring_signal_score = Column(Integer, nullable=False, default=0)
    priority_score = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    main_products = Column(Text, nullable=True)
    product_keywords = Column(JSON, nullable=True)
    main_business = Column(Text, nullable=True)
    oem_odm_supported = Column(String(20), nullable=True)
    pain_points = Column(Text, nullable=True)