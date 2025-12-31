from typing import Set, Optional

class AuditLoggerConfig:
    """
    Configuration for the audit logging middleware.
    Customize skip paths, GeoIP usage, etc.
    """
    SKIP_PATHS: Set[str] = {
        "/health",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/favicon.ico",
        "/api/v1/auth/login",
        "/api/v1/auth/register",
        "/api/v1/auth/refresh-token",
        "/api/v1/auth/logout",
        "/api/v1/notification/stream",
        "/api/v1/notifications/stream",
    }

    # Set to False if you don't want GeoIP lookups (removes geoip2 dependency)
    ENABLE_GEOIP: bool = False

    # Optional: Custom DB save function (advanced use)
    db_save_func: Optional[callable] = None