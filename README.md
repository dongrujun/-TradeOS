# 铲子 TradeOS

面向外贸团队的开源客户发现与销售执行系统。

TradeOS 以“企业大脑”为统一知识基座，把海外买家发现、客户资产沉淀、CRM 跟进、开发信生成、团队协作和 WhatsApp 触达串成一个工作台。

## 核心模块

- **客户发现**：根据产品、目标国家和买家类型生成搜索策略，发现海外企业独立站。
- **客户资产中台**：客户发现完成后自动落库，按日期批次、来源、联系方式和负责人统一管理。
- **CRM 客户池**：记录开发阶段、负责人、互动记录和下一步动作。
- **企业大脑**：统一管理企业资料、产品与解决方案、目标市场、客户画像、优势证据和成交规则。
- **营销话术 Agent**：基于企业大脑生成开发邮件、WhatsApp、LinkedIn 和展会邀约话术。
- **开发任务与邮件**：生成、审核、发送并追踪外贸开发任务。
- **团队协作与数据看板**：管理成员、任务和业务数据。

## 数据流

```text
企业大脑
   ├── 客户发现：决定找谁、搜什么、排除什么
   ├── 客户判断：判断企业与产品是否匹配
   ├── 邮件生成：提供真实产品、优势、案例和成交条件
   └── CRM 跟进：提供统一的销售依据

客户发现
   → 官网搜索与抓取
   → 内容解析与 AI 判断
   → 客户资料自动落库
   → 客户资产中台
   → CRM / 开发任务 / WhatsApp
```

## 技术栈

- 后端：FastAPI、SQLAlchemy、MySQL
- 前端：Vue 3 CDN 版、原生 JavaScript、CSS
- AI：兼容 OpenAI API 协议的模型服务，默认示例为 DeepSeek
- 搜索与抓取：Bright Data、Apify、DataForSEO 等可选服务
- 部署：Docker Compose，或 Nginx + systemd

## 快速启动

### 1. 准备环境变量

```bash
cp backend/.env.example backend/.env
```

至少设置：

```env
DB_PASSWORD=请设置数据库密码
SECRET_KEY=请生成随机密钥
TEAM_AUTH_SECRET=请生成另一条随机密钥
```

需要 AI 和搜索能力时，再配置对应 API Key。

### 2. Docker Compose 启动

```bash
docker compose up -d --build
```

打开：

```text
http://localhost:8080
```

后端健康检查：

```text
http://localhost:8080/health
```

### 3. 创建首个账号

Docker 环境：

```bash
docker compose exec backend python scripts/create_admin.py \
  --username admin \
  --password '请替换为强密码' \
  --display-name 管理员
```

手工部署：

```bash
cd backend
PYTHONPATH=. python scripts/create_admin.py \
  --username admin \
  --password '请替换为强密码' \
  --display-name 管理员
```

更完整的安装说明见 [docs/deployment.md](docs/deployment.md)。

## 项目结构

```text
chanzi-tradeos/
├── backend/              FastAPI 后端
│   ├── app/
│   │   ├── core/         配置、数据库、鉴权
│   │   ├── models/       数据模型
│   │   ├── routers/      API 路由
│   │   ├── services/     客户发现、解析、CRM、情报服务
│   │   └── modules/      邮件与营销内容工作流
│   ├── scripts/          初始化、修复和维护脚本
│   └── tests/            自动化测试
├── frontend/             TradeOS Web 工作台
├── database/schema.sql   无业务数据的数据库结构
├── deploy/               Nginx 与 systemd 示例
├── docs/                 架构与部署文档
├── scripts/              本地检查和发布脚本
└── docker-compose.yml
```

## 企业大脑

运行时企业资料默认保存到：

```text
backend/data/business_profile.json
```

模板位于：

```text
backend/app/config/agent/business_profile.example.json
```

生产环境建议通过 `BUSINESS_PROFILE_PATH` 指向持久化目录。

## 安全说明

- 仓库不包含生产数据库、客户资料、API Key、OAuth 凭证或邮件令牌。
- 生产环境必须设置 `SECRET_KEY` 或 `TEAM_AUTH_SECRET`。
- `backend/.env`、运行时企业资料、日志、导出文件和数据库文件均被 `.gitignore` 排除。
- 当前鉴权层兼容旧版 SHA-256 密码，新创建密码使用 PBKDF2-SHA256。

## 开发检查

```bash
./scripts/check.sh
```

## 许可证

Apache License 2.0。详见 [LICENSE](LICENSE)。

<!-- TRADEOS_PERMISSION_START -->

## 项目使命

铲子 TradeOS 是一套面向中小外贸企业的 AI 客户开发与销售协同系统。

本项目希望帮助中小企业在 Agent 时代真正使用 AI 能力，将企业资料、产品知识、目标市场和营销规则作为统一数据基座，连接客户发现、客户资产、CRM、开发信、营销触达和团队协作。

项目由 **外贸金铲子** 自主研发，核心目标是帮助企业减少重复劳动和不必要的软件开支，让更多企业以更低成本获得真正可用的 Agent 能力。

## 使用权限

本项目采用 **源码开放、企业内部免费使用、禁止未经授权商业化** 的授权方式。

允许：

- 学习、研究和修改代码；
- 个人及企业内部免费部署；
- 使用本系统服务自身企业的客户开发和营销工作。

未经授权禁止：

- 倒卖源代码或安装包；
- 收费部署、收费定制或收费交付；
- 包装成 SaaS、白标产品或其他商业 Agent；
- 删除作者署名、版权声明或代码水印；
- 将本项目用于商业投标或客户项目验收。

本项目不是 OSI 定义下的开源软件，更准确的定位是 **源码开放项目**。

完整许可条款请阅读 [LICENSE](LICENSE)，项目说明请阅读 [NOTICE.md](NOTICE.md)。

商业授权及合作联系：

- 微信：17767212103
- 联系人：外贸金铲子

> v0.1.0 按照其发布时附带的 Apache License 2.0 提供；v0.1.1 及后续明确标注的版本适用新的源码开放许可协议。

<!-- TRADEOS_PERMISSION_END -->
