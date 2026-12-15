from __future__ import annotations

import re
from typing import Any
from sqlalchemy import text
from sqlalchemy.orm import Session


BAD_EXACT_NAMES = {
    "contact", "contact us", "about", "about us", "home", "products",
    "product", "oem", "factory", "news", "blog", "certificate",
    "company profile", "profile", "catalog", "en", "cn"
}

BAD_PREFIXES = [
    "contact-", "contact us -", "contact us |", "about us -", "about us |",
    "products -", "product -", "home -", "company profile -"
]

LEGAL_SIGNALS = [
    "co., ltd", "co ltd", "co.,ltd", "co., limited", "company limited",
    "limited", "ltd", "corporation", "corp", "inc", "llc",
    "group", "technology", "manufacturing", "manufacturer",
    "industrial", "industry", "factory"
]

BUSINESS_SIGNALS = [
    "valve", "fluid", "pump", "pipe", "fitting", "control", "machinery",
    "equipment", "auto parts", "electrical", "hardware", "technology"
]

PAGE_WORDS = [
    "contact", "about", "product", "products", "home", "news", "blog",
    "catalog", "category", "profile", "certificate"
]


def clean_spaces(value: str) -> str:
    value = re.sub(r"\s+", " ", value or "").strip()
    value = value.strip(" -_|,.;:/\\")
    return value


def strip_page_prefix(value: str) -> str:
    raw = clean_spaces(value)
    low = raw.lower()

    for prefix in BAD_PREFIXES:
        if low.startswith(prefix):
            raw = raw[len(prefix):]
            return clean_spaces(raw)

    # Contact-South valve CO., LTD. -> South valve CO., LTD.
    raw = re.sub(r"^(contact|about|products?|home)\s*[-|:]\s*", "", raw, flags=re.I)
    return clean_spaces(raw)


def split_title_candidates(value: str) -> list[str]:
    raw = clean_spaces(value)
    if not raw:
        return []

    parts = re.split(r"\s[\-|–|—|]\s|\||_", raw)
    candidates = [clean_spaces(x) for x in parts if clean_spaces(x)]
    candidates.insert(0, raw)

    # 去重
    seen = set()
    result = []
    for item in candidates:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def has_legal_signal(value: str) -> bool:
    low = (value or "").lower()
    return any(x in low for x in LEGAL_SIGNALS)


def has_business_signal(value: str) -> bool:
    low = (value or "").lower()
    return any(x in low for x in BUSINESS_SIGNALS)


def looks_like_sentence(value: str) -> bool:
    value = clean_spaces(value)
    low = value.lower()

    if len(value) > 90:
        return True

    sentence_words = [
        "products include", "specialized in", "we are", "our company",
        "corrosion resistance", "long-term durability", "high-end appearance",
        "main products", "welcome to"
    ]

    return any(x in low for x in sentence_words)


def is_bad_company_name(value: str) -> bool:
    raw = clean_spaces(value)
    low = raw.lower()

    if not raw:
        return True

    if low in BAD_EXACT_NAMES:
        return True

    if len(raw) <= 2:
        return True

    if looks_like_sentence(raw):
        return True

    # 只有栏目词，没有公司/行业信号
    if any(low == w for w in PAGE_WORDS):
        return True

    # 例如 Contact Us / About Us
    if low.replace("-", " ").strip() in BAD_EXACT_NAMES:
        return True

    return False


def score_company_name(value: str) -> tuple[int, list[str]]:
    name = clean_spaces(value)
    notes = []

    if is_bad_company_name(name):
        return 0, ["bad_or_empty_name"]

    score = 40

    if has_legal_signal(name):
        score += 35
        notes.append("has_legal_signal")

    if has_business_signal(name):
        score += 15
        notes.append("has_business_signal")

    if 6 <= len(name) <= 80:
        score += 5
        notes.append("reasonable_length")

    # 英文公司名一般至少两个词
    if len(name.split()) >= 2:
        score += 5
        notes.append("multi_word")

    if looks_like_sentence(name):
        score -= 40
        notes.append("looks_like_sentence")

    score = max(0, min(100, score))
    return score, notes


