import re


PRODUCT_KEYWORDS = [
    "diesel generator",
    "gas generator",
    "generator set",
    "genset",
    "diesel engine",
    "silent generator",
    "power generator",
    "alternator",
    "lighting tower",
    "welding generator",
]

BUSINESS_KEYWORDS = [
    "manufacturer",
    "factory",
    "supplier",
    "exporter",
    "trading company",
    "oem",
    "odm",
]


def normalize_text(text: str) -> str:
    text = text or ""
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_main_products(text: str, title: str = "") -> list[str]:
    combined = f"{title} {text}".lower()
    found = []

    for keyword in PRODUCT_KEYWORDS:
        if keyword in combined:
            found.append(keyword)

    return sorted(list(set(found)))


def extract_product_keywords(text: str, title: str = "") -> list[str]:
    return extract_main_products(text, title)


def extract_main_business(text: str, title: str = "") -> str:
    combined = normalize_text(f"{title} {text}")
    low = combined.lower()

    found = []
    for keyword in BUSINESS_KEYWORDS:
        if keyword in low:
            found.append(keyword)

    if not found:
        return ""

    return ", ".join(sorted(list(set(found))))[:255]


def extract_oem_odm_supported(text: str) -> str:
    low = (text or "").lower()

    has_oem = "oem" in low
    has_odm = "odm" in low

    if has_oem and has_odm:
        return "OEM/ODM"
    if has_oem:
        return "OEM"
    if has_odm:
        return "ODM"

    return ""


def extract_about_summary(text: str, title: str = "") -> str:
    """
    从正文前部裁一段相对干净的公司简介
    """
    combined = normalize_text(f"{title}. {text}")
    if not combined:
        return ""

    return combined[:1200]


def infer_company_type(text: str, title: str = "") -> str:
    low = f"{title} {text}".lower()

    if "factory" in low or "manufacturer" in low:
        return "factory"
    if "supplier" in low:
        return "supplier"
    if "trading company" in low:
        return "trader"
    if "brand" in low:
        return "brand"

    return "unknown"


def infer_rule_based_pain_points(
    text: str,
    emails: list[str] | None = None,
    phones: list[str] | None = None,
    linkedin_url: str = "",
) -> str:
    """
    先做规则版痛点，不上 AI。
    """
    emails = emails or []
    phones = phones or []

    low = (text or "").lower()
    pains = []

    if ("oem" in low or "odm" in low) and not emails:
        pains.append("有OEM/ODM信号，但官网公开邮箱较弱")

    if emails and len(emails) == 1 and emails[0].startswith(("info@", "sales@", "marketing@", "service@")):
        pains.append("联系方式偏通用邮箱，缺具体负责人")

    if not phones:
        pains.append("官网缺少明确电话信息")

    if not linkedin_url:
        pains.append("缺少明确LinkedIn承接入口")

    if "contact" in low and "whatsapp" not in low and "wechat" not in low:
        pains.append("联系入口存在，但即时沟通路径偏弱")

    if not pains:
        pains.append("官网基础信息较完整，但仍需判断是否有明确业务负责人")

    return "；".join(pains)[:1000]


def build_rule_based_ai_summary(
    company_name: str,
    main_products: list[str] | None = None,
    company_type: str = "",
    main_business: str = "",
) -> str:
    main_products = main_products or []

    product_part = "、".join(main_products[:5]) if main_products else "产品信息待补充"

    type_map = {
        "factory": "制造型企业",
        "supplier": "供应型企业",
        "trader": "贸易型企业",
        "brand": "品牌型企业",
        "unknown": "类型待判断企业",
    }

    type_text = type_map.get(company_type or "unknown", "类型待判断企业")

    summary = f"{company_name or '该公司'}为{type_text}，主营方向包括{product_part}"
    if main_business:
        summary += f"，页面信号显示其具备{main_business}相关特征"

    return summary[:500]