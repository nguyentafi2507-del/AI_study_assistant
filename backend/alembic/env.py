import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context

# Đây là đối tượng cấu hình của Alembic
config = context.config

# Cấu hình logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import Metadata từ app.core.database
from app.core.database import Base
# Import models để SQLAlchemy đăng ký các bảng vào metadata
import app.models  # noqa
target_metadata = Base.metadata

# Ghi đè URL cấu hình từ settings.DATABASE_URL của ứng dụng
from app.config import settings
database_url = settings.DATABASE_URL
if database_url.startswith("sqlite://"):
    database_url = database_url.replace("sqlite://", "sqlite+aiosqlite://")
config.set_main_option("sqlalchemy.url", database_url)

def run_migrations_offline() -> None:
    """Chạy migrations ở chế độ 'offline'."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()

def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()

async def run_migrations_online() -> None:
    """Chạy migrations ở chế độ 'online' (kết nối trực tiếp vào DB)."""
    # Nếu dùng SQLite, cần xử lý connect_args đặc biệt
    connect_args = {}
    if "sqlite" in database_url:
        connect_args["check_same_thread"] = False

    configuration = config.get_section(config.config_ini_section, {})
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()

if context.is_offline_mode():
    run_migrations_offline()
else:
    # Chạy async migration loop
    try:
        asyncio.run(run_migrations_online())
    except RuntimeError:
        # Fallback nếu loop đã chạy sẵn ở một số môi trường đặc biệt
        loop = asyncio.get_event_loop()
        loop.run_until_complete(run_migrations_online())

