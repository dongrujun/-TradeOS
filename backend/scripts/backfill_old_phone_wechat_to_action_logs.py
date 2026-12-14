import os
import pymysql
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
ENV = BASE / ".env"

for line in ENV.read_text(encoding="utf-8", errors="ignore").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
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

def table_columns(table):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_CATALOG = DB_NAME()
              AND TABLE_NAME = %s
        """, (table,))
        return {r[0] for r in cur.fetchall()}

customer_cols = table_columns("trade_customers")

call_col = "call_count" if "call_count" in customer_cols else None
wechat_col = "wechat_count" if "wechat_count" in customer_cols else None

if not call_col and not wechat_col:
    print("trade_customers 表里没有 call_count / wechat_count，无法回填")
    raise SystemExit(0)

select_fields = ["id", "company_name"]

for c in ["owner_id", "owner_name", "last_action_by_user_id", "last_action_by_user_name"]:
    if c in customer_cols:
        select_fields.append(c)

if call_col:
    select_fields.append(call_col)

if wechat_col:
    select_fields.append(wechat_col)

with conn.cursor(pymysql.cursors.DictCursor) as cur:
    cur.execute(f"""
        SELECT {", ".join(select_fields)}
        FROM trade_customers
        WHERE
          {call_col if call_col else "0"} > 0
          {"OR " + wechat_col + " > 0" if wechat_col else ""}
    """)
    trade_customers = cur.fetchall()

def find_user(customer):
    owner_id = customer.get("owner_id")
    owner_name = customer.get("owner_name")
    last_uid = customer.get("last_action_by_user_id")
    last_name = customer.get("last_action_by_user_name")

    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        if owner_id:
            cur.execute("""
                SELECT TOP 1 id, username, display_name, role, status
                FROM trade_app_users
                WHERE id = %s
                  AND COALESCE(status, 'active') <> 'deleted'
                
            """, (owner_id,))
            row = cur.fetchone()
            if row:
                return row

        if owner_name:
            cur.execute("""
                SELECT TOP 1 id, username, display_name, role, status
                FROM trade_app_users
                WHERE (display_name = %s OR username = %s)
                  AND COALESCE(status, 'active') <> 'deleted'
                
            """, (owner_name, owner_name))
            row = cur.fetchone()
            if row:
                return row

        if last_uid:
            cur.execute("""
                SELECT TOP 1 id, username, display_name, role, status
                FROM trade_app_users
                WHERE id = %s
                  AND COALESCE(status, 'active') <> 'deleted'
                
            """, (last_uid,))
            row = cur.fetchone()
            if row:
                return row

        if last_name:
            cur.execute("""
                SELECT TOP 1 id, username, display_name, role, status
                FROM trade_app_users
                WHERE (display_name = %s OR username = %s)
                  AND COALESCE(status, 'active') <> 'deleted'
                
            """, (last_name, last_name))
            row = cur.fetchone()
            if row:
                return row

    return None

def existing_count(customer_id, action_type):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT COUNT(*)
            FROM trade_user_action_logs
            WHERE customer_id = %s
              AND action_type = %s
        """, (customer_id, action_type))
        return int(cur.fetchone()[0] or 0)

def insert_log(user, customer_id, action_type, result, remark):
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO trade_user_action_logs
              (user_id, user_name, action_type, action_target, target_id, customer_id, action_result, remark, created_at)
            VALUES
              (%s, %s, %s, 'customer', %s, %s, %s, %s, GETDATE())
        """, (
            user["id"],
            user["display_name"] or user["username"],
            action_type,
            customer_id,
            customer_id,
            result,
            remark,
        ))

inserted_phone = 0
inserted_wechat = 0
skipped = []

for c in trade_customers:
    customer_id = int(c["id"])
    user = find_user(c)

    if not user:
        skipped.append((customer_id, c.get("company_name")))
        continue

    if call_col:
        call_count = int(c.get(call_col) or 0)
        old_count = existing_count(customer_id, "phone_call")
        need = max(0, call_count - old_count)

        for _ in range(need):
            insert_log(
                user,
                customer_id,
                "phone_call",
                "backfill",
                "旧客户电话数据回填到贡献统计"
            )
            inserted_phone += 1

    if wechat_col:
        wechat_count = int(c.get(wechat_col) or 0)
        old_count = existing_count(customer_id, "wechat_added")
        need = max(0, wechat_count - old_count)

        for _ in range(need):
            insert_log(
                user,
                customer_id,
                "wechat_added",
                "backfill",
                "旧客户微信数据回填到行为统计"
            )
            inserted_wechat += 1

print("backfill done")
print("inserted_phone =", inserted_phone)
print("inserted_wechat =", inserted_wechat)
print("skipped_no_owner =", len(skipped))

if skipped[:20]:
    print("skipped examples:")
    for item in skipped[:20]:
        print(item)

conn.close()
