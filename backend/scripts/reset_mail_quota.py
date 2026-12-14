import sys
from pathlib import Path
from datetime import datetime

# 自动把 backend 根目录加入 Python 搜索路径
BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

import pymysql
from app.core.config import settings

conn = pymysql.connect(
    host=settings.DB_HOST,
    port=int(settings.DB_PORT),
    user=settings.DB_USER,
    password=settings.DB_PASSWORD,
    database=settings.DB_NAME,
    charset="utf8mb4",
    autocommit=True
)

try:
    with conn.cursor() as cur:
        cur.execute("""
            UPDATE trade_mail_accounts
            SET used_today = 0,
                updated_at = GETDATE()
            WHERE status = 'active'
        """)
        print(f"[{datetime.now()}] reset mail quota success, affected rows = {cur.rowcount}")
finally:
    conn.close()
