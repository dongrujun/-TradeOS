from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.company_profile import CompanyProfile
from app.models.raw_page import RawPage
from app.models.parsed_page import ParsedPage
from app.models.customer_interaction import CustomerInteraction
from app.services.contact_extract_service import extract_best_contact


CONTACT_PATH_CANDIDATES = [
    "/contact",
    "/contact-us",
    "/contactus",
    "/about",
    "/about-us",
    "/aboutus",
]


def _normalize_domain(website: str) -> str:
    if not website:
        return ""
    return (
        website.replace("https://", "")
        .replace("http://", "")
        .split("/")[0]
        .lower()
        .replace("www.", "")
    )


def _extract_emails_from_text(text: str) -> list[str]:
    import re

    if not text:
        return []

    pattern = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    emails = re.findall(pattern, text)
    result = []
    seen = set()
    for email in emails:
        e = email.strip().lower()
        if e and e not in seen:
            seen.add(e)
            result.append(e)
    return result


def _extract_phones_from_text(text: str) -> list[str]:
    import re

    if not text:
        return []

    pattern = r"(\+?\d[\d\-\s()]{6,}\d)"
    phones = re.findall(pattern, text)
    result = []
    seen = set()
    for phone in phones:
        p = " ".join(phone.split()).strip()
        if p and p not in seen:
            seen.add(p)
            result.append(p)
    return result


def _extract_linkedin_from_html(html: str) -> str | None:
    if not html:
        return None

    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if "linkedin.com" in href.lower():
            return href
    return None


def _guess_contact_links_from_homepage(html: str, base_url: str) -> list[str]:
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    links = []
    seen = set()

    keywords = ["contact", "about", "联系我们", "关于我们"]

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        text = (a.get_text() or "").strip().lower()
        href_low = href.lower()

        hit = any(k in href_low for k in keywords) or any(k in text for k in ["contact", "about"])
        if not hit:
            continue

        full_url = urljoin(base_url, href)
        if full_url not in seen:
            seen.add(full_url)
            links.append(full_url)

    return links


