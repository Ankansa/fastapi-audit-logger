from fastapi import FastAPI
from fastapi_audit_logger import AuditLoggingMiddleware, AuditLoggerConfig

app = FastAPI()

# Optional: customize
config = AuditLoggerConfig()
config.ENABLE_GEOIP = True  # Requires GeoLite2-City.mmdb in root
config.SKIP_PATHS.add("/api/v1/some-private-endpoint")

app.add_middleware(AuditLoggingMiddleware, config=config)

@app.post("/test")
async def test():
    return {"message": "Audited!"}