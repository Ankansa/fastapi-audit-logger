import json
import time
import asyncio
from typing import Any, Optional

from api.routes.v1 import user
from fastapi import Request
from fastapi.responses import Response, JSONResponse, StreamingResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import Message

from .config import AuditLoggerConfig
from .utils import get_client_ip


# Optional GeoIP support (only imported if enabled)
_geo_reader = None
if AuditLoggerConfig.ENABLE_GEOIP:
    try:
        import geoip2.database
        _geo_reader = geoip2.database.Reader('GeoLite2-City.mmdb')
    except Exception as e:
        print(f"[AUDIT] GeoIP database failed to load: {e}")
        _geo_reader = None


class AuditLoggingMiddleware(BaseHTTPMiddleware):
    """
    Comprehensive audit logging middleware for FastAPI.
    Logs request/response bodies, user, IP, duration, and saves to DB asynchronously.
    """

    def __init__(self, app, config: AuditLoggerConfig | None = None):
        super().__init__(app)
        self.config = config or AuditLoggerConfig()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Skip OPTIONS and whitelisted paths
        if request.method == "OPTIONS":
            return await call_next(request)

        if any(request.url.path.startswith(skip) for skip in self.config.SKIP_PATHS):
            return await call_next(request)

        start_time = time.time()
        method = request.method
        path = request.url.path

        # === 1. Safely capture request body ===
        request_body: Any = None
        try:
            body_bytes = await request.body()

            # Restore body for downstream consumption
            async def receive() -> Message:
                return {"type": "http.request", "body": body_bytes, "more_body": False}
            request._receive = receive  # type: ignore

            # Parse for logging
            if body_bytes:
                try:
                    request_body = json.loads(body_bytes.decode("utf-8")) #json.loads(body_bytes)
                    # print(f"[AUDIT] Request body parsed as JSON: {request_body}")
                except json.JSONDecodeError:
                    request_body = json.loads(body_bytes.decode("utf-8"))
        except Exception as e:
            request_body = None

        # === 2. Execute route ===
        try:
            response = await call_next(request)
            # print(f"[AUDIT] Response: {response}")
        except Exception:
            response = JSONResponse(
                status_code=500,
                content={"status": False, "message": "Internal Server Error"}
            )

        duration_ms = round((time.time() - start_time) * 1000, 2)

        # === 3. Capture response body safely (including StreamingResponse) ===
        response_body = "<unable to capture>"
        try:
            response_body = await self._capture_response_body(response)
            # print(f"[AUDIT] Response body captured: {response_body}")
        except Exception as e:
            response_body = f"<capture error: {e}>"

        # === 4. Extract user ===
        # print(f"[AUDIT] Request: request.state", json.dumps(request.state.__dict__, default=str))
        user = getattr(request.state, "user", None)
        # print("User from request.state:", user)
        user_id = None
        if user:
            if isinstance(user, dict):
                user_id = str(user.get("id") or user.get("sub") or "unknown")
            elif hasattr(user, "id"):
                user_id = str(user.id)

        org_id = None
        if user:
            if isinstance(user, dict):
                org_id = str(user.get("org_id") or "unknown")
            elif hasattr(user, "org_id"):
                org_id = str(user.org_id)
                # print("Organization ID from user:", org_id)

        user_name = None
        user_email = None
        if user:
            user_name = user.get("user_name")
            user_email = user.get("user_email")

        # === 5. GeoIP lookup (optional) ===
        country = city = None
        if self.config.ENABLE_GEOIP and _geo_reader:
            ip = get_client_ip(request)
            if ip not in {"127.0.0.1", "::1", "localhost"}:
                try:
                    resp = _geo_reader.city(ip)
                    country = resp.country.name or "Unknown"
                    city = resp.city.name or "Unknown"
                except:
                    country = city = "Unknown"
            else:
                country = city = "Local"

        # === 6. Build audit log ===
        audit_data = {
            "user_id": user_id,
            "user_name": user_name,
            "user_email": user_email,
            "org_id": org_id,
            "ip": get_client_ip(request),
            "country": country,
            "city": city,
            "method": method,
            "path": path,
            "query_params": dict(request.query_params) or None,
            "path_params": dict(request.path_params) or None,
            "request_body": request_body,
            "response_body": response_body,
            "status_code": getattr(response, "status_code", 500),
            "duration_ms": duration_ms,
            "user_agent": request.headers.get("user-agent"),
            "timestamp": time.time(),
        }

        # print(f"[AUDIT LOG] {audit_data}")

        # === 7. Save to DB (fire-and-forget) ===
        save_func = self.config.db_save_func or self._default_db_save
        try:
            # print("Audit data --------- : ",audit_data)
            asyncio.create_task(save_func(audit_data))
        except Exception as e:
            print(f"[AUDIT ERROR] Failed to save log: {e}")

        return response

    async def _capture_response_body(self, response: Response) -> Any:
        if hasattr(response, "body") and not isinstance(response, StreamingResponse):
            body = getattr(response, "body", b"")
            return self._parse_body(body)

        # Handle StreamingResponse
        body = b""
        async for chunk in response.body_iterator:
            body += chunk

        # Replay captured body
        async def replay():
            if body:
                yield body
        response.body_iterator = replay()

        return self._parse_body(body)

    def _parse_body(self, body: bytes) -> Any:
        if not body:
            return None
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            try:
                return body.decode("utf-8", errors="ignore")
            except:
                return f"<binary data: {len(body)} bytes>"

    async def _default_db_save(self, audit_data: dict):
        """
        Default DB save function.
        Override with config.db_save_func for custom behavior.
        """
        # from app.db.query_controller import DatabaseController as query_ctrl
        # from app.db.models import AuditLogCollection
        try:
            from app.db.query_controller import DatabaseController as query_ctrl
            from app.db.models import AuditLogCollection
        except ImportError:
            from api.db.query_controller import DatabaseController as query_ctrl
            from api.db.models import AuditLogCollection



        try:
            await query_ctrl.create_one(AuditLogCollection, audit_data)
        except Exception as e:
            print(f"[AUDIT] DB save failed: {e}")
