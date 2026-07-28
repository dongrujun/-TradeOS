# 系统架构

## 1. 工作台层

前端以 `frontend/index.html` 为统一入口，通过 `stage=workspace&tab=<module>` 在同一工作台中切换模块。

主要 Tab：

- `agent`：客户发现
- `dashboard`：客户资产中台
- `crm`：CRM 客户池
- `brain`：企业大脑

旧的 `crm.html`、`business-profile.html` 等文件作为兼容入口保留，最终会进入统一工作台。

## 2. API 层

FastAPI 在 `backend/app/main.py` 中注册路由。业务逻辑下沉到 `services/` 和 `modules/`，避免把大型查询和生成逻辑堆在路由文件中。

## 3. 企业大脑

企业大脑是系统统一知识源，包含：

1. 营销话术 Agent
2. 企业资料
3. 产品与解决方案
4. 目标市场与客户画像
5. 优势、证据与成交规则

客户发现和营销内容生成都通过 `business_profile_manager.py` 读取同一份数据。

## 4. 客户生命周期

```text
DiscoveryTask
  → DiscoveredWebsite
  → RawPage / ParsedPage
  → CompanyProfile
  → Customer
  → CustomerInteraction / OutreachTask / EmailEvent
```

客户发现后自动沉淀到客户资产中台，不需要人工再次“加入客户池”。

## 5. 外部服务

外部服务均通过环境变量配置：

- LLM / DeepSeek-compatible API
- Bright Data
- Apify
- DataForSEO
- Google OAuth / Gmail
- WhatsApp Business API

未配置的服务不会被写入仓库，也不应在代码中硬编码。
