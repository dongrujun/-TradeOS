import os
import pymysql
from pathlib import Path

base = Path(__file__).resolve().parents[1]

for line in (base / ".env").read_text(encoding="utf-8", errors="ignore").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

conn = pymysql.connect(
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", ""),
    database=os.getenv("DB_NAME") or os.getenv("MYSQL_DATABASE"),
    charset="utf8mb4",
    autocommit=True,
)

with conn.cursor() as cur:
    print("===== sync by exact domain / website =====")

    cur.execute("""
        UPDATE trade_customers c
        JOIN trade_discovered_websites dw
          ON (
            LOWER(REPLACE(REPLACE(REPLACE(c.website, 'https://', ''), 'http://', ''), 'www.', ''))
            LIKE CONCAT('%', LOWER(REPLACE(dw.domain, 'www.', '')), '%')
            OR LOWER(REPLACE(dw.candidate_url, 'www.', ''))
            LIKE CONCAT('%', LOWER(REPLACE(REPLACE(REPLACE(c.website, 'https://', ''), 'http://', ''), 'www.', '')), '%')
          )
        JOIN trade_discovery_tasks dt ON dt.id = dw.task_id
        SET
          c.discovery_task_id = dt.id,
          c.discovery_task_keyword = dt.keyword,
          c.discovery_task_user_id = dt.created_by_user_id,
          c.discovery_task_user_name = dt.created_by_user_name
        WHERE
          (c.discovery_task_id IS NULL OR c.discovery_task_id = 0)
          AND dw.task_id IS NOT NULL
          AND COALESCE(c.website, '') <> ''
    """)
    print("updated trade_customers:", cur.rowcount)

    print("\n===== sample synced trade_customers =====")
    cur.execute("""
        SELECT TOP 30
          id,
          company_name,
          website,
          discovery_task_id,
          discovery_task_keyword,
          discovery_task_user_id,
          discovery_task_user_name,
          created_at
        FROM trade_customers
        WHERE discovery_task_id IS NOT NULL
        ORDER BY id DESC
        
    """)
    for row in cur.fetchall():
        print(row)

conn.close()
