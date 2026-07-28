from typing import Any


COUNTRY_ZH_MAP = {
    "china": "中国",
    "united states": "美国",
    "usa": "美国",
    "uk": "英国",
    "united kingdom": "英国",
    "germany": "德国",
    "france": "法国",
    "italy": "意大利",
    "spain": "西班牙",
    "russia": "俄罗斯",
    "india": "印度",
    "japan": "日本",
    "korea": "韩国",
    "south korea": "韩国",
    "singapore": "新加坡",
    "vietnam": "越南",
    "thailand": "泰国",
    "indonesia": "印度尼西亚",
    "malaysia": "马来西亚",
    "philippines": "菲律宾",
    "brazil": "巴西",
    "mexico": "墨西哥",
    "turkey": "土耳其",
    "saudi arabia": "沙特阿拉伯",
    "uae": "阿联酋",
    "united arab emirates": "阿联酋",
}


INDUSTRY_ZH_MAP = {
    "manufacturing": "制造业",
    "manufacturer": "制造商",
    "factory": "工厂",
    "supplier": "供应商",
    "trading": "贸易",
    "trader": "贸易商",
    "machinery": "机械设备",
    "generator": "发电机",
    "diesel generator": "柴油发电机",
    "power equipment": "电力设备",
    "energy": "能源",
}


PRIORITY_ZH_MAP = {
    "high": "高优先级",
    "medium": "中优先级",
    "low": "低优先级",
    "normal": "普通",
}


COMPANY_TYPE_ZH_MAP = {
    "factory": "工厂",
    "manufacturer": "制造商",
    "supplier": "供应商",
    "trader": "贸易商",
    "trading company": "贸易公司",
    "brand": "品牌方",
    "service": "服务商",
}


def _norm(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()


def map_country_zh(country: Any) -> str | None:
    key = _norm(country)
    if not key:
        return None
    return COUNTRY_ZH_MAP.get(key, str(country).strip())


def map_industry_zh(industry: Any) -> str | None:
    key = _norm(industry)
    if not key:
        return None
    return INDUSTRY_ZH_MAP.get(key, str(industry).strip())


def map_priority_zh(priority: Any) -> str | None:
    key = _norm(priority)
    if not key:
        return None
    return PRIORITY_ZH_MAP.get(key, str(priority).strip())


def map_company_type_zh(company_type: Any) -> str | None:
    key = _norm(company_type)
    if not key:
        return None
    return COMPANY_TYPE_ZH_MAP.get(key, str(company_type).strip())


def build_customer_display_fields(item: dict) -> dict:
    country = item.get("country")
    industry = item.get("industry")
    priority = item.get("priority")
    company_type = item.get("company_type")

    item["country_zh"] = map_country_zh(country)
    item["industry_zh"] = map_industry_zh(industry)
    item["priority_zh"] = map_priority_zh(priority)
    item["company_type_zh"] = map_company_type_zh(company_type)

    return item