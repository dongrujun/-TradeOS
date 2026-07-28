import random
from urllib.parse import urljoin
from sqlalchemy.orm import Session

# 长尾词降维策略
long_tail_dict = {
    "光伏支架": ["地桩", "地螺丝", "压块", "光伏支架支撑系统", "太阳能支架"],
    "改性塑料": ["PVC复合颗粒", "塑料粒料", "热塑性弹性体", "PVC合金颗粒", "高分子改性材料"],
    # 其他行业的长尾词映射可以继续扩展
}

DEEP_SCRAPE_PATHS = [
    "/contact", "/contact-us", "/about", "/about-us", "/company-profile", "/company"
]

def generate_long_tail(user_input):
    """根据用户输入生成长尾关键词"""
    return long_tail_dict.get(user_input, [user_input])  # 默认使用原始词

def generate_pagination_offset():
    """生成一个随机分页偏移值，在30到100之间"""
    return random.randint(30, 100)

def generate_negative_constraints():
    """生成反向过滤条件"""
    return "-listed -ranking -top10 -wikipedia -news -association -portal -billion"

def generate_search_query(user_input):
    """生成最终搜索查询指令"""
    # 获取长尾词
    long_tail_words = generate_long_tail(user_input)
    
    # 构建基本查询
    base_query = f'"{user_input}" ' + ' OR '.join([f'"{word}"' for word in long_tail_words])
    
    # 添加反向过滤条件
    exclusion_query = generate_negative_constraints()
    
    # 设置分页偏移
    pagination_offset = generate_pagination_offset()
    
    # 拼接最终查询
    final_query = f"{base_query} {exclusion_query} start_index={pagination_offset}"
    
    return final_query

def _normalize_domain(value: str | None) -> str:
    """标准化域名"""
    if not value:
        return ""
    value = value.strip().lower()
    if value.startswith("http://") or value.startswith("https://"):
        host = urlparse(value).netloc.lower()
    else:
        host = value
    return host.replace("www.", "").strip().strip("/")

def _build_deep_scrape_urls(base_url: str) -> list[str]:
    """生成深度抓取的 URL 列表"""
    urls = []
    for path in DEEP_SCRAPE_PATHS:
        target = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
        if target not in urls:
            urls.append(target)
    return urls

def discover_and_process_website(url: str, session: Session):
    """抓取网站并处理数据"""
    domain = _normalize_domain(url)
    
    # 执行深度抓取 URL 生成
    deep_urls = _build_deep_scrape_urls(url)

    # 执行页面抓取和解析
    for deep_url in deep_urls:
        raw_page = fetch_and_save_page(deep_url)  # 使用 fetch_service 获取页面内容
        parsed_data = parse_raw_page_and_save(raw_page)  # 使用 parse_service 解析页面

        # 检查是否符合制造证据
        if any(keyword in parsed_data for keyword in ["annual output", "workshop", "MOQ", "Direct Factory"]):
            # 如果找到制造证据，合并公司信息
            company_profile = merge_company_by_domain(domain, parsed_data)
            # 从公司信息构建客户
            build_customer_from_company(company_profile, session)

        # 保存发现的站点数据
        new_website = DiscoveredWebsite(domain=domain, url=deep_url, data=parsed_data)
        session.add(new_website)
        session.commit()