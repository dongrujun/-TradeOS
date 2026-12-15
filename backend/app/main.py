from app.routers.whatsapp_router import router as whatsapp_router
"""
[FILE ROLE NOTE] 应用主入口
功能: FastAPI 启动入口。负责挂载中间件、注册路由、做启动阶段初始化。出现“接口全挂 / 路由不存在 / 服务启动失败”时先看它。
调用方: systemd/uvicorn 通过 app.main:app 启动
依赖: 依赖 config、database、logger 以及各 routers
删除建议: 不能删；删了服务无法启动
"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.core.logger import logger
from app.core.database import engine, legacy_db_ping
from app.core.enterprise_db import enterprise_mode_enabled, resolve_request_company

from app.routers.crawl import router as crawl_router
from app.routers.parse import router as parse_router
from app.routers.companies import router as companies_router
from app.routers.customers import router as customers_router
from app.routers.discovery import router as discovery_router
from app.routers.discovery_settings_router import router as discovery_settings_router
from app.routers.agent import router as agent_router
from app.api.routes.api_routes import router as task_router
from app.routers.agent_command import router as agent_command_router
from app.routers.customer_contact import router as customer_contact_router
from app.routers.mail_account_router import router as mail_account_router
from app.routers.outreach_task_router import router as outreach_task_router
from app.routers.google_oauth_router import router as google_oauth_router
from app.routers.crm_router import router as crm_router
from app.routers.dashboard_router import router as dashboard_router
from app.routers.email_tracking_router import router as email_tracking_router
from app.routers.customer_update_router import router as customer_update_router
from app.routers.customer_action_router import router as customer_action_router
from app.routers.team_router import router as team_router
from app.routers.auth_router import router as auth_router
from app.routers.marketing_signal_router import router as marketing_signal_router
from app.routers.company_intelligence_router import router as company_intelligence_router
from app.routers.trade_bol_router import router as trade_bol_router
from app.routers.business_profile_router import router as business_profile_router
from app.routers.erp_sync_router import router as erp_sync_router


from app.modules.outreach.router import router as outreach_router


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS or ["*"],
    allow_credentials="*" not in (settings.CORS_ORIGINS or ["*"]),
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.middleware.embed_context import EmbedContextMiddleware  # noqa: E402
from app.middleware.ai_upstream import AiUpstreamProxyMiddleware  # noqa: E402

app.add_middleware(EmbedContextMiddleware)
# Outermost for matching AI routes: Linux edge → Windows worker
app.add_middleware(AiUpstreamProxyMiddleware)


app.include_router(whatsapp_router)
app.include_router(crawl_router, prefix="/api")
app.include_router(parse_router, prefix="/api")
app.include_router(companies_router, prefix="/api")
app.include_router(customers_router, prefix="/api")
app.include_router(discovery_router, prefix="/api")
app.include_router(discovery_settings_router, prefix="/api")
app.include_router(agent_router, prefix="/api")
app.include_router(task_router, prefix="/api")
app.include_router(agent_command_router, prefix="/api")
app.include_router(customer_contact_router, prefix="/api")
app.include_router(mail_account_router)
app.include_router(outreach_task_router)
app.include_router(google_oauth_router)
app.include_router(crm_router)
app.include_router(dashboard_router)
app.include_router(email_tracking_router)
app.include_router(customer_update_router)
app.include_router(customer_action_router)
app.include_router(team_router)
app.include_router(auth_router)
app.include_router(marketing_signal_router)
app.include_router(company_intelligence_router)

app.include_router(outreach_router, prefix="/api")
app.include_router(trade_bol_router)
app.include_router(business_profile_router, prefix="/api")
app.include_router(erp_sync_router)

# 本机单进程托管前端（可选）：设置 FRONTEND_DIR 后，同一个端口同时提供 /api 与静态页，
# 省掉 nginx/反向代理。Docker 部署走 nginx，不需要设置。
# 注意：静态挂载必须留在文件最后，否则 Mount("/") 会吞掉后面注册的 /health 等路由。
_frontend_dir = os.getenv("FRONTEND_DIR", "").strip()
_frontend_mounted = bool(_frontend_dir and os.path.isdir(_frontend_dir))


if not _frontend_mounted:
    @app.get("/")
    def root():
        logger.info("Root endpoint requested")
        return {
            "success": True,
            "message": f"{settings.APP_NAME} is running",
        }


@app.on_event("startup")
def _startup_tenant_schema():
    try:
        if enterprise_mode_enabled():
            logger.info("Enterprise DB mode: schema ensured per company on first use")
            return
        from app.core.tenant import ensure_tenant_columns

        ensure_tenant_columns()
    except Exception as exc:
        logger.warning("tenant schema ensure failed: %s", exc)


@app.get("/health")
def health():
    logger.info("Health check requested")
    return {
        "success": True,
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "status": "ok",
        "enterprise_db": enterprise_mode_enabled(),
    }


@app.get("/db-check")
def db_check():
    try:
        if enterprise_mode_enabled():
            company = resolve_request_company()
            if not company:
                return {
                    "success": True,
                    "message": "Enterprise DB mode on; pass auth / TRADEOS_DEV_COMPANY to probe a company DB",
                    "enterprise_db": True,
                    "platform_configured": True,
                }
            from app.core.enterprise_db import open_enterprise_session

            db = open_enterprise_session(company)
            try:
                row = db.execute(text("SELECT DB_NAME() AS db_name")).mappings().fetchone()
                return {
                    "success": True,
                    "message": "Enterprise database connected",
                    "enterprise_db": True,
                    "company_code": company,
                    "db_name": (row or {}).get("db_name"),
                }
            finally:
                db.close()
        if legacy_db_ping():
            return {"success": True, "message": "Database connected", "enterprise_db": False}
        return {"success": False, "error": "legacy database ping failed"}
    except Exception as e:
        return {"success": False, "error": str(e)}

# 静态前端挂载放最后：Mount("/") 会匹配剩余全部路径
if _frontend_mounted:
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_frontend_dir, html=True, check_dir=False), name="frontend")
    logger.info(f"前端静态目录已挂载: {_frontend_dir}")
