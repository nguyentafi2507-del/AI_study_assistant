from typing import Any, AsyncGenerator, Dict, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import logging
import ssl as _ssl

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings

logger = logging.getLogger(__name__)


def normalize_async_database_url(raw_url: str) -> Tuple[str, Dict[str, Any]]:
    """Chuẩn hóa DATABASE_URL cho SQLAlchemy asyncpg / aiosqlite (tương thích Neon, Supabase, Render, Docker):
    - Tự đổi `postgres://` hoặc `postgresql://` -> `postgresql+asyncpg://`
    - Tự đổi `sqlite://` -> `sqlite+aiosqlite://`
    - Tự gỡ `channel_binding` và chuyển `sslmode=require` / `ssl=require` sang `connect_args['ssl']`
      (vì driver `asyncpg` không nhận `sslmode` hay `channel_binding` trong query string).
    """
    url = (raw_url or "").strip()
    if url.lower().startswith("psql "):
        url = url[5:].strip()
    url = url.strip("'\"")
    if url.startswith("sqlite://"):
        url = url.replace("sqlite://", "sqlite+aiosqlite://", 1)
        return url, {"check_same_thread": False}
    if url.startswith("sqlite+aiosqlite://"):
        return url, {"check_same_thread": False}

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parts = urlsplit(url)
    q = parse_qsl(parts.query, keep_blank_values=True)
    kept_q = []
    need_ssl = False
    for k, v in q:
        lk = k.lower()
        lv = v.lower()
        if lk == "channel_binding":
            continue  # asyncpg không hỗ trợ tham số channel_binding của libpq
        if lk in ("sslmode", "ssl"):
            if lv in ("require", "verify-ca", "verify-full", "true", "1"):
                need_ssl = True
            continue
        kept_q.append((k, v))

    # Neon / Supabase cloud luôn yêu cầu TLS
    host_low = (parts.hostname or "").lower()
    if any(cloud in host_low for cloud in (".neon.tech", ".supabase.co", ".supabase.com")):
        need_ssl = True

    clean_url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept_q), parts.fragment))
    cargs: Dict[str, Any] = {}
    if need_ssl:
        cargs["ssl"] = _ssl.create_default_context()

    # PgBouncer / Neon pooler từ chối startup parameter `statement_timeout` & `idle_in_transaction_session_timeout`
    is_pooler = "-pooler" in host_low or "pooler.supabase" in host_low
    if settings.DB_STATEMENT_TIMEOUT_MS > 0 and not is_pooler:
        cargs["server_settings"] = {
            "statement_timeout": str(settings.DB_STATEMENT_TIMEOUT_MS),
            "idle_in_transaction_session_timeout": str(max(30000, settings.DB_STATEMENT_TIMEOUT_MS * 2)),
        }
    return clean_url, cargs


database_url, connect_args = normalize_async_database_url(settings.DATABASE_URL)

# Cấu hình engine dựa trên loại DB (F3/B4: pool_size, max_overflow, pool_timeout, pool_recycle, pre_ping)
engine_kwargs: Dict[str, Any] = {"echo": settings.APP_DEBUG, "pool_pre_ping": True}
if "sqlite" not in database_url:
    engine_kwargs["pool_size"] = settings.DB_POOL_SIZE
    engine_kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW
    engine_kwargs["pool_timeout"] = settings.DB_POOL_TIMEOUT
    engine_kwargs["pool_recycle"] = settings.DB_POOL_RECYCLE

engine = create_async_engine(
    database_url,
    connect_args=connect_args,
    **engine_kwargs,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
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
