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

    # ---- 企业独库：平台主库（只查 Svs_MoreDataSource）----
    # 优先完整 URL；否则用 PLATFORM_DB_*；再否则读 ConnectionStrings__MainDatabase（与 ERP 同环境变量）。
    PLATFORM_DATABASE_URL: str = (
        os.getenv("TRADEOS_PLATFORM_DATABASE_URL", "").strip()
        or os.getenv("ConnectionStrings__MainDatabase", "").strip()
    )
    PLATFORM_DB_HOST: str = os.getenv("TRADEOS_PLATFORM_DB_HOST", "").strip()
    PLATFORM_DB_PORT: int = int(os.getenv("TRADEOS_PLATFORM_DB_PORT", "1433") or "1433")
    PLATFORM_DB_USER: str = os.getenv("TRADEOS_PLATFORM_DB_USER", "").strip()
    PLATFORM_DB_PASSWORD: str = os.getenv("TRADEOS_PLATFORM_DB_PASSWORD", "")
    PLATFORM_DB_NAME: str = os.getenv("TRADEOS_PLATFORM_DB_NAME", "").strip()
    PLATFORM_DB_TRUSTED: bool = os.getenv("TRADEOS_PLATFORM_DB_TRUSTED", "false").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    # trade_ 表前缀（企业库内）
    TRADEOS_TABLE_PREFIX: str = os.getenv("TRADEOS_TABLE_PREFIX", "trade_").strip() or "trade_"

    def platform_mssql_configured(self) -> bool:
        if self.PLATFORM_DATABASE_URL:
            return True
        return bool(self.PLATFORM_DB_HOST and self.PLATFORM_DB_NAME)

    def build_platform_mssql_url(self) -> str:
        if self.PLATFORM_DATABASE_URL:
            # ADO.NET 风格 → 交给 pyodbc 包装
            raw = self.PLATFORM_DATABASE_URL
            if raw.lower().startswith("mssql+") or "odbc_connect=" in raw.lower():
                return raw
            if "Driver=" in raw or "DRIVER=" in raw or "Server=" in raw or "Data Source=" in raw:
                return self._ado_net_to_sqlalchemy(raw)
            return raw
        if not self.platform_mssql_configured():
            return ""
        server = (
            f"{self.PLATFORM_DB_HOST},{self.PLATFORM_DB_PORT}"
            if self.PLATFORM_DB_PORT and int(self.PLATFORM_DB_PORT) != 1433
            else self.PLATFORM_DB_HOST
        )
        parts = [
            f"DRIVER={{{self.ODBC_DRIVER}}}",
            f"SERVER={server}",
            f"DATABASE={self.PLATFORM_DB_NAME}",
        ]
        if self.PLATFORM_DB_TRUSTED:
            parts.append("Trusted_Connection=yes")
        else:
            parts.append(f"UID={self.PLATFORM_DB_USER}")
            parts.append(f"PWD={self.PLATFORM_DB_PASSWORD}")
        parts.append("TrustServerCertificate=yes")
        parts.append("MARS_Connection=yes")
        return "mssql+pyodbc:///?odbc_connect=" + quote_plus(";".join(parts))

    @staticmethod
    def _ado_net_to_sqlalchemy(ado: str) -> str:
        """Convert ERP ConnectionStrings:MainDatabase style to mssql+pyodbc URL."""
        # Server=host,port;Database=x;User Id=u;Password=p;TrustServerCertificate=True
        kv: dict[str, str] = {}
        for part in ado.split(";"):
            part = part.strip()
            if not part or "=" not in part:
                continue
            k, v = part.split("=", 1)
            kv[k.strip().lower()] = v.strip()
        server = kv.get("server") or kv.get("data source") or ""
        database = kv.get("database") or kv.get("initial catalog") or ""
        user = kv.get("user id") or kv.get("uid") or ""
        password = kv.get("password") or kv.get("pwd") or ""
        driver = os.getenv("ODBC_DRIVER", "ODBC Driver 17 for SQL Server").strip()
        parts = [
            f"DRIVER={{{driver}}}",
            f"SERVER={server}",
            f"DATABASE={database}",
        ]
        if user:
            parts.append(f"UID={user}")
            parts.append(f"PWD={password}")
        else:
            parts.append("Trusted_Connection=yes")
        parts.append("TrustServerCertificate=yes")
        parts.append("MARS_Connection=yes")
        return "mssql+pyodbc:///?odbc_connect=" + quote_plus(";".join(parts))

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
