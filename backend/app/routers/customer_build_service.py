from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.company_profile import CompanyProfile


def build_customer_from_company(db: Session, company_profile_id: int):
    company = (
        db.query(CompanyProfile)
        .filter(CompanyProfile.id == company_profile_id)
        .first()
    )

    if not company:
        raise ValueError("Company profile not found")

    tenant_company_code = None
    try:
        from app.core.tenant import current_tenant_company

        tenant_company_code = current_tenant_company() or None
    except Exception:
        tenant_company_code = None

    customer = Customer(
        company_name=getattr(company, "company_name", None) or getattr(company, "name", None),
        website=getattr(company, "website", None),
        email=getattr(company, "email", None) or getattr(company, "contact_email", None),
        phone=getattr(company, "phone", None) or getattr(company, "contact_phone", None),
        linkedin_url=getattr(company, "linkedin_url", None),
        source=getattr(company, "source", "company_profile"),
        status="new",
        priority=1,
        stage="new",
        score=0,
        main_products=getattr(company, "main_products", None),
        ai_summary=getattr(company, "ai_summary", None),
        tenant_company_code=tenant_company_code,
    )

    db.add(customer)
    db.commit()
    db.refresh(customer)

    return {
        "id": customer.id,
        "company_name": customer.company_name,
        "website": customer.website,
        "email": customer.email,
        "phone": customer.phone,
        "linkedin_url": customer.linkedin_url,
        "source": customer.source,
        "status": customer.status,
        "priority": customer.priority,
        "stage": customer.stage,
        "score": customer.score,
        "main_products": customer.main_products,
        "ai_summary": customer.ai_summary,
    }