def _fetch_page(url: str) -> dict:
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; TradeOSContactEnricher/1.0)"
    }

    with httpx.Client(timeout=20, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
        resp.raise_for_status()
        html = resp.text or ""

    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else ""

    text = soup.get_text("\n", strip=True)
    text = text[:12000]

    emails = _extract_emails_from_text(html + "\n" + text)
    phones = _extract_phones_from_text(text)
    linkedin_url = _extract_linkedin_from_html(html)

    path = urlparse(url).path.lower()
    page_type = "other"
    if "contact" in path:
        page_type = "contact"
    elif "about" in path:
        page_type = "about"
    elif path in ["", "/"]:
        page_type = "home"

    return {
        "url": url,
        "title": title,
        "clean_text": text,
        "emails": emails,
        "phones": phones,
        "linkedin_url": linkedin_url,
        "page_type": page_type,
        "html": html,
    }


def _upsert_temp_page_data(db: Session, customer: Customer, fetched_pages: list[dict]) -> None:
    """
    轻量写库：
    - 尽量复用现有 trade_raw_pages / trade_parsed_pages
    - 这里只做最小落库，避免影响你当前主链
    """
    domain = _normalize_domain(customer.website or "")
    if not domain:
        return

    for page in fetched_pages:
        raw = RawPage(
            url=page["url"],
            domain=domain,
            status_code=200,
            html_content=page["html"][:200000] if page["html"] else None,
            content_hash=None,
        )
        db.add(raw)
        db.flush()

        parsed = ParsedPage(
            raw_page_id=raw.id,
            page_type=page["page_type"],
            title=page["title"],
            clean_text=page["clean_text"],
            emails_json=page["emails"],
            phones_json=page["phones"],
        )
        db.add(parsed)

    db.commit()


def enrich_customer_contact_by_customer_id(db: Session, customer_id: int) -> dict:
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise ValueError("Customer not found")

    website = customer.website or ""
    if not website:
        raise ValueError("Customer website is empty")

    domain = _normalize_domain(website)

    company = None
    if website:
        company = db.query(CompanyProfile).filter(CompanyProfile.official_site_url == website).first()

    if not company and domain:
        company = (
            db.query(CompanyProfile)
            .filter(CompanyProfile.domain.like(f"%{domain}%"))
            .first()
        )

    trade_parsed_pages = []
    if company:
        trade_raw_pages = db.query(RawPage).filter(RawPage.domain.like(f"%{domain}%")).all()
        raw_page_ids = [x.id for x in trade_raw_pages]
        if raw_page_ids:
            trade_parsed_pages = db.query(ParsedPage).filter(ParsedPage.raw_page_id.in_(raw_page_ids)).all()

    # ===== 第一步：先用已有页面 =====
    page_priority = {"contact": 1, "about": 2, "home": 3, "other": 4, "product": 5, "blog": 6}
    trade_parsed_pages = sorted(trade_parsed_pages, key=lambda x: page_priority.get(x.page_type or "other", 99))

    combined_text_parts = []
    all_emails = set()
    all_phones = set()

    for page in trade_parsed_pages:
        if page.title:
            combined_text_parts.append(page.title)
        if page.clean_text:
            combined_text_parts.append(page.clean_text[:3000])

        for email in (page.emails_json or []):
            if email:
                all_emails.add(email)

        for phone in (getattr(page, "phones_json", None) or []):
            if phone:
                all_phones.add(phone)

    # ===== 第二步：主动补抓 contact/about 页面 =====
    fetched_pages = []
    fetched_linkedin = None

    try:
        homepage = _fetch_page(website)
        fetched_pages.append(homepage)
        if homepage["linkedin_url"]:
            fetched_linkedin = homepage["linkedin_url"]

        extra_links = _guess_contact_links_from_homepage(homepage["html"], website)

        manual_links = [urljoin(website, path) for path in CONTACT_PATH_CANDIDATES]
        candidate_links = []
        seen = set()

        for link in extra_links + manual_links:
            if link not in seen:
                seen.add(link)
                candidate_links.append(link)

        for link in candidate_links[:6]:
            try:
                page = _fetch_page(link)
                fetched_pages.append(page)
                if page["linkedin_url"] and not fetched_linkedin:
                    fetched_linkedin = page["linkedin_url"]
            except Exception:
                continue

        if fetched_pages:
            _upsert_temp_page_data(db, customer, fetched_pages)

            for page in fetched_pages:
                if page["title"]:
                    combined_text_parts.append(page["title"])
                if page["clean_text"]:
                    combined_text_parts.append(page["clean_text"][:3000])

                for email in page["emails"]:
                    if email:
                        all_emails.add(email)

                for phone in page["phones"]:
                    if phone:
                        all_phones.add(phone)

    except Exception:
        pass

    combined_text = "\n".join(combined_text_parts)[:20000]
    all_emails = sorted(list(all_emails))
    all_phones = sorted(list(all_phones))

    if customer.email and customer.email not in all_emails:
        all_emails.insert(0, customer.email)

    if customer.phone and customer.phone not in all_phones:
        all_phones.insert(0, customer.phone)

    result = extract_best_contact(combined_text, all_emails)

    updated_fields = []

    # ===== 第三步：补 contact_name / role =====
    if result.get("contact_name") and not customer.contact_name:
        customer.contact_name = result["contact_name"]
        updated_fields.append("contact_name")

    if result.get("contact_role") and not customer.contact_role:
        customer.contact_role = result["contact_role"]
        updated_fields.append("contact_role")

    # ===== 第四步：补 email / phone / linkedin =====
    if all_emails and not customer.email:
        customer.email = all_emails[0]
        updated_fields.append("email")

    if all_phones and not customer.phone:
        customer.phone = all_phones[0]
        updated_fields.append("phone")

    if fetched_linkedin and not customer.linkedin_url:
        customer.linkedin_url = fetched_linkedin
        updated_fields.append("linkedin_url")

    updated = len(updated_fields) > 0

    if updated:
        customer.last_interaction_type = "contact_enriched"
        db.commit()
        db.refresh(customer)

        interaction = CustomerInteraction(
            customer_id=customer.id,
            interaction_type="contact_enriched",
            content=(
                f"updated_fields={','.join(updated_fields)}; "
                f"contact_name={customer.contact_name or ''}; "
                f"contact_role={customer.contact_role or ''}; "
                f"email={customer.email or ''}; "
                f"phone={customer.phone or ''}; "
                f"linkedin_url={customer.linkedin_url or ''}; "
                f"confidence={result.get('confidence', 0)}"
            ),
            direction="system",
        )
        db.add(interaction)
        db.commit()

    return {
        "customer_id": customer.id,
        "company_name": customer.company_name,
        "website": customer.website,
        "contact_name": customer.contact_name,
        "contact_role": customer.contact_role,
        "email": customer.email,
        "phone": customer.phone,
        "linkedin_url": customer.linkedin_url,
        "confidence": result.get("confidence", 0),
        "updated": updated,
        "updated_fields": updated_fields,
        "fetched_pages_count": len(fetched_pages),
    }