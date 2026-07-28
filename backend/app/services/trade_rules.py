from __future__ import annotations

import re
from urllib.parse import urlparse

BAD_PAGE_HINTS = (
    '/product/', '/products/', '/solution/', '/solutions/', '/detail/', '/news/', '/blog/', '/article/', '/articles/'
)
BAD_DOMAIN_HINTS = (
    'alibaba', 'made-in-china', 'globalsources', 'yellowpages', 'directory', 'listing', 'marketplace'
)
COMPANY_SIGNAL_TERMS = (
    'company', 'manufacturer', 'factory', 'distributor', 'importer', 'wholesaler',
    'retailer', 'dealer', 'buyer', 'procurement', 'contractor', 'engineering',
    'industrial', 'hospital', 'clinic', 'group', 'inc', 'ltd', 'llc'
)
EMAIL_RE = re.compile(r'[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}', re.I)


def normalize_domain(value: str | None) -> str:
    if not value:
        return ''
    value = str(value).strip().lower()
    if value.startswith('http://') or value.startswith('https://'):
        value = urlparse(value).netloc.lower()
    value = value.replace('www.', '').strip().strip('/')
    return value


def normalize_candidate_url(value: str | None) -> str | None:
    if not value:
        return None
    value = str(value).strip()
    if not value:
        return None
    if not (value.startswith('http://') or value.startswith('https://')):
        value = 'https://' + value.lstrip('/')
    parsed = urlparse(value)
    if not parsed.netloc:
        return value
    path = (parsed.path or '').lower()
    if any(h in path for h in BAD_PAGE_HINTS):
        return f"{parsed.scheme}://{parsed.netloc}/"
    return value.rstrip('/') if parsed.path not in ('', '/') else f"{parsed.scheme}://{parsed.netloc}/"


def has_contact_signal(text: str | None) -> bool:
    text = (text or '').strip()
    if not text:
        return False
    return bool(EMAIL_RE.search(text)) or any(x in text.lower() for x in ('sales@', 'info@', 'contact', 'whatsapp', 'inquiry', 'call us'))


def looks_like_non_company(item) -> bool:
    domain = normalize_domain(getattr(item, 'domain', None) or '')
    url = str(getattr(item, 'candidate_url', '') or '').lower()
    title = str(getattr(item, 'title', '') or '').lower()
    blob = ' '.join([domain, url, title])
    if any(x in blob for x in ('blog', 'article', 'news', 'forum')):
        return True
    if any(x in domain for x in BAD_DOMAIN_HINTS):
        return True
    return False


def should_parse_candidate(item) -> bool:
    if looks_like_non_company(item):
        return False
    is_selected = int(getattr(item, 'is_selected', 0) or 0)
    confidence = int(getattr(item, 'confidence_score', 0) or 0)
    title = str(getattr(item, 'title', '') or '')
    url = str(getattr(item, 'candidate_url', '') or '')
    domain = normalize_domain(getattr(item, 'domain', None) or '')
    blob = ' '.join([title.lower(), url.lower(), domain.lower()])
    if is_selected == 1:
        return True
    if confidence >= 70 and (has_contact_signal(title) or has_contact_signal(url) or any(t in blob for t in COMPANY_SIGNAL_TERMS)):
        return True
    if has_contact_signal(title) and domain:
        return True
    return False


def should_build_company(company) -> bool:
    domain = normalize_domain(getattr(company, 'domain', None) or getattr(company, 'official_site_url', None) or '')
    if not domain:
        return False
    website = str(getattr(company, 'official_site_url', '') or '').lower()
    if any(x in domain for x in BAD_DOMAIN_HINTS):
        return False
    if any(x in website for x in ('alibaba.com', 'made-in-china.com', 'globalsources.com')):
        return False
    email = str(getattr(company, 'contact_email', '') or '')
    phone = str(getattr(company, 'contact_phone', '') or '')
    whatsapp = str(getattr(company, 'whatsapp', '') or '')
    linkedin = str(getattr(company, 'linkedin_url', '') or '')
    company_type = str(getattr(company, 'company_type', '') or '').lower()
    industry = str(getattr(company, 'industry', '') or '').lower()
    summary = ' '.join([
        str(getattr(company, 'about_summary', '') or ''),
        str(getattr(company, 'ai_summary', '') or ''),
        str(getattr(company, 'main_products', '') or ''),
        company_type,
        industry,
    ]).lower()
    has_contact = bool(email or phone or whatsapp or linkedin)
    has_company_signal = any(t in summary for t in COMPANY_SIGNAL_TERMS) or any(t in company_type for t in COMPANY_SIGNAL_TERMS)
    return has_contact and (has_company_signal or bool(getattr(company, 'company_name', None)))
