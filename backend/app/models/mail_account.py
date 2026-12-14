from sqlalchemy import Column, BigInteger, String, Integer, DateTime, Text
from sqlalchemy.sql import func

from app.core.database import Base


class MailAccount(Base):
    __tablename__ = "trade_mail_accounts"

    id = Column(BigInteger, primary_key=True, autoincrement=True)

    account_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False, unique=True, index=True)

    auth_type = Column(String(50), nullable=False, default="smtp")  # smtp / google_oauth

    smtp_host = Column(String(255), nullable=True)
    smtp_port = Column(Integer, nullable=True)
    smtp_user = Column(String(255), nullable=True)
    smtp_pass = Column(String(255), nullable=True)
    secure = Column(Integer, nullable=False, default=1)

    oauth_client_id = Column(Text, nullable=True)
    oauth_client_secret = Column(Text, nullable=True)
    oauth_refresh_token = Column(Text, nullable=True)
    oauth_access_token = Column(Text, nullable=True)

    daily_limit = Column(Integer, nullable=False, default=200)
    used_today = Column(Integer, nullable=False, default=0)

    status = Column(String(50), nullable=False, default="active", index=True)
    remark = Column(Text, nullable=True)

    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())