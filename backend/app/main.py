from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.api.router import api_router
from app.core.exceptions import register_exception_handlers
from app.core.middleware import RequestLoggingMiddleware, RateLimitMiddleware
from app.core.database import engine, Base
from app.core.logging import setup_logging
import logging

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    description="Backend API cho ứng dụng trợ lý học tập AI (AI Study Assistant)",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 1. Đăng ký exception handlers
register_exception_handlers(app)

# 2. Đăng ký custom middlewares (Logging & Rate Limiting)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware, requests_per_minute=120)

# 3. CORS phải thêm SAU CÙNG để nằm ngoài cùng,
#    nhờ đó mọi response (kể cả 429, 500) đều có header CORS
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 4. Đăng ký API router chính
app.include_router(api_router)

@app.on_event("startup")
async def on_startup():
    logger.info("=" * 60)
    logger.info("Starting AI Study Assistant Backend")
    logger.info("Environment : %s", settings.APP_ENV)
    logger.info("Database    : %s", settings.DATABASE_URL)
    logger.info("LLM         : %s", settings.LLM_PROVIDER)
    logger.info("=" * 60)
    # Tự động tạo bảng nếu đang chạy trên SQLite (tiện cho development)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
            
@app.get("/", tags=["General"])
async def root():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "llm_provider": settings.LLM_PROVIDER
    }

