from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings
import logging

logger = logging.getLogger(__name__)
# Xử lý SQLite URL nếu cần (ví dụ: thay thế sqlite:// bằng sqlite+aiosqlite://)
database_url = settings.DATABASE_URL
if database_url.startswith("sqlite://"):
    database_url = database_url.replace("sqlite://", "sqlite+aiosqlite://")

# Cấu hình engine dựa trên loại DB
connect_args = {}
if "sqlite" in database_url:
    connect_args["check_same_thread"] = False

engine = create_async_engine(
    database_url,
    echo=settings.APP_DEBUG,
    connect_args=connect_args if connect_args else {}
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False
)

class Base(DeclarativeBase):
    pass

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency cho phép inject async DB session vào API routes.
    """
    async with AsyncSessionLocal() as session:
        logger.debug("Database session opened")
        try:
            yield session
            await session.commit()
            logger.info("Database commit successful")
        except Exception:
            logger.exception("Database transaction failed")
            await session.rollback()
            raise
        finally:
            await session.close()
            logger.debug("Database session closed")