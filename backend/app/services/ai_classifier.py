import openai

openai.api_key = 'your-deepseek-api-key'

def classify_website_info_and_complete_fields(company_name, industry, products, description, contact_email, contact_phone):
    """
    使用DeepSeek API 或 OpenAI API 来判断网站是否为外贸公司官网，并补全字段
    """
    prompt = f"""
    Company Name: {company_name}
    Industry: {industry}
    Products: {products}
    Description: {description}
    Contact Email: {contact_email if contact_email else 'Not available'}
    Contact Phone: {contact_phone if contact_phone else 'Not available'}

    Is this website a valid foreign trade company? If yes, complete the missing fields (Industry, Products, Contact Information) and answer 'Yes' or 'No'.
    """
    
    response = openai.Completion.create(
        engine="text-davinci-003",  # 使用OpenAI模型，也可以使用DeepSeek的API
        prompt=prompt,
        max_tokens=150,
        temperature=0.0
    )

    return response.choices[0].text.strip()  # 返回 "Yes" 或 "No"