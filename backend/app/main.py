import asyncio
import logging
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.router import api_router
from app.config import settings
from app.core.database import engine
from app.core.exceptions import register_exception_handlers
from app.core.inline_tasks import inline_task_runner
from app.core.logging import setup_logging
from app.core.middleware import (
    MemoryGuardMiddleware,
    RateLimitMiddleware,
    BodySizeLimitMiddleware,
    RequestLoggingMiddleware,
    SecurityHeadersMiddleware,
    get_process_rss_mb,
)
from app.core.security import validate_production_secrets, validate_production_security_flags

setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    validate_production_secrets(settings)
    validate_production_security_flags(settings)
    logger.info("=" * 60)
    logger.info("Starting AI Study Assistant Backend")
    logger.info("Environment : %s | Profile: %s", settings.APP_ENV, settings.MOON_PROFILE)
    # Không log mật khẩu DB
    logger.info("Database    : %s", settings.DATABASE_URL.split("@")[-1])
    logger.info("LLM         : %s | Storage: %s | InlineTasks: %s", settings.LLM_PROVIDER, settings.STORAGE_BACKEND, settings.TASKS_INLINE)
    logger.info("Embedding   : %s (%s chiều)", settings.EMBEDDING_PROVIDER, settings.EMBEDDING_DIM)
    logger.info("=" * 60)
    from app.ai.prompt_stats import warn_ollama_default_num_ctx_once

    warn_ollama_default_num_ctx_once()
    yield
    # B7: Graceful shutdown — chờ tác vụ nội tuyến kết thúc gọn trước khi đóng DB engine
    await inline_task_runner.shutdown(grace_seconds=8.0)
    await engine.dispose()


_is_prod = (settings.APP_ENV or "").lower() == "production"

app = FastAPI(
    title=settings.APP_NAME,
    description="Backend API cho ứng dụng trợ lý học tập AI (AI Study Assistant)",
    version="1.0.0",
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
    lifespan=lifespan,
)

register_exception_handlers(app)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    BodySizeLimitMiddleware,
    max_kb=settings.MAX_JSON_BODY_KB,
    backup_max_kb=settings.MAX_JSON_BODY_KB_BACKUP,
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(MemoryGuardMiddleware)
app.add_middleware(RateLimitMiddleware, requests_per_minute=settings.RATE_LIMIT_PER_MINUTE)

# A4: CORS đọc từ biến môi trường CORS_ORIGINS (không dùng "*" khi allow_credentials=True)
origins = [o.strip() for o in (settings.CORS_ORIGINS or "").split(",") if o.strip() and o.strip() != "*"]
if not origins:
    origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.api_route("/", methods=["GET", "HEAD"], tags=["General"])
async def root():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "profile": settings.MOON_PROFILE,
        "llm_provider": settings.LLM_PROVIDER,
    }


async def _check_db() -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def _check_redis() -> None:
    client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2)
    try:
        await client.ping()
    finally:
        await client.aclose()


async def _check_qdrant() -> None:
    from app.ai.vector_store import use_postgres_vector_backend

    if use_postgres_vector_backend():
        return  # Dùng PostgreSQL (Neon/Supabase) làm Vector Store — đã kiểm tra ở _check_db

    def _ping():
        from qdrant_client import QdrantClient

        host = (settings.QDRANT_HOST or "localhost").strip()
        api_key = (settings.QDRANT_API_KEY or "").strip() or None
        if host.startswith(("http://", "https://")):
            QdrantClient(url=host, api_key=api_key, timeout=3).get_collections()
        else:
            QdrantClient(host=host, port=settings.QDRANT_PORT, api_key=api_key, timeout=3).get_collections()

    await asyncio.to_thread(_ping)


@app.api_route("/health", methods=["GET", "HEAD"], tags=["General"])
async def health():
    """B7: Liveness probe trả lời ngay (< 5ms), không chạm DB/Redis/Qdrant để Render cold start nhanh."""
    return {"status": "healthy", "app": settings.APP_NAME, "profile": settings.MOON_PROFILE}


@app.get("/ready", tags=["General"])
async def readiness():
    """F6/B7: Readiness probe kiểm tra DB, Redis, Qdrant và phân biệt `ready` / `degraded` / `unhealthy`."""
    checks = {"database": _check_db, "redis": _check_redis, "qdrant": _check_qdrant}
    results = {}
    for name, fn in checks.items():
        try:
            await asyncio.wait_for(fn(), timeout=3)
            results[name] = "ok"
        except Exception:
            results[name] = "error"

    if results["database"] != "ok":
        status_str, code = "unhealthy", 503
    elif all(v == "ok" for v in results.values()):
        status_str, code = "ready", 200
    else:
        status_str, code = "degraded", 200
    return JSONResponse(status_code=code, content={"status": status_str, "services": results})


@app.get("/metrics/light", tags=["General"])
async def light_metrics(x_metrics_token: str | None = Header(default=None)):
    """F6/A4: Số liệu vận hành nhẹ (không lộ nội dung tài liệu hay API key; bảo vệ bằng METRICS_TOKEN nếu đặt)."""
    if settings.METRICS_TOKEN and x_metrics_token != settings.METRICS_TOKEN:
        raise HTTPException(status_code=403, detail="Không có quyền truy cập metrics.")
    from app.core.load_resilience import get_runtime_metrics_snapshot

    snap = get_runtime_metrics_snapshot()
    snap["rss_mb"] = round(get_process_rss_mb(), 1)
    snap["inline_tasks"] = inline_task_runner.stats
    return snap
