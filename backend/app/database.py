"""数据库引擎与会话管理。

提供 async 引擎（应用运行时）和 sync 引擎（Alembic 迁移用）。
自动适配 SQLite 和 MySQL，SQLite 默认启用外键约束。
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

# ── 判断数据库类型 ─────────────────────────
_is_sqlite = settings.DATABASE_URL.startswith("sqlite")

# ── 异步引擎（应用运行时）──────────────────
_async_engine_kwargs: dict = {"echo": settings.DEBUG}
if _is_sqlite:
    _async_engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    _async_engine_kwargs["pool_size"] = 5
    _async_engine_kwargs["max_overflow"] = 10

async_engine = create_async_engine(settings.DATABASE_URL, **_async_engine_kwargs)

async_session_factory = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# ── 同步引擎（Alembic 迁移用）──────────────
_sync_engine_kwargs: dict = {"echo": settings.DEBUG}
if _is_sqlite:
    _sync_engine_kwargs["connect_args"] = {"check_same_thread": False}

sync_engine = create_engine(settings.DATABASE_URL_SYNC, **_sync_engine_kwargs)


# ── SQLite：启用外键约束 ──────────────────
if _is_sqlite:

    @event.listens_for(sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


# ── ORM 基类 ─────────────────────────────
class Base(DeclarativeBase):
    pass


# ── 依赖注入：FastAPI 路由获取数据库会话 ────
async def get_db() -> AsyncSession:
    """FastAPI Depends 可用的异步会话生成器。"""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
