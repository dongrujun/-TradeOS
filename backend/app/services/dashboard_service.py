"""
[FILE ROLE NOTE] 仪表盘统计服务
功能: 负责首页 KPI、统计聚合、概览数据。
调用方: dashboard_router.py
依赖: 依赖 trade_customers、trade_outreach_tasks 等统计查询
删除建议: 不建议删；首页统计会不完整
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List

from sqlalchemy import text
from sqlalchemy.orm import Session


class DashboardService:
    INDUSTRY_ZH_MAP = {
        "machinery": "机械设备",
        "industrial machinery": "工业机械",
        "manufacturing": "制造业",
        "manufacturer": "制造业",
        "industrial equipment": "工业设备",
        "electrical equipment": "电气设备",
        "electronics": "电子",
        "electronic": "电子",
        "energy": "能源",
        "power": "电力设备",
        "generator": "发电设备",
        "textile": "纺织",
        "fabric": "面料",
        "apparel": "服装",
        "garment": "服装",
        "fashion": "服饰",
        "furniture": "家具",
        "home decor": "家居装饰",
        "home furnishing": "家居",
        "hardware": "五金",
        "kitchen hardware": "厨房五金",
        "building materials": "建材",
        "construction materials": "建材",
        "chemicals": "化工",
        "chemical": "化工",
        "packaging": "包装",
        "plastic": "塑料制品",
        "metal": "金属制品",
        "steel": "钢材",
        "aluminum": "铝制品",
        "agriculture": "农业",
        "food": "食品",
        "beverage": "饮料",
        "automotive": "汽车配件",
        "auto parts": "汽车配件",
        "medical": "医疗",
        "medical equipment": "医疗设备",
        "beauty": "美妆",
        "cosmetic": "美妆",
        "lighting": "照明",
        "led": "照明",
        "solar": "太阳能",
        "logistics": "物流",
        "trading": "贸易",
        "trade": "贸易",
        "supplier": "供应商",
        "tools": "工具",
        "tool": "工具",
    }

    @staticmethod
    def _scalar(db: Session, sql: str, params: Dict[str, Any] | None = None) -> int:
        value = db.execute(text(sql), params or {}).scalar()
        return int(value or 0)

    @staticmethod
    def _normalize_industry_zh(raw_name: str) -> str:
        name = (raw_name or "").strip()
        if not name:
            return "未分类"

        # 已经是中文，直接返回
        if any("\u4e00" <= ch <= "\u9fff" for ch in name):
            return name

        normalized = name.lower().strip()

        if normalized in DashboardService.INDUSTRY_ZH_MAP:
            return DashboardService.INDUSTRY_ZH_MAP[normalized]

        for keyword, zh_name in DashboardService.INDUSTRY_ZH_MAP.items():
            if keyword in normalized:
                return zh_name

        return name

    @staticmethod
    def get_overview(db: Session) -> Dict[str, Any]:
        total_customers = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_customers
            """,
        )

        has_email_customers = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_customers
            WHERE COALESCE(TRIM(email), '') <> ''
            """,
        )

        new_customers_today = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_customers
            WHERE CAST(created_at AS DATE) = CAST(GETDATE() AS DATE)
            """,
        )

        total_tasks = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_outreach_tasks
            """,
        )

        draft_tasks = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_outreach_tasks
            WHERE COALESCE(send_status, 'draft') = 'draft'
            """,
        )

        total_sent = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_outreach_tasks
            WHERE COALESCE(send_status, '') = 'sent'
            """,
        )

        today_sent = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_outreach_tasks
            WHERE COALESCE(send_status, '') = 'sent'
              AND CAST(sent_at AS DATE) = CAST(GETDATE() AS DATE)
            """,
        )

        total_opened = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_outreach_tasks
            WHERE COALESCE(open_count, 0) > 0
            """,
        )

        total_replied = DashboardService._scalar(
            db,
            """
            SELECT COUNT(*)
            FROM trade_outreach_tasks
            WHERE COALESCE(reply_status, 'none') = 'replied'
            """,
        )

        sent_customers = DashboardService._scalar(
            db,
            """
            SELECT COUNT(DISTINCT customer_id)
            FROM trade_outreach_tasks
            WHERE COALESCE(send_status, '') = 'sent'
            """,
        )

        opened_customers = DashboardService._scalar(
            db,
            """
            SELECT COUNT(DISTINCT customer_id)
            FROM trade_outreach_tasks
            WHERE COALESCE(open_count, 0) > 0
            """,
        )

        replied_customers = DashboardService._scalar(
            db,
            """
            SELECT COUNT(DISTINCT customer_id)
            FROM trade_outreach_tasks
            WHERE COALESCE(reply_status, 'none') = 'replied'
            """,
        )

        open_rate = round((total_opened / total_sent * 100), 2) if total_sent > 0 else 0.0
        reply_rate = round((total_replied / total_sent * 100), 2) if total_sent > 0 else 0.0

        industry_rows = db.execute(
            text(
                """
                SELECT TOP 12
                    COALESCE(NULLIF(TRIM(industry), ''), '未分类') AS name,
                    COUNT(*) AS value
                FROM trade_customers
                WHERE COALESCE(TRIM(email), '') <> ''
                GROUP BY COALESCE(NULLIF(TRIM(industry), ''), '未分类')
                ORDER BY value DESC, name ASC
                
                """
            )
        ).mappings().all()

        industry_distribution: List[Dict[str, Any]] = []
        industry_merge: Dict[str, int] = {}

        for row in industry_rows:
            zh_name = DashboardService._normalize_industry_zh(str(row["name"]))
            industry_merge[zh_name] = industry_merge.get(zh_name, 0) + int(row["value"] or 0)

        for name, value in sorted(industry_merge.items(), key=lambda x: x[1], reverse=True):
            industry_distribution.append({"name": name, "value": value})

        province_rows = db.execute(
            text(
                """
                SELECT TOP 12
                    COALESCE(NULLIF(TRIM(province), ''), '未知省份') AS name,
                    COUNT(*) AS value
                FROM trade_customers
                WHERE COALESCE(TRIM(email), '') <> ''
                GROUP BY COALESCE(NULLIF(TRIM(province), ''), '未知省份')
                ORDER BY value DESC, name ASC
                
                """
            )
        ).mappings().all()

        province_distribution = [
            {"name": str(row["name"]), "value": int(row["value"] or 0)}
            for row in province_rows
        ]

        trend_rows = db.execute(
            text(
                """
                SELECT
                    CONVERT(varchar(10), sent_at, 23) AS stat_date,
                    COUNT(*) AS value
                FROM trade_outreach_tasks
                WHERE sent_at IS NOT NULL
                  AND CAST(sent_at AS DATE) >= DATEADD(DAY, -6, CAST(GETDATE() AS DATE))
                  AND COALESCE(send_status, '') = 'sent'
                GROUP BY CONVERT(varchar(10), sent_at, 23)
                ORDER BY stat_date ASC
                """
            )
        ).mappings().all()

        trend_map = {
            str(row["stat_date"]): int(row["value"] or 0)
            for row in trend_rows
            if row["stat_date"]
        }

        today = datetime.now().date()
        trend_7d: List[Dict[str, Any]] = []

        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            day_str = day.strftime("%Y-%m-%d")
            trend_7d.append({
                "date": day_str,
                "value": int(trend_map.get(day_str, 0)),
            })

        return {
            "kpis": {
                "total_customers": total_customers,
                "has_email_customers": has_email_customers,
                "new_customers_today": new_customers_today,
                "total_tasks": total_tasks,
                "draft_tasks": draft_tasks,
                "total_sent": total_sent,
                "today_sent": today_sent,
                "total_opened": total_opened,
                "total_replied": total_replied,
                "open_rate": open_rate,
                "reply_rate": reply_rate,
            },
            "industry_distribution": industry_distribution,
            "province_distribution": province_distribution,
            "trend_7d": trend_7d,
            "funnel": {
                "pool": has_email_customers,
                "sent": sent_customers,
                "opened": opened_customers,
                "replied": replied_customers,
            },
        }

    @staticmethod
    def get_province_city_detail(db: Session, province: str) -> Dict[str, Any]:
        province = (province or "").strip()
        if not province:
            raise ValueError("province 不能为空")

        rows = db.execute(
            text(
                """
                SELECT TOP 20
                    COALESCE(NULLIF(TRIM(city_name), ''), '未知城市') AS name,
                    COUNT(*) AS value
                FROM trade_customers
                WHERE COALESCE(TRIM(email), '') <> ''
                  AND COALESCE(NULLIF(TRIM(province), ''), '未知省份') = :province
                GROUP BY COALESCE(NULLIF(TRIM(city_name), ''), '未知城市')
                ORDER BY value DESC, name ASC
                
                """
            ),
            {"province": province},
        ).mappings().all()

        city_distribution = [
            {"name": str(row["name"]), "value": int(row["value"] or 0)}
            for row in rows
        ]

        return {
            "province": province,
            "city_distribution": city_distribution,
        }

    @staticmethod
    def get_funnel_detail(
        db: Session,
        stage: str,
        date_from: str | None = None,
        date_to: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        stage = (stage or "opened").strip().lower()
        if stage not in {"pool", "sent", "opened", "replied"}:
            stage = "opened"

        page = int(page or 1)
        page_size = int(page_size or 20)
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 20
        if page_size > 100:
            page_size = 100

        params: Dict[str, Any] = {}
        date_filters: List[str] = []

        if stage == "pool":
            date_expr = "c.created_at"
        elif stage == "opened":
            date_expr = "COALESCE(ot.last_opened_at, ot.first_opened_at, ot.read_at, ot.sent_at)"
        elif stage == "replied":
            date_expr = "COALESCE(ot.reply_at, ot.sent_at)"
        else:
            date_expr = "ot.sent_at"

        if date_from:
            params["date_from"] = date_from
            date_filters.append(f"{date_expr} >= :date_from")
        if date_to:
            params["date_to"] = date_to
            date_filters.append(f"{date_expr} < DATEADD(DAY, 1, :date_to)")

        date_where = ""
        if date_filters:
            date_where = " AND " + " AND ".join(date_filters)

        if stage == "pool":
            base_where = "COALESCE(TRIM(c.email), '') <> ''" + date_where
            count_sql = f"""
                SELECT COUNT(*)
                FROM trade_customers c
                WHERE {base_where}
            """
            list_sql = f"""
                SELECT
                    c.id AS customer_id,
                    COALESCE(c.company_name, '') AS company_name,
                    COALESCE(c.email, '') AS email,
                    COALESCE(c.phone, '') AS phone,
                    COALESCE(c.website, '') AS website,
                    COALESCE(c.country, '') AS country,
                    COALESCE(c.province, '') AS province,
                    COALESCE(c.city_name, '') AS city_name,
                    COALESCE(c.industry, '') AS industry,
                    COALESCE(c.status, '') AS customer_status,
                    COALESCE(c.priority, '') AS customer_priority,
                    COALESCE(c.score, 0) AS score,
                    c.created_at AS customer_created_at,
                    NULL AS latest_task_id,
                    NULL AS latest_subject,
                    NULL AS latest_sent_at,
                    0 AS total_open_count,
                    NULL AS first_opened_at,
                    NULL AS last_opened_at,
                    NULL AS latest_reply_at,
                    'none' AS reply_status
                FROM trade_customers c
                WHERE {base_where}
                ORDER BY c.created_at DESC, c.id DESC
                OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
            """
        else:
            stage_where_map = {
                "sent": "COALESCE(ot.send_status, '') = 'sent'",
                "opened": "COALESCE(ot.open_count, 0) > 0",
                "replied": "COALESCE(ot.reply_status, 'none') = 'replied'",
            }

            base_where = stage_where_map[stage] + date_where

            grouped_sql = f"""
                SELECT c.id
                FROM trade_outreach_tasks ot
                INNER JOIN trade_customers c ON c.id = ot.customer_id
                WHERE {base_where}
                GROUP BY c.id
            """

            count_sql = f"SELECT COUNT(*) FROM ({grouped_sql}) AS t"

            list_sql = f"""
                SELECT
                    c.id AS customer_id,
                    MAX(COALESCE(c.company_name, '')) AS company_name,
                    MAX(COALESCE(c.email, '')) AS email,
                    MAX(COALESCE(c.phone, '')) AS phone,
                    MAX(COALESCE(c.website, '')) AS website,
                    MAX(COALESCE(c.country, '')) AS country,
                    MAX(COALESCE(c.province, '')) AS province,
                    MAX(COALESCE(c.city_name, '')) AS city_name,
                    MAX(COALESCE(c.industry, '')) AS industry,
                    MAX(COALESCE(c.status, '')) AS customer_status,
                    MAX(COALESCE(c.priority, '')) AS customer_priority,
                    MAX(COALESCE(c.score, 0)) AS score,
                    MAX(c.created_at) AS customer_created_at,
                    max(ot.id) AS latest_task_id,
                    (SELECT TOP 1 COALESCE(ot.subject, '')
                       FROM trade_outreach_tasks ot
                      WHERE ot.customer_id = c.id AND {base_where}
                      ORDER BY ot.sent_at DESC, ot.id DESC) AS latest_subject,
                    MAX(ot.sent_at) AS latest_sent_at,
                    SUM(COALESCE(ot.open_count, 0)) AS total_open_count,
                    MIN(ot.first_opened_at) AS first_opened_at,
                    MAX(ot.last_opened_at) AS last_opened_at,
                    MAX(ot.reply_at) AS latest_reply_at,
                    (SELECT TOP 1 COALESCE(ot.reply_status, 'none')
                       FROM trade_outreach_tasks ot
                      WHERE ot.customer_id = c.id AND {base_where}
                      ORDER BY ot.reply_at DESC, ot.sent_at DESC, ot.id DESC) AS reply_status
                FROM trade_outreach_tasks ot
                INNER JOIN trade_customers c ON c.id = ot.customer_id
                WHERE {base_where}
                GROUP BY c.id
                ORDER BY
                    total_open_count DESC,
                    last_opened_at DESC,
                    latest_reply_at DESC,
                    latest_sent_at DESC,
                    customer_id DESC
                OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
            """

        total = DashboardService._scalar(db, count_sql, params)

        params_with_page = dict(params)
        params_with_page["limit"] = page_size
        params_with_page["offset"] = (page - 1) * page_size

        rows = db.execute(text(list_sql), params_with_page).mappings().all()

        items: List[Dict[str, Any]] = []

        for row in rows:
            item = dict(row)

            for key in [
                "customer_created_at",
                "latest_sent_at",
                "first_opened_at",
                "last_opened_at",
                "latest_reply_at",
            ]:
                value = item.get(key)
                item[key] = value.strftime("%Y-%m-%d %H:%M:%S") if value else None

            item["total_open_count"] = int(item.get("total_open_count") or 0)
            item["score"] = int(item.get("score") or 0)

            items.append(item)

        return {
            "stage": stage,
            "date_from": date_from,
            "date_to": date_to,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size if total else 0,
            "items": items,
        }
