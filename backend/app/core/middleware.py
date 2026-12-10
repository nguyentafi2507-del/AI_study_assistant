import time
import logging
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
import redis.asyncio as aioredis
from app.config import settings
from fastapi.responses import JSONResponse

logger = logging.getLogger("app.middleware")

class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log mọi HTTP request đi qua server và đo thời gian xử lý."""
    async def dispatch(self, request: Request, call_next) -> Response:
        start_time = time.time()
        try:
            response = await call_next(request)
        except Exception as e:
            process_time = time.time() - start_time
            logger.exception(
                f"Method: {request.method} | Path: {request.url.path} | Error: {str(e)} | Duration: {process_time:.4f}s"
            )
            return JSONResponse(
                status_code=500,
                content={"detail": "Lỗi máy chủ, vui lòng thử lại sau"},
            )

        process_time = time.time() - start_time
        logger.info(
            "[%s] %s %s -> %s (%.3fs)",
            request.client.host,
            request.method,
            request.url.path,
            response.status_code,
            process_time
        )
        response.headers["X-Process-Time"] = f"{process_time:.4f}s"
        return response

class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Giới hạn số lượng request từ một IP trong một phút.
    Sử dụng Redis để đếm counter.
    """
    def __init__(self, app, requests_per_minute: int = 100):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.redis_client = None
        
        try:
            # Khởi tạo Redis async client
            self.redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        except Exception as e:
            logger.error(f"Không thể kết nối Redis trong RateLimitMiddleware: {str(e)}")

    async def dispatch(self, request: Request, call_next) -> Response:
        # Bỏ qua rate limit nếu Redis không chạy hoặc đang dev mà tắt rate limit
        if not self.redis_client or settings.APP_ENV == "test":
            return await call_next(request)

        # Bỏ qua CORS preflight, healthcheck, tài liệu API và các file tĩnh
        if request.method == "OPTIONS":
            return await call_next(request)
        path = request.url.path
        if path in ["/docs", "/redoc", "/openapi.json", "/favicon.ico", "/health", "/ready"]:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        # Chia khóa theo IP và phút hiện tại
        current_minute = int(time.time() / 60)
        key = f"ratelimit:{client_ip}:{current_minute}"

        try:
            # Lấy số lượng request hiện tại
            requests_count = await self.redis_client.get(key)
            
            if requests_count and int(requests_count) >= self.requests_per_minute:
                logger.warning(f"Rate limit exceeded for IP: {client_ip} on path: {path}")
                return Response(
                    content='{"success": false, "message": "Bạn đã gửi quá nhiều yêu cầu. Vui lòng đợi một phút."}',
                    status_code=429,
                    media_type="application/json"
                )

            # Tăng counter và set expire 60s
            async with self.redis_client.pipeline(transaction=True) as pipe:
                await pipe.incr(key)
                await pipe.expire(key, 60)
                await pipe.execute()
                
        except Exception as e:
            # Fail-safe: Nếu Redis lỗi, vẫn cho phép request đi qua để không sập app
            logger.exception(f"Lỗi hệ thống trong RateLimitMiddleware: {str(e)}")

        return await call_next(request)

