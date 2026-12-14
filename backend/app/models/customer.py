"""
[FILE ROLE NOTE] 客户模型
功能: 客户主表 ORM 模型。客户池、负责人、标签、联系方式等字段都在这里定义。
调用方: 客户池、客户更新、任务与客户关联
依赖: 被 routers/services 广泛引用
删除建议: 不能删；客户主数据会断
"""
from sqlalchemy import Column, BigInteger, String, Text, Integer, DateTime, JSON
from sqlalchemy.sql import func

from app.core.database import Base


class Customer(Base):
    __tablename__ = "trade_customers"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    company_profile_id = Column(BigInteger, nullable=True, index=True)

    company_name = Column(String(255), nullable=True, index=True)
    company_name_source = Column(String(50), nullable=True)  # Copyright / Metadata / Title / Domain / AI
    company_name_needs_cleanup = Column(Integer, nullable=False, default=0)

    website = Column(String(500), nullable=True)
    domain = Column(String(255), nullable=True, index=True)

    country = Column(String(100), nullable=True, index=True)
    province = Column(String(100), nullable=True, index=True)
    city_name = Column(String(100), nullable=True, index=True)
    address_line = Column(String(255), nullable=True)
    postal_code = Column(String(50), nullable=True)

    industry = Column(String(100), nullable=True, index=True)
    company_type = Column(String(50), nullable=True)

    # 联系人数组
    contacts = Column(JSON, nullable=True)

    # 电话数组
    # [
    #   {
    #     "number": "+86 13812345678",
    #     "label": "Mobile",
    #     "priority": 1,
    #     "is_cellphone": True,
    #     "has_whatsapp": True,
    #     "contact_name": "Zhang",
    #     "is_personal": True
    #   }
    # ]
    phones = Column(JSON, nullable=True)

    # 邮箱数组
    # [
    #   {
    #     "email": "nancy@siplee-spring.com",
    #     "type": "corporate",
    #     "score": 120,
    #     "is_primary": True
    #   }
    # ]
    emails = Column(JSON, nullable=True)

    # 兼容旧字段
    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(100), nullable=True, index=True)

    whatsapp = Column(String(100), nullable=True)
    linkedin_url = Column(String(500), nullable=True)

    source = Column(String(100), nullable=True)
    source_page_url = Column(Text, nullable=True)

    status = Column(String(50), nullable=True, default="new", index=True)
    priority = Column(String(50), nullable=True, default="normal")
    tags = Column(JSON, nullable=True)

    # ERP 嵌入企业隔离：来自换票 companyCode；NULL/空为历史未打标数据
    tenant_company_code = Column(String(64), nullable=True, index=True)

    owner_id = Column(String(64), nullable=True, index=True)
    owner_name = Column(String(100), nullable=True, index=True)
    assigned_at = Column(DateTime, nullable=True)
    assigned_by = Column(String(100), nullable=True)

    pain_points = Column(Text, nullable=True)
    remark = Column(Text, nullable=True)

    last_contacted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    stage = Column(String(50), nullable=True, default="discovered", index=True)
    score = Column(Integer, nullable=True, default=0)

    last_reply_at = Column(DateTime, nullable=True)
    unread_reply_count = Column(Integer, nullable=True, default=0)
    last_interaction_type = Column(String(50), nullable=True)

    main_products = Column(Text, nullable=True)
    ai_summary = Column(Text, nullable=True)

    # workflow 信号
    trigger_deep_scrape = Column(Integer, nullable=False, default=0)