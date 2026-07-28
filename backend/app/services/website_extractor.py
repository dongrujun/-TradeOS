import requests
from bs4 import BeautifulSoup
import re

def extract_website_info(url):
    """
    提取网页信息，包括公司名、行业、产品、公司简介、联系方式等
    """
    response = requests.get(url)
    soup = BeautifulSoup(response.content, 'html.parser')
    
    # 提取公司名（通过<title>或<h1>标签）
    title = soup.find('title').text if soup.find('title') else ""
    h1 = soup.find('h1').text if soup.find('h1') else ""
    
    # 提取公司简介（查找<p>或其他段落标签中的简介信息）
    about = ""
    for p in soup.find_all('p'):
        text = p.get_text().lower()
        if 'about' in text or 'company' in text:
            about = p.get_text()

    # 提取产品信息（如果有）
    products = ""
    for div in soup.find_all('div'):
        if 'product' in div.get_text().lower():
            products += div.get_text()
    
    # 提取联系方式（邮箱和电话）
    contact_email = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", str(soup))
    contact_phone = re.findall(r"\+?\d[\d -]{8,12}\d", str(soup))  # 简单提取电话格式
    
    return {
        'company_name': title or h1,
        'industry': "toy",  # 假设手动传入行业或通过其他方法获取
        'products': products,
        'company_description': about,
        'contact_email': contact_email,
        'contact_phone': contact_phone
    }