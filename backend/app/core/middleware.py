import logging
import os
import threading
import time
import uuid
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

import redis.asyncio as aioredis
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.core.logging import request_id_var

logger = logging.getLogger("app.middleware")


def get_client_ip(request: Request) -> str:
    """A4: Lấy IP thật phía sau proxy (Render) khi TRUST_PROXY_HEADERS=True, tránh client giả mạo khi tắt."""
    if settings.TRUST_PROXY_HEADERS:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                return first
        x_real = request.headers.get("x-real-ip", "").strip()
        if x_real:
            return x_real
    return request.client.host if request.client else "unknown"


def get_process_rss_mb() -> float:
    """B1: Đọc RSS (MB) hiện tại của tiến trình web mà không tạo phụ thuộc nặng."""
    try:
        import psutil

        return psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
    except Exception:
        pass
    try:
        with open("/proc/self/statm", "r", encoding="utf-8") as f:
            parts = f.read().split()
            if len(parts) >= 2:
                return (int(parts[1]) * os.sysconf("SC_PAGE_SIZE")) / (1024 * 1024)
    except Exception:
        pass
    return 0.0


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log mọi HTTP request đi qua server, gắn X-Request-ID và đo thời gian xử lý."""

    async def dispatch(self, request: Request, call_next) -> Response:
        req_id = (request.headers.get("x-request-id") or uuid.uuid4().hex[:12])[:32]
        token = request_id_var.set(req_id)
        start_time = time.time()
        try:
            response = await call_next(request)
        except Exception as e:
            process_time = time.time() - start_time
            logger.exception(
                "Method: %s | Path: %s | Error: %s | Duration: %.4fs",
                request.method,
                request.url.path,
                str(e),
                process_time,
            )
            request_id_var.reset(token)
            return JSONResponse(
                status_code=500,
                content={"detail": "Lỗi máy chủ, vui lòng thử lại sau"},
                headers={"X-Request-ID": req_id},
            )

        process_time = time.time() - start_time
        logger.info(
            "[%s] %s %s -> %s (%.3fs)",
            get_client_ip(request),
            request.method,
            request.url.path,
            response.status_code,
            process_time,
        )
        response.headers["X-Process-Time"] = f"{process_time:.4f}s"
        response.headers["X-Request-ID"] = req_id
        request_id_var.reset(token)
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """A4: Gắn các HTTP security headers chuẩn khi SECURITY_HEADERS_ENABLED=True."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        if not settings.SECURITY_HEADERS_ENABLED:
            return response

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=()")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if (settings.APP_ENV or "").lower() == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        csp_value = "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
        csp_header = (
            "Content-Security-Policy-Report-Only"
            if settings.CSP_REPORT_ONLY
            else "Content-Security-Policy"
        )
        response.headers.setdefault(csp_header, csp_value)
        return response


