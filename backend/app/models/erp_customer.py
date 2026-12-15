"""[FILE ROLE NOTE] ERP 客户缓存模型

功能: 存一份从外贸 ERP（rp_cusmas）只读拉过来的客户快照，按 (企业代码, 客户代码) 唯一。
      客户主数据以 ERP 为准，这里只是缓存，不做业务写入，也不回写 ERP。
调用方: app/routers/erp_sync_router.py
依赖: 无（纯表定义）
删除建议: 删掉后只影响 ERP 客户同步与展示。

注意:
  - 一律用 Unicode/NVARCHAR。ERP 客户名、地址多是中文，用普通 String 在 SQL Server
    上会建成 VARCHAR，中文按库排序规则变成问号。
  - 字段名按 ERP 实际列取（本机核对 QieXinHX.dbo.rp_cusmas）：
    f_cus_no 客户代码 / f_cus_dsp 客户名称 / f_addric 地址 / f_contactc 联系人 /
    f_phone 电话 / f_cellphone 手机 / f_fax 传真 / f_Email 邮箱 / CountryName 国家 /
    cLevel 等级 / f_saleman 业务员 / f_ccy_dsp 币别 / bUsed 是否启用。
"""
from sqlalchemy import BigInteger, Column, DateTime, Unicode, UniqueConstraint
from sqlalchemy.sql import func

from app.core.database import Base


class ErpCustomerCache(Base):
    __tablename__ = "trade_erp_customer_cache"
    __table_args__ = (
        UniqueConstraint("erp_company", "erp_cus_no", name="uq_erp_customer_company_no"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    erp_company = Column(Unicode(64), nullable=False, index=True)   # ERP 企业代码 CusCode
    erp_cus_no = Column(Unicode(64), nullable=False)                # f_cus_no 客户代码
    erp_cus_name = Column(Unicode(255), nullable=True)              # f_cus_dsp 客户名称
    short_name = Column(Unicode(255), nullable=True)                # CusName 简称
    country = Column(Unicode(100), nullable=True)                   # CountryName
    contact_name = Column(Unicode(255), nullable=True)              # f_contactc
    phone = Column(Unicode(100), nullable=True)                     # f_phone
    mobile = Column(Unicode(100), nullable=True)                    # f_cellphone
    fax = Column(Unicode(100), nullable=True)                       # f_fax
    email = Column(Unicode(255), nullable=True)                     # f_Email
    address = Column(Unicode(500), nullable=True)                   # f_addric
    level = Column(Unicode(50), nullable=True)                      # cLevel
    saleman = Column(Unicode(64), nullable=True)                    # f_saleman 业务员代码
    currency = Column(Unicode(50), nullable=True)                   # f_ccy_dsp 结算币别
    is_used = Column(BigInteger, nullable=True)                     # bUsed 1 启用 0 停用
    raw_json = Column(Unicode)  # NVARCHAR(MAX) 原始行，字段映射变了还能追溯
    synced_at = Column(DateTime, nullable=False, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "erp_company": self.erp_company,
            "erp_cus_no": self.erp_cus_no,
            "erp_cus_name": self.erp_cus_name,
            "short_name": self.short_name,
            "country": self.country,
            "contact_name": self.contact_name,
            "phone": self.phone,
            "mobile": self.mobile,
            "fax": self.fax,
            "email": self.email,
            "address": self.address,
            "level": self.level,
            "saleman": self.saleman,
            "currency": self.currency,
            "is_used": self.is_used,
            "synced_at": self.synced_at.isoformat(sep=" ") if self.synced_at else None,
        }