def normalize_company_name_candidates(candidates: list[tuple[str, str]]) -> dict[str, Any]:
    """
    candidates: [(source, value)]
    """
    scored = []

    for source, value in candidates:
        if not value:
            continue

        value = strip_page_prefix(value)

        for candidate in split_title_candidates(value):
            candidate = strip_page_prefix(candidate)
            score, notes = score_company_name(candidate)

            if score > 0:
                scored.append({
                    "name": candidate,
                    "source": source,
                    "score": score,
                    "notes": notes,
                })

    if not scored:
        return {
            "company_name_raw": candidates[0][1] if candidates else "",
            "company_name_normalized": "",
            "customs_query_name": "",
            "company_name_confidence": 0,
            "company_name_source": "",
            "company_name_guard_status": "needs_manual_review",
            "company_name_guard_notes": "no_valid_company_name",
        }

    scored.sort(key=lambda x: x["score"], reverse=True)
    best = scored[0]

    if best["score"] >= 75:
        status = "customs_ready"
    elif best["score"] >= 55:
        status = "usable_but_review"
    else:
        status = "needs_manual_review"

    return {
        "company_name_raw": candidates[0][1] if candidates else best["name"],
        "company_name_normalized": best["name"],
        "customs_query_name": best["name"] if best["score"] >= 55 else "",
        "company_name_confidence": best["score"],
        "company_name_source": best["source"],
        "company_name_guard_status": status,
        "company_name_guard_notes": ",".join(best["notes"]),
    }


def apply_company_name_guard_for_customer(db: Session, customer_id: int) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1
            c.id,
            c.company_name,
            c.company_name_raw,
            c.company_name_normalized,
            c.customs_query_name,
            c.domain,
            c.website,
            c.ai_summary,
            c.main_products,
            cp.company_name AS profile_company_name,
            cp.ai_summary AS profile_ai_summary,
            cp.main_products AS profile_main_products
        FROM trade_customers c
        LEFT JOIN trade_company_profiles cp ON cp.id = c.company_profile_id
        WHERE c.id=:id
        
    """), {"id": customer_id}).mappings().first()

    if not row:
        raise ValueError(f"customer not found: {customer_id}")

    row = dict(row)

    candidates = [
        ("customer.company_name", row.get("company_name")),
        ("profile.company_name", row.get("profile_company_name")),
        ("customer.company_name_normalized", row.get("company_name_normalized")),
        ("customer.customs_query_name", row.get("customs_query_name")),
    ]

    result = normalize_company_name_candidates(candidates)

    db.execute(text("""
        UPDATE trade_customers
        SET company_name_raw = COALESCE(NULLIF(company_name_raw, ''), :company_name_raw),
            company_name_normalized = :company_name_normalized,
            customs_query_name = :customs_query_name,
            company_name_confidence = :company_name_confidence,
            company_name_source = :company_name_source,
            company_name_guard_status = :company_name_guard_status,
            company_name_guard_notes = :company_name_guard_notes,
            updated_at = GETDATE()
        WHERE id=:id
    """), {
        "id": customer_id,
        **result,
    })
    db.commit()

    result["customer_id"] = customer_id
    return result


def apply_company_name_guard_for_profile(db: Session, company_profile_id: int) -> dict[str, Any]:
    row = db.execute(text("""
        SELECT TOP 1
            id,
            company_name,
            company_name_raw,
            company_name_normalized,
            customs_query_name,
            domain,
            official_site_url,
            ai_summary,
            main_products
        FROM trade_company_profiles
        WHERE id=:id
        
    """), {"id": company_profile_id}).mappings().first()

    if not row:
        raise ValueError(f"company_profile not found: {company_profile_id}")

    row = dict(row)

    candidates = [
        ("profile.company_name", row.get("company_name")),
        ("profile.company_name_normalized", row.get("company_name_normalized")),
        ("profile.customs_query_name", row.get("customs_query_name")),
    ]

    result = normalize_company_name_candidates(candidates)

    db.execute(text("""
        UPDATE trade_company_profiles
        SET company_name_raw = COALESCE(NULLIF(company_name_raw, ''), :company_name_raw),
            company_name_normalized = :company_name_normalized,
            customs_query_name = :customs_query_name,
            company_name_confidence = :company_name_confidence,
            company_name_source = :company_name_source,
            company_name_guard_status = :company_name_guard_status,
            company_name_guard_notes = :company_name_guard_notes,
            updated_at = GETDATE()
        WHERE id=:id
    """), {
        "id": company_profile_id,
        **result,
    })
    db.commit()

    result["company_profile_id"] = company_profile_id
    return result
