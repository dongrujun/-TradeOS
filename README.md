# HX TradeOS

宏翔外贸客户增长工作台。对接宏翔 ERP 客户主数据，把海外买家发现、客户资产、CRM 跟进、开发任务、团队协作和 WhatsApp 触达收进同一套界面。

## 核心模块

- **客户发现**：按产品、目标国家和买家类型搜索海外企业站点。
- **客户资产中台**：发现结果落库，按批次、来源、联系方式和负责人管理。
- **CRM 客户池**：开发阶段、负责人、互动记录与下一步动作。
- **ERP 客户**：从宏翔 ERP 拉取只读客户缓存，供本工作台查询与同步。
- **企业大脑**：企业资料、产品方案、目标市场、客户画像与成交规则。
- **开发任务与邮件**：生成、审核、发送并追踪开发任务。
- **团队协作与数据看板**：成员、任务与业务数据。

## 技术栈（本机版）

- 后端：FastAPI、SQLAlchemy、**SQL Server**
- 前端：**原生 JavaScript + 静态 HTML/CSS**（无 Vue、无 CDN）
- 图表：本地 `assets/vendor/echarts.min.js`（仅数据看板）
- AI：兼容 OpenAI API 协议的模型服务（可选）
- 本机启动：`start-local.ps1`（默认 `http://127.0.0.1:8010`）

## 快速启动（Windows / SQL Server）

```powershell
cd d:\TradeOS
copy backend\.env.example backend\.env   # 首次
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

- 入口：`http://127.0.0.1:8010/entry.html`
- 登录：`/login.html`
- 工作台：`/index.html?stage=workspace&tab=agent`
- 健康检查：`/health`
- 本机账号（若已创建）：`admin` / `Admin@12345`

## 说明

本仓库为宏翔内部维护的 **HX TradeOS**。许可见 [LICENSE](LICENSE)。