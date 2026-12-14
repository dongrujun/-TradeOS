import csv
import math
from io import StringIO
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.customer import Customer


def _normalize_tags(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        value = value.strip()
        return [value] if value else []
    return []


def _serialize_customer(customer: Customer) -> dict:
    return {
        "id": customer.id,
        "company_name": customer.company_name,
        "website": getattr(customer, "website", None),
        "country": getattr(customer, "country", None),
        "industry": getattr(customer, "industry", None),
        "contact_name": getattr(customer, "contact_name", None),
        "contact_role": getattr(customer, "contact_role", None),
        "email": getattr(customer, "email", None),
        "phone": getattr(customer, "phone", None),
        "linkedin_url": getattr(customer, "linkedin_url", None),
        "source": getattr(customer, "source", None),
        "status": getattr(customer, "status", None),
        "priority": getattr(customer, "priority", None),
        "tags": _normalize_tags(getattr(customer, "tags", None)),
        "pain_points": getattr(customer, "pain_points", None),
        "remark": getattr(customer, "remark", None),
        "stage": getattr(customer, "stage", None),
        "score": getattr(customer, "score", 0) or 0,
        "last_contacted_at": str(getattr(customer, "last_contacted_at", "") or ""),
        "last_reply_at": str(getattr(customer, "last_reply_at", "") or ""),
        "unread_reply_count": getattr(customer, "unread_reply_count", 0) or 0,
        "last_interaction_type": getattr(customer, "last_interaction_type", None),
        "created_at": str(getattr(customer, "created_at", "") or ""),
        "updated_at": str(getattr(customer, "updated_at", "") or ""),
        "main_products": getattr(customer, "main_products", None),
        "ai_summary": getattr(customer, "ai_summary", None),
        "company_type": getattr(customer, "company_type", None),

        # 这些中文展示字段你前端现在也在用，先一并兼容
        "country_zh": getattr(customer, "country_zh", None),
        "industry_zh": getattr(customer, "industry_zh", None),
        "priority_zh": getattr(customer, "priority_zh", None),
        "company_type_zh": getattr(customer, "company_type_zh", None),
    }


def get_customers_list(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    keyword: str | None = None,
    country: str | None = None,
    industry: str | None = None,
    status: str | None = None,
    min_score: int | None = None,
):
    if page < 1:
        page = 1
    if page_size < 1:
        page_size = 20
    if page_size > 200:
        page_size = 200

    query = db.query(Customer)

    if keyword:
        kw = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                Customer.company_name.like(kw),
                Customer.website.like(kw),
                Customer.email.like(kw),
                Customer.main_products.like(kw),
                Customer.ai_summary.like(kw),
            )
        )

    if country:
        query = query.filter(Customer.country == country)

    if industry:
        query = query.filter(Customer.industry == industry)

    if status:
        query = query.filter(Customer.status == status)

    if min_score is not None:
        query = query.filter(Customer.score >= min_score)

    total = query.count()
    total_pages = math.ceil(total / page_size) if total else 0
    offset = (page - 1) * page_size

    trade_customers = (
        query.order_by(Customer.id.desc())
        .offset(offset)
        .limit(page_size)
        .all()
    )

    items = [_serialize_customer(customer) for customer in trade_customers]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_more": page < total_pages,
    }


def build_customers_csv(db: Session):
    trade_customers = db.query(Customer).order_by(Customer.id.desc()).all()

    output = StringIO()
    csv_writer = csv.writer(output)

    csv_writer.writerow([
        "id",
        "company_name",
        "website",
        "country",
        "industry",
        "email",
        "phone",
        "status",
        "priority",
        "score",
        "main_products",
        "ai_summary",
    ])

    for customer in trade_customers:
        csv_writer.writerow([
            customer.id,
            getattr(customer, "company_name", "") or "",
            getattr(customer, "website", "") or "",
            getattr(customer, "country", "") or "",
            getattr(customer, "industry", "") or "",
            getattr(customer, "email", "") or "",
            getattr(customer, "phone", "") or "",
            getattr(customer, "status", "") or "",
            getattr(customer, "priority", "") or "",
            getattr(customer, "score", "") if getattr(customer, "score", None) is not None else "",
            getattr(customer, "main_products", "") or "",
            getattr(customer, "ai_summary", "") or "",
        ])

    output.seek(0)
    return output.getvalue()