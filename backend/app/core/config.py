import os
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()


def _csv_env(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "HX TradeOS")
    APP_ENV: str = os.getenv("APP_ENV", "development")
    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "8010"))
    APP_PUBLIC_BASE_URL: str = os.getenv("APP_PUBLIC_BASE_URL", "").strip()

    DB_HOST: str = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_USER: str = os.getenv("DB_USER", "root")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_NAME: str = os.getenv("DB_NAME", "tradeos")
    # mysql | mssql。本仓默认 SQL Server（mssql）。
    DB_DIALECT: str = os.getenv("DB_DIALECT", "mssql").strip().lower()
    # mssql 专用：ODBC 驱动名与 SQL Server 实例名（留空则用 DB_HOST）
    ODBC_DRIVER: str = os.getenv("ODBC_DRIVER", "ODBC Driver 17 for SQL Server").strip()
    MSSQL_INSTANCE: str = os.getenv("MSSQL_INSTANCE", "").strip()
    # mssql 专用：Windows 集成认证（本机默认开启）
    DB_TRUSTED: bool = os.getenv("DB_TRUSTED", "true").strip().lower() in ("1", "true", "yes", "on")

    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    CORS_ORIGINS: list[str] = _csv_env(
        "CORS_ORIGINS",
        "http://localhost:8080,http://127.0.0.1:8080",
    )

    BRIGHTDATA_API_KEY: str = os.getenv("BRIGHTDATA_API_KEY", "")
    BRIGHTDATA_ZONE: str = os.getenv("BRIGHTDATA_ZONE", "")
    BRIGHTDATA_FORMAT: str = os.getenv("BRIGHTDATA_FORMAT", "raw")

    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    COMMAND_PARSE_MODEL: str = os.getenv("COMMAND_PARSE_MODEL", "deepseek-chat")

    # ---- 外贸 ERP（WebERP）只读对接 ----
    # 方向固定：ERP 是客户主数据源，TradeOS 只读拉取，不回写。
    # 只调用 ERP 现成接口：/Account/login、/Public/query，不新增/修改 ERP 接口。
    ERP_API_BASE: str = os.getenv("ERP_API_BASE", "").strip()
    ERP_COMPANY_CODE: str = os.getenv("ERP_COMPANY_CODE", "").strip()
    ERP_USERNAME: str = os.getenv("ERP_USERNAME", "").strip()
    ERP_PASSWORD: str = os.getenv("ERP_PASSWORD", "")
    # 可选：直接给静态令牌，给了就不再登录
    ERP_TOKEN: str = os.getenv("ERP_TOKEN", "").strip()
    ERP_TIMEOUT: int = int(os.getenv("ERP_TIMEOUT", "30"))
    # ERP 有 CSRF 来源校验：非 GET 请求必须带白名单里的 Origin/Referer，否则 403「非法请求来源」。
    # 这里只用于请求头，取白名单中的主机即可（127.0.0.1 / localhost / a.hx268.com）。
    ERP_ORIGIN: str = os.getenv("ERP_ORIGIN", "http://127.0.0.1").strip()

    # Linux edge：把 AI 找客户 API 转到本机 Windows TradeOS worker（空=本机直接执行）
    TRADEOS_AI_UPSTREAM: str = (
        os.getenv("TRADEOS_AI_UPSTREAM", "").strip()
        or os.getenv("TRADEOS_AI_UPSTREAM_URL", "").strip()
    )
    # 公网挂载前缀，如 /tradeos（nginx 同域反代时）
    TRADEOS_PUBLIC_BASE_PATH: str = os.getenv("TRADEOS_PUBLIC_BASE_PATH", "").strip()

    @property
    def DATABASE_URL(self) -> str:
        override = os.getenv("DATABASE_URL", "").strip()
        if override:
            return override
        if self.DB_DIALECT in ("mssql", "sqlserver"):
            return self._mssql_url()
        user = quote_plus(self.DB_USER)
        password = quote_plus(self.DB_PASSWORD)
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )

    def _mssql_url(self) -> str:
        """mssql+pyodbc 连接串。Windows 集成认证时不写用户名密码。"""
        if self.MSSQL_INSTANCE:
            server = (
                f"{self.MSSQL_INSTANCE},{self.DB_PORT}"
                if self.DB_PORT and int(self.DB_PORT) != 1433
                else self.MSSQL_INSTANCE
            )
        elif self.DB_PORT and int(self.DB_PORT) != 1433:
            server = f"{self.DB_HOST},{self.DB_PORT}"
        else:
            server = self.DB_HOST
        parts = [
            f"DRIVER={{{self.ODBC_DRIVER}}}",
            f"SERVER={server}",
            f"DATABASE={self.DB_NAME}",
        ]
        if self.DB_TRUSTED:
            parts.append("Trusted_Connection=yes")
        else:
            parts.append(f"UID={self.DB_USER}")
            parts.append(f"PWD={self.DB_PASSWORD}")
        parts.append("TrustServerCertificate=yes")
        parts.append("MARS_Connection=yes")
        from urllib.parse import quote_plus as _qp

        return "mssql+pyodbc:///?odbc_connect=" + _qp(";".join(parts))


settings = Settings()
