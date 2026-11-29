"""给验证脚本动态签发教师 token。

为什么需要：脚本里写死的 JWT 会在 24 小时后过期（本项目 ACCESS_TOKEN_EXPIRE_HOURS=24），
过期后页面被路由守卫踢回首页/显示 403 空态，测试就会报"点不到元素"——看起来像 UI 坏了，
实际只是 token 死了。凡是需要教师身份的脚本都从这里取。

用法::

    from _auth_token import teacher_token
    TOKEN = teacher_token()          # 默认 owner id=24
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


async def _gen(user_id: int, role: str) -> str:
    import asyncpg

    from app.core.config import settings
    from app.core.security import create_access_token

    dsn = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        tv = await conn.fetchval(
            "select coalesce(token_version,0) from users where id = $1", user_id
        )
    finally:
        await conn.close()
    if tv is None:
        raise RuntimeError(f"用户 {user_id} 不存在，无法签发 token")
    return create_access_token(user_id, role, int(tv))


def teacher_token(user_id: int = 24) -> str:
    """现签一个教师 token（会带上库里当前的 token_version）。"""
    return asyncio.run(_gen(user_id, "teacher"))


def user_token(user_id: int, role: str = "student") -> str:
    return asyncio.run(_gen(user_id, role))
