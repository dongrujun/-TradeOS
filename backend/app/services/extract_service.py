import re
from bs4 import BeautifulSoup


EXPORT_KEYWORDS = [
    "export", "exporter", "supplier", "manufacturer", "factory",
    "oem", "odm", "moq", "inquiry", "wholesale", "global", "worldwide"
]


def extract_title_and_meta(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html or "", "html.parser")

    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()

    meta_description = ""
    meta_tag = soup.find("meta", attrs={"name": "description"})
    if meta_tag and meta_tag.get("content"):
        meta_description = meta_tag.get("content").strip()

    return title, meta_description


def clean_html_to_text(html: str) -> str:
    soup = BeautifulSoup(html or "", "html.parser")

    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    text = soup.get_text(separator=" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_emails(text: str) -> list[str]:
    matches = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text or "")
    return sorted(list(set(matches)))


def extract_phones(text: str) -> list[str]:
    matches = re.findall(r"\+?\d[\d\-\(\)\s]{6,}\d", text or "")
    cleaned = []
    for item in matches:
        item = re.sub(r"\s+", " ", item).strip()
        if len(item) >= 7:
            cleaned.append(item)
    return sorted(list(set(cleaned)))


def extract_social_links(html: str) -> dict:
    soup = BeautifulSoup(html or "", "html.parser")
    links = {
        "linkedin": [],
        "facebook": [],
        "instagram": [],
        "youtube": []
    }

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        low = href.lower()

        if "linkedin.com" in low:
            links["linkedin"].append(href)
        elif "facebook.com" in low:
            links["facebook"].append(href)
        elif "instagram.com" in low:
            links["instagram"].append(href)
        elif "youtube.com" in low or "youtu.be" in low:
            links["youtube"].append(href)

    for key in links:
        links[key] = sorted(list(set(links[key])))

    return links


def detect_keyword_hits(text: str) -> list[str]:
    low = (text or "").lower()
    hits = [kw for kw in EXPORT_KEYWORDS if kw in low]
    return sorted(list(set(hits)))


def detect_page_type(url: str, text: str) -> str:
    low_url = (url or "").lower()
    low_text = (text or "").lower()

    if "contact" in low_url:
        return "contact"
    if "about" in low_url:
        return "about"
    if "product" in low_url or "catalog" in low_url:
        return "product"
    if "blog" in low_url or "news" in low_url:
        return "blog"

    if "contact us" in low_text:
        return "contact"
    if "about us" in low_text:
        return "about"

    return "home"