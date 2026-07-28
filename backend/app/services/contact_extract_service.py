import re


ROLE_PATTERNS = [
    r"sales manager",
    r"export manager",
    r"general manager",
    r"marketing manager",
    r"contact person",
    r"director",
    r"ceo",
    r"founder",
    r"manager",
    r"sales director",
    r"business manager",
    r"export director",
]


def normalize_text(text: str) -> str:
    text = text or ""
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_name(name: str) -> str:
    name = normalize_text(name)
    name = re.sub(r"^(mr|ms|mrs|miss)\.?\s+", "", name, flags=re.IGNORECASE)
    name = name.strip(" :,-|")
    return name[:100]


def clean_role(role: str) -> str:
    role = normalize_text(role)
    role = role.strip(" :,-|")
    return role[:100]


def looks_like_person_name(name: str) -> bool:
    name = clean_name(name)
    if not name:
        return False

    # 排除明显不是人名的词
    bad_keywords = [
        "company",
        "generator",
        "diesel",
        "factory",
        "supplier",
        "manufacturer",
        "homepage",
        "contact us",
        "about us",
        "china",
        "ltd",
        "co.",
        "limited",
    ]
    low = name.lower()
    if any(k in low for k in bad_keywords):
        return False

    # 英文人名，2~4个单词，每个首字母大写更可信
    if re.fullmatch(r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}", name):
        return True

    # 支持全大写姓名
    if re.fullmatch(r"[A-Z]{2,}(?:\s+[A-Z]{2,}){0,3}", name):
        return True

    return False


def match_role(role: str) -> bool:
    low = (role or "").lower()
    return any(re.search(pattern, low) for pattern in ROLE_PATTERNS)


def extract_contact_name_and_role(text: str) -> dict:
    """
    从正文中尽量抽联系人与职位。
    优先命中：
    - Sales Manager: David Chen
    - Contact Person: Allen Liu
    - Mr. David Chen
    - David Chen, Sales Manager
    """
    text = normalize_text(text)

    results = []

    patterns = [
        # Sales Manager: David Chen
        r"(?P<role>[A-Za-z ]{3,40})\s*[:\-]\s*(?P<name>(?:Mr|Ms|Mrs|Miss)\.?\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}",
        # David Chen, Sales Manager
        r"(?P<name>(?:Mr|Ms|Mrs|Miss)\.?\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\s*,\s*(?P<role>[A-Za-z ]{3,40})",
        # Contact: David Chen
        r"(?:contact|attn|attention|person in charge)\s*[:\-]\s*(?P<name>(?:Mr|Ms|Mrs|Miss)\.?\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}",
        # Mr. David Chen
        r"(?P<name>(?:Mr|Ms|Mrs|Miss)\.?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})",
    ]

    for pattern in patterns:
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            name = clean_name(m.groupdict().get("name", "") or "")
            role = clean_role(m.groupdict().get("role", "") or "")

            if name and not looks_like_person_name(name):
                continue

            if role and not match_role(role):
                role = ""

            if name:
                results.append({
                    "contact_name": name,
                    "contact_role": role,
                    "confidence": 80 if role else 60,
                })

    # 去重，优先有 role 的
    if results:
        results = sorted(
            results,
            key=lambda x: (x["contact_role"] == "", -x["confidence"])
        )
        best = results[0]
        return {
            "contact_name": best["contact_name"],
            "contact_role": best["contact_role"],
            "confidence": best["confidence"],
        }

    return {
        "contact_name": "",
        "contact_role": "",
        "confidence": 0,
    }


def infer_role_from_email(email: str) -> str:
    email = (email or "").lower()

    if not email:
        return ""

    if "sales" in email:
        return "Sales Manager"
    if "export" in email:
        return "Export Manager"
    if "marketing" in email:
        return "Marketing Manager"
    if "service" in email:
        return "Service Manager"
    if "info" in email:
        return "General Contact"

    return ""


def infer_name_from_email(email: str) -> str:
    """
    仅在邮箱前缀明显像人名时尝试猜测。
    比如 david.chen@xxx.com -> David Chen
    """
    email = (email or "").strip()
    if "@" not in email:
        return ""

    prefix = email.split("@", 1)[0].lower()

    # 排除通用前缀
    generic_prefixes = {
        "info", "sales", "marketing", "service", "admin",
        "support", "contact", "generator", "office",
    }
    if prefix in generic_prefixes:
        return ""

    # david.chen / john_smith / allen-liu
    parts = re.split(r"[._\-]", prefix)
    parts = [p for p in parts if p and p.isalpha() and 2 <= len(p) <= 20]

    if 1 <= len(parts) <= 3:
        name = " ".join(x.capitalize() for x in parts)
        if looks_like_person_name(name):
            return name

    return ""


def extract_best_contact(text: str, emails: list[str] | None = None) -> dict:
    """
    规则优先：
    1. 文本直接命中人名+职位
    2. 文本命中人名
    3. 邮箱推断职位
    4. 邮箱推断人名
    """
    emails = emails or []

    direct = extract_contact_name_and_role(text)
    if direct["contact_name"] or direct["contact_role"]:
        return direct

    for email in emails:
        inferred_name = infer_name_from_email(email)
        inferred_role = infer_role_from_email(email)
        if inferred_name or inferred_role:
            return {
                "contact_name": inferred_name,
                "contact_role": inferred_role,
                "confidence": 40,
            }

    return {
        "contact_name": "",
        "contact_role": "",
        "confidence": 0,
    }