
from __future__ import annotations



import re

from typing import Any, Iterable





COMPANY_HINT_RE = re.compile(

    r"(co\.?\s*,?\s*ltd|co\.?\s*ltd|company|limited|inc\.?|corp\.?|llc|group|"

    r"有限公司|集团|科技|设备|机械|能源|电气|实业|股份|工厂|厂)",

    re.IGNORECASE,

)



GENERIC_COMPANY_RE = re.compile(

    r"(suppliers?|manufacturers?|factory|china|exporter|producer|wholesale)",

    re.IGNORECASE,

)





def safe_str(value: Any) -> str:

    if value is None:

        return ""

    return str(value).strip()





def has_chinese(text: str) -> bool:

    return bool(re.search(r"[\u4e00-\u9fff]", safe_str(text)))





def normalize_whitespace(text: str) -> str:

    text = safe_str(text)

    text = text.replace("\u200b", " ")

    text = re.sub(r"\s+", " ", text)

    return text.strip()





def split_title_candidates(text: str) -> list[str]:

    text = normalize_whitespace(text)

    if not text:

        return []



    parts = re.split(r"\s*[|｜]\s*|\s+[-—–]\s+", text)

    result = []

    for part in parts:

        part = normalize_whitespace(part)

        if part:

            result.append(part)

    return result or [text]





def score_company_candidate(text: str) -> int:

    text_norm = normalize_whitespace(text)

    if not text_norm:

        return -999



    score = 0

    length = len(text_norm)



    if COMPANY_HINT_RE.search(text_norm):

        score += 8



    if GENERIC_COMPANY_RE.search(text_norm):

        score -= 3



    if has_chinese(text_norm):

        score += 2



    if 6 <= length <= 48:

        score += 4

    elif 49 <= length <= 80:

        score += 1

    elif length > 100:

        score -= 5



    if "," in text_norm and length > 60:

        score -= 2



    return score





def normalize_company_name(raw_name: Any, fallback: str = "贵司") -> str:

    raw_name = normalize_whitespace(raw_name)

    if not raw_name:

        return fallback



    candidates = split_title_candidates(raw_name)

    if not candidates:

        return fallback



    best = max(candidates, key=score_company_candidate)

    best = normalize_whitespace(best)



    best = re.sub(r"^(China|Quality)\s+", "", best, flags=re.IGNORECASE).strip()

    best = re.sub(r"\s{2,}", " ", best).strip(" -|｜")



    if not best:

        return fallback



    return best





def normalize_subject_company_name(company_name: str, limit: int = 42) -> str:

    company_name = normalize_whitespace(company_name)

    if len(company_name) <= limit:

        return company_name

    return company_name[:limit].rstrip(" ,，、；;") + "..."





INDUSTRY_MAP = {

    "manufacturing": "制造业",

    "manufacturer": "制造业",

    "industrial": "工业制造",

    "machinery": "机械设备",

    "electronics": "电子行业",

    "electrical": "电气行业",

    "energy": "能源行业",

    "new energy": "新能源",

    "agriculture": "农业",

    "chemical": "化工行业",

    "construction": "建筑建材",

    "textile": "纺织行业",

    "hardware": "五金行业",

    "furniture": "家具行业",

    "auto parts": "汽配行业",

}





COUNTRY_MAP = {

    "china": "中国",

    "united states": "美国",

    "usa": "美国",

    "uk": "英国",

    "united kingdom": "英国",

    "germany": "德国",

    "france": "法国",

    "italy": "意大利",

    "spain": "西班牙",

    "india": "印度",

    "japan": "日本",

    "korea": "韩国",

    "south korea": "韩国",

    "russia": "俄罗斯",

    "brazil": "巴西",

    "turkey": "土耳其",

    "vietnam": "越南",

    "indonesia": "印度尼西亚",

    "thailand": "泰国",

}





def normalize_industry(raw_industry: Any, fallback: str = "相关行业") -> str:

    text = normalize_whitespace(raw_industry)

    if not text:

        return fallback

    low = text.lower()

    return INDUSTRY_MAP.get(low, text)





def normalize_country(raw_country: Any, fallback: str = "海外市场") -> str:

    text = normalize_whitespace(raw_country)

    if not text:

        return fallback

    low = text.lower()

    return COUNTRY_MAP.get(low, text)





def _split_products(raw_products: str) -> list[str]:

    if not raw_products:

        return []



    parts = re.split(r"[,\n/|｜、；;]+", raw_products)

    result = []

    seen = set()



    for part in parts:

        item = normalize_whitespace(part).strip(".")

        if not item:

            continue

        low = item.lower()

        if low in seen:

            continue

        seen.add(low)

        result.append(item)



    return result





def normalize_main_products(raw_products: Any, max_items: int = 5) -> tuple[str, str, list[str]]:

    raw_products = normalize_whitespace(raw_products)

    if not raw_products:

        return "", "", []



    items = _split_products(raw_products)

    if not items:

        return raw_products, raw_products, [raw_products]



    short_items = items[:max_items]

    short_text = "、".join(short_items)

    full_text = "、".join(items)



    return full_text, short_text, items





def infer_company_type_text(*texts: str) -> str:

    blob = " ".join([normalize_whitespace(x).lower() for x in texts if normalize_whitespace(x)])



    if any(x in blob for x in ["factory", "manufacturer", "制造", "工厂", "oem", "odm"]):

        return "制造型企业"

    if any(x in blob for x in ["supplier", "exporter", "trading"]):

        return "供应链/贸易型企业"

    return "相关行业企业"





def build_company_summary_zh(

    *,

    company_name: str,

    industry_zh: str,

    main_products_short: str,

    ai_summary_raw: str = "",

    company_type_text: str = "",

) -> str:

    company_name = normalize_whitespace(company_name) or "该企业"

    industry_zh = normalize_whitespace(industry_zh) or "相关行业"

    main_products_short = normalize_whitespace(main_products_short)

    ai_summary_raw = normalize_whitespace(ai_summary_raw)

    company_type_text = normalize_whitespace(company_type_text) or "相关行业企业"



    if main_products_short:

        return f"{company_name}目前更偏向{company_type_text}，主营方向集中在{main_products_short}，适合围绕具体产品线去拆解海外客户开发路径"

    if ai_summary_raw:

        return f"{company_name}目前属于{industry_zh}方向的{company_type_text}，可以继续围绕其现有业务方向判断海外客户开发切入口"

    return f"{company_name}目前属于{industry_zh}方向的{company_type_text}，适合先基于产品和市场定位去做客户开发判断"





def merge_pain_points(default_points: Iterable[str], extra_points: Iterable[str] | None = None) -> list[str]:

    result = []

    seen = set()



    for group in [default_points or [], extra_points or []]:

        for item in group:

            text = normalize_whitespace(item)

            if not text:

                continue

            if text in seen:

                continue

            seen.add(text)

            result.append(text)



    return result





def derive_extra_pain_points(

    *,

    has_email: bool,

    has_website: bool,

    score: Any = None,

) -> list[str]:

    points = []



    if not has_email:

        points.append("公开联系入口偏弱，后续触达链路可能不稳定")



    if not has_website:

        points.append("线上承接信息不足，客户筛选和判断成本偏高")



    try:

        score_num = int(score) if score is not None else None

    except Exception:

        score_num = None



    if score_num is not None and score_num >= 80:

        points.append("具备一定潜力，但更需要优先级清晰的首轮触达策略")



    return points

