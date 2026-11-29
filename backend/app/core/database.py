"""数据库连接与会话。

`DB_SCHEMA` 决定平台自身表（users / classes / task_completions …）落在哪个 schema。
默认 `public` —— 通用模板不该带学科色彩；存量部署用 `.env` 的
`DB_SCHEMA=bank_schema` 即可兼容，无需改代码。
"""
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text

from app.core.config import settings


def search_path() -> str:
    """平台默认 search_path：业务 schema + public 兜底。

    学生沙箱**不用**这个值 —— 它只允许 `user_{id}`（见 api/v1/sql.py），
    否则学生会看到平台自身的表。
    """
    return f"{settings.DB_SCHEMA}, public"


# 连接池显式配置：默认 pool_size=5 / max_overflow=10 意味着同时最多 15 个连接，
# 30 个并发读报告时会有近一半排队超时（实测 20/30 成功）。
# 上限调到 20+30=50，留足 PostgreSQL 默认 max_connections=100 的余量。
import os as _os

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True,
    pool_pre_ping=True,
    pool_size=int(_os.getenv("DB_POOL_SIZE", "20")),
    max_overflow=int(_os.getenv("DB_MAX_OVERFLOW", "30")),
    pool_timeout=int(_os.getenv("DB_POOL_TIMEOUT", "30")),
    pool_recycle=1800,
    connect_args={"server_settings": {"search_path": search_path()}},
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            await session.execute(text(f"SET search_path TO {search_path()}"))
            yield session
        finally:
            await session.close()
