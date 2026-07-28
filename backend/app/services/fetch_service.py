import httpx
from sqlalchemy.orm import Session

from app.models.raw_page import RawPage
from app.utils.url_utils import normalize_url, extract_domain
from app.utils.hash_utils import make_content_hash


DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    )
}


def fetch_and_save_page(db: Session, url: str, source_type: str = "manual") -> dict:
    normalized_url = normalize_url(url)
    if not normalized_url:
        raise ValueError("Invalid URL")

    domain = extract_domain(normalized_url)
    if not domain:
        raise ValueError("Could not extract domain")

    with httpx.Client(
        headers=DEFAULT_HEADERS,
        timeout=20,
        follow_redirects=True,
        verify=False,
    ) as client:
        response = client.get(normalized_url)

    html = response.text or ""
    content_hash = make_content_hash(html)

    raw_page = RawPage(
        url=normalized_url,
        domain=domain,
        source_type=source_type,
        status_code=response.status_code,
        raw_html=html,
        content_hash=content_hash,
    )

    db.add(raw_page)
    db.commit()
    db.refresh(raw_page)

    return {
        "id": raw_page.id,
        "url": raw_page.url,
        "domain": raw_page.domain,
        "status_code": raw_page.status_code,
        "content_hash": raw_page.content_hash,
    }