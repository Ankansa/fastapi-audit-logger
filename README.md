# fastapi-audit-logger

Powerful audit logging middleware for FastAPI.

Features:
- Full request/response body capture
- Works with Pydantic models and StreamingResponse
- User ID, IP, GeoIP (optional), duration
- Async DB logging (Beanie/MongoDB example)
- Configurable skip paths

## Installation

```bash```
```pip install git+https://github.com/Ankansa/fastapi-audit-logger.git```

pip install fastapi-audit-logger
# With GeoIP support:
pip install "fastapi-audit-logger[geoip]"