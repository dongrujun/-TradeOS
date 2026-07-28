# 部署说明

## Docker Compose

```bash
cp backend/.env.example backend/.env
docker compose up -d --build
```

默认端口：

- Web：`8080`
- MySQL：仅容器内部访问
- 后端：仅容器内部访问

数据库会在第一次启动时自动导入 `database/schema.sql`。

## 手工部署

### 后端

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8010
```

### 数据库

```bash
mysql -u root -p -e 'CREATE DATABASE tradeos CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;'
mysql -u root -p tradeos < database/schema.sql
```

### 前端

将 `frontend/` 作为 Nginx 静态目录，并把 `/api/`、`/health`、`/db-check` 反向代理到 FastAPI。

参考：

- `deploy/nginx.conf.example`
- `deploy/tradeos.service.example`

## 必填配置

```env
APP_ENV=production
APP_PUBLIC_BASE_URL=https://your-domain.example
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=tradeos
DB_PASSWORD=strong-password
DB_NAME=tradeos
SECRET_KEY=random-secret
TEAM_AUTH_SECRET=another-random-secret
CORS_ORIGINS=https://your-domain.example
```

生成随机密钥：

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```
