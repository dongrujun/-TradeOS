import os
import pymysql
from pathlib import Path

def normalize_url(url):
    if not url:
        return ""
    url = url.lower().strip()
    for prefix in ("https://", "http://", "www."):
        if url.startswith(prefix):
            url = url[len(prefix):]
    if url.endswith("/"):
        url = url[:-1]
    return url

base = Path(__file__).resolve().parents[1]

# 读取 .env
for line in (base / ".env").read_text(encoding="utf-8", errors="ignore").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

conn = pymysql.connect(
    host=os.getenv("DB_HOST","127.0.0.1"),
    port=int(os.getenv("DB_PORT","3306")),
    user=os.getenv("DB_USER","root"),
    password=os.getenv("DB_PASSWORD",""),
    database=os.getenv("DB_NAME") or os.getenv("MYSQL_DATABASE"),
    charset="utf8mb4",
    autocommit=True,
)

with conn.cursor(pymysql.cursors.DictCursor) as cur:
    # 遍历 trade_discovered_websites
    cur.execute("SELECT id, domain, candidate_url, task_id FROM trade_discovered_websites")
    dw_rows = cur.fetchall()

    print(f"total trade_discovered_websites = {len(dw_rows)}")

    updated_count = 0
    for dw in dw_rows:
        norm_dw = normalize_url(dw['domain'])
        norm_url = normalize_url(dw['candidate_url'])

        # 匹配 trade_customers
        cur.execute("""
            SELECT id, website FROM trade_customers
            WHERE website IS NOT NULL AND (discovery_task_id IS NULL OR discovery_task_id = 0)
        """)
        for c in cur.fetchall():
            norm_c = normalize_url(c['website'])
            if norm_dw in norm_c or norm_url in norm_c:
                # 获取 task info
                cur.execute("SELECT created_by_user_id, created_by_user_name, keyword FROM trade_discovery_tasks WHERE id=%s", (dw['task_id'],))
                task = cur.fetchone()
                if task:
                    cur.execute("""
                        UPDATE trade_customers
                        SET discovery_task_id=%s,
                            discovery_task_keyword=%s,
                            discovery_task_user_id=%s,
                            discovery_task_user_name=%s
                        WHERE id=%s
                    """, (dw['task_id'], task['keyword'], task['created_by_user_id'], task['created_by_user_name'], c['id']))
                    updated_count += 1

    print("total trade_customers updated =", updated_count)

conn.close()
