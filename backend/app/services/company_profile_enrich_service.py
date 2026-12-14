from sqlalchemy.orm import Session

from app.models.company_profile import CompanyProfile
from app.models.raw_page import RawPage
from app.models.parsed_page import ParsedPage
from app.models.customer import Customer
from app.models.customer_interaction import CustomerInteraction

from app.services.company_profile_extract_service import (
    extract_main_products,
    extract_product_keywords,
    extract_main_business,
    extract_oem_odm_supported,
    extract_about_summary,
    infer_company_type,
    infer_rule_based_pain_points,
    build_rule_based_ai_summary,
)


def enrich_company_profile_by_id(db: Session, company_profile_id: int) -> dict:
    company = db.query(CompanyProfile).filter(CompanyProfile.id == company_profile_id).first()
    if not company:
        raise ValueError("Company profile not found")

    trade_raw_pages = db.query(RawPage).filter(RawPage.domain == company.domain).all()
    raw_page_ids = [x.id for x in trade_raw_pages]

    trade_parsed_pages = []
    if raw_page_ids:
        trade_parsed_pages = db.query(ParsedPage).filter(ParsedPage.raw_page_id.in_(raw_page_ids)).all()

    page_priority = {"about": 1, "home": 2, "product": 3, "contact": 4, "other": 5, "blog": 6}
    trade_parsed_pages = sorted(trade_parsed_pages, key=lambda x: page_priority.get(x.page_type or "other", 99))

    combined_text_parts = []
    titles = []
    emails = set()
    phones = set()
    linkedin_url = company.linkedin_url or ""

    for page in trade_parsed_pages:
        if page.title:
            titles.append(page.title)
        if page.clean_text:
            combined_text_parts.append(page.clean_text[:5000])

        for email in (page.emails_json or []):
            if email:
                emails.add(email)

        for phone in (page.phones_json or []):
            if phone:
                phones.add(phone)

        socials = page.socials_json or {}
        if not linkedin_url and isinstance(socials, dict):
            linkedin_list = socials.get("linkedin", [])
            if linkedin_list:
                linkedin_url = linkedin_list[0]

    combined_text = "\n".join(combined_text_parts)[:15000]
    title_text = " | ".join(titles[:5])

    main_products = extract_main_products(combined_text, title_text)
    product_keywords = extract_product_keywords(combined_text, title_text)
    main_business = extract_main_business(combined_text, title_text)
    oem_odm_supported = extract_oem_odm_supported(combined_text)
    company_type = infer_company_type(combined_text, title_text)
    about_summary = extract_about_summary(combined_text, title_text)
    pain_points = infer_rule_based_pain_points(
        text=combined_text,
        emails=sorted(list(emails)),
        phones=sorted(list(phones)),
        linkedin_url=linkedin_url,
    )
    ai_summary = build_rule_based_ai_summary(
        company_name=company.company_name or "",
        main_products=main_products,
        company_type=company_type,
        main_business=main_business,
    )

    company.main_products = " | ".join(main_products[:10]) if main_products else company.main_products
    company.product_keywords = product_keywords if product_keywords else company.product_keywords
    company.main_business = main_business or company.main_business
    company.oem_odm_supported = oem_odm_supported or company.oem_odm_supported
    company.company_type = company_type or company.company_type
    company.about_summary = about_summary or company.about_summary
    company.pain_points = pain_points
    company.ai_summary = ai_summary
    if linkedin_url and not company.linkedin_url:
        company.linkedin_url = linkedin_url

    db.commit()
    db.refresh(company)

    # 同步到 trade_customers
    customer = None
    if company.official_site_url:
        customer = db.query(Customer).filter(Customer.website == company.official_site_url).first()

    if customer:
        customer.main_products = company.main_products
        customer.ai_summary = company.ai_summary
        db.commit()
        db.refresh(customer)

        interaction = CustomerInteraction(
            customer_id=customer.id,
            interaction_type="company_profile_enriched",
            content=(
                f"company_type={company.company_type or ''}; "
                f"main_products={company.main_products or ''}; "
                f"oem_odm={company.oem_odm_supported or ''}"
            ),
            direction="system",
        )
        db.add(interaction)
        customer.last_interaction_type = "company_profile_enriched"
        db.commit()
        db.refresh(customer)

    return {
        "company_profile_id": company.id,
        "company_name": company.company_name,
        "company_type": company.company_type,
        "main_products": company.main_products,
        "product_keywords": company.product_keywords,
        "main_business": company.main_business,
        "oem_odm_supported": company.oem_odm_supported,
        "pain_points": company.pain_points,
        "ai_summary": company.ai_summary,
        "customer_synced": True if customer else False,
    }