class MemoryGuardMiddleware(BaseHTTPMiddleware):
    """B1: Bảo vệ chống OOM-kill trên Render Free (512 MB):
    - KHÔNG chặn các request đọc nhẹ (`GET`/`HEAD`/`OPTIONS`) hay `/api/v1/auth/*` để người dùng luôn vào được app.
    - Chỉ chặn `POST`/`PUT` nặng khi RSS vượt ngưỡng ngay cả sau khi gọi `gc.collect()`.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        if not settings.MEMORY_GUARD_ENABLED:
            return await call_next(request)
        path = request.url.path
        if path in ("/", "/health", "/ready", "/metrics/light") or path.startswith("/api/v1/auth/"):
            return await call_next(request)
        # Các request đọc (GET/HEAD/OPTIONS) hầu như không tốn thêm RAM — không bao giờ chặn
        if request.method.upper() in ("GET", "HEAD", "OPTIONS"):
            return await call_next(request)

        rss_mb = get_process_rss_mb()
        limit_mb = settings.MEMORY_LIMIT_MB * (settings.MEMORY_REJECT_PERCENT / 100.0)
        if rss_mb > 0 and rss_mb >= limit_mb:
            import gc

            gc.collect()
            rss_mb = get_process_rss_mb()
        if rss_mb > 0 and rss_mb >= limit_mb:
            logger.warning("MemoryGuard rejected %s %s (RSS=%.1fMB >= %.1fMB)", request.method, path, rss_mb, limit_mb)
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "Máy chủ đang tạm thời quá tải bộ nhớ, vui lòng thử lại sau ít giây.",
                    "retry_after": 10,
                },
                headers={"Retry-After": "10"},
            )
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Giới hạn số lượng request từ một IP trong một phút.
    Ưu tiên Redis; khi Redis mất kết nối/restart tự động rơi về bộ nhớ trong tiến trình (B3).
    """

    def __init__(self, app, requests_per_minute: Optional[int] = None):
        super().__init__(app)
        self.requests_per_minute = int(requests_per_minute or settings.RATE_LIMIT_PER_MINUTE)
        self.redis_client = None
        self._mem_buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._mem_lock = threading.Lock()

        try:
            self.redis_client = aioredis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
        except Exception as e:
            logger.warning("Không thể khởi tạo Redis trong RateLimitMiddleware, dùng in-memory fallback: %s", e)

    def _check_in_memory(self, client_ip: str) -> bool:
        now = time.monotonic()
        with self._mem_lock:
            q = self._mem_buckets[client_ip]
            while q and (now - q[0]) > 60.0:
                q.popleft()
            if len(q) >= self.requests_per_minute:
                return False
            q.append(now)
            # Giới hạn kích thước dictionary để tránh rò rỉ RAM khi có nhiều IP
            if len(self._mem_buckets) > 2000:
                self._mem_buckets.clear()
            return True

    async def dispatch(self, request: Request, call_next) -> Response:
        if settings.APP_ENV == "test":
            return await call_next(request)

        if request.method == "OPTIONS":
            return await call_next(request)
        path = request.url.path
        if path in ("/docs", "/redoc", "/openapi.json", "/favicon.ico", "/health", "/ready"):
            return await call_next(request)

        client_ip = get_client_ip(request)
        current_minute = int(time.time() / 60)
        key = f"ratelimit:{client_ip}:{current_minute}"

        allowed = True
        used_redis = False
        if self.redis_client is not None:
            try:
                requests_count = await self.redis_client.get(key)
                if requests_count and int(requests_count) >= self.requests_per_minute:
                    allowed = False
                else:
                    async with self.redis_client.pipeline(transaction=True) as pipe:
                        await pipe.incr(key)
                        await pipe.expire(key, 60)
                        await pipe.execute()
                used_redis = True
            except Exception:
                # B3: Redis lỗi/restart → rơi về in-memory limiter, không làm sập app 500
                used_redis = False

        if not used_redis:
            allowed = self._check_in_memory(client_ip)

        if not allowed:
            logger.warning("Rate limit exceeded for IP: %s on path: %s", client_ip, path)
            return JSONResponse(
                status_code=429,
                content={"success": False, "detail": "Bạn đã gửi quá nhiều yêu cầu. Vui lòng đợi một phút."},
                headers={"Retry-After": "60"},
            )

        return await call_next(request)


class BodySizeLimitMiddleware:
    '''S4: Pure-ASGI. Tu choi 413 truoc khi Pydantic parse: kiem tra Content-Length va dem byte khi nhan (chunked).

    Bo qua multipart/form-data (upload da bi chan theo chunk o tang service). Restore co tran rieng.
    '''

    def __init__(self, app, max_kb: int = 0, backup_max_kb: int = 20480) -> None:
        self.app = app
        self.max_bytes = int(max_kb) * 1024
        self.backup_bytes = int(backup_max_kb) * 1024

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or self.max_bytes <= 0 or scope.get('method') not in ('POST', 'PUT', 'PATCH', 'DELETE'):
            return await self.app(scope, receive, send)
        headers = {k.decode('latin-1').lower(): v.decode('latin-1') for k, v in scope.get('headers', [])}
        if headers.get('content-type', '').lower().startswith('multipart/form-data'):
            return await self.app(scope, receive, send)
        limit = self.backup_bytes if scope.get('path', '').rstrip('/').endswith('/workspace/restore') else self.max_bytes
        cl = headers.get('content-length')
        if cl is not None:
            try:
                if int(cl) > limit:
                    return await self._reject(scope, receive, send, limit)
            except ValueError:
                return await self._reject(scope, receive, send, limit)
        received = 0
        too_big = False
        responded = False

        async def limited_receive():
            nonlocal received, too_big
            message = await receive()
            if message['type'] == 'http.request':
                received += len(message.get('body', b''))
                if received > limit:
                    too_big = True
                    return {'type': 'http.request', 'body': b'', 'more_body': False}
            return message

        async def guarded_send(message):
            nonlocal responded
            if too_big and not responded:
                responded = True
                await self._reject(scope, receive, send, limit)
                return
            if too_big:
                return
            await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except Exception:
            if too_big and not responded:
                await self._reject(scope, receive, send, limit)
                return
            raise

    @staticmethod
    async def _reject(scope, receive, send, limit):
        resp = JSONResponse({'detail': f'Dữ liệu gửi lên quá lớn (tối đa {limit // 1024} KB).'}, status_code=413)
        await resp(scope, receive, send)
