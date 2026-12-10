import asyncio
import logging
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient
from sqlalchemy import text

from app.api.router import api_router
from app.config import settings
from app.core.database import engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RateLimitMiddleware, RequestLoggingMiddleware

setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 60)
    logger.info("Starting AI Study Assistant Backend")
    logger.info("Environment : %s", settings.APP_ENV)
    # Không log mật khẩu DB
    logger.info("Database    : %s", settings.DATABASE_URL.split("@")[-1])
    logger.info("LLM         : %s", settings.LLM_PROVIDER)
    logger.info("Embedding   : %s (%s chiều)", settings.EMBEDDING_PROVIDER, settings.EMBEDDING_DIM)
    logger.info("=" * 60)
    from app.ai.prompt_stats import warn_ollama_default_num_ctx_once
    warn_ollama_default_num_ctx_once()
    # Schema do Alembic quản lý (alembic upgrade head), không create_all ở đây
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    description="Backend API cho ứng dụng trợ lý học tập AI (AI Study Assistant)",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

register_exception_handlers(app)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware, requests_per_minute=300)

# CORS thêm SAU CÙNG để nằm ngoài cùng
origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/", tags=["General"])
async def root():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "llm_provider": settings.LLM_PROVIDER,
    }


async def _check_db() -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


async def _check_redis() -> None:
    client = aioredis.from_url(settings.REDIS_URL)
    try:
        await client.ping()
    finally:
        await client.aclose()


async def _check_qdrant() -> None:
    def _ping():
        QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT, timeout=3).get_collections()
    await asyncio.to_thread(_ping)


@app.get("/health", tags=["General"])
async def health():
    checks = {"database": _check_db, "redis": _check_redis, "qdrant": _check_qdrant}
    results = {}
    for name, fn in checks.items():
        try:
            await asyncio.wait_for(fn(), timeout=5)
            results[name] = "ok"
        except Exception as e:  # noqa: BLE001
            logger.warning("Health check '%s' failed: %s", name, e)
            results[name] = "error"

    healthy = all(v == "ok" for v in results.values())
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={"status": "healthy" if healthy else "unhealthy", "services": results},
    )


@app.get("/ready", tags=["General"])
async def readiness():
    """F6: Endpoint sẵn sàng phân biệt trạng thái `ready` / `degraded` / `unhealthy`."""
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
async def light_metrics():
    """F6: Số liệu vận hành nhẹ (không lộ nội dung tài liệu hay API key)."""
    from app.core.load_resilience import get_runtime_metrics_snapshot

    return get_runtime_metrics_snapshot()