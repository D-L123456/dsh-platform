"""强制让某些用户的登录全部失效（吊销 JWT）。

用法::

    # 让某个人的所有设备下线（改密码、怀疑账号被盗时用）
    python tools/revoke_sessions.py --user teacher01

    # 按 id
    python tools/revoke_sessions.py --id 24

    # 全员重新登录（比如怀疑密钥泄露后换了 JWT_SECRET）
    python tools/revoke_sessions.py --all

原理：把 users.token_version +1。token 里带着签发时的版本号，校验时与库里的值
比对，不一致就 401。这样不用维护"黑名单表"，也不用等 24 小时自然过期。
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

import asyncpg  # noqa: E402

from app.core.config import settings  # noqa: E402


def _dsn() -> str:
    """把 SQLAlchemy 的 DSN 转成 asyncpg 能吃的形式。"""
    url = settings.DATABASE_URL
    return url.replace("postgresql+asyncpg://", "postgresql://")


async def main() -> int:
    ap = argparse.ArgumentParser(description="吊销用户登录（token_version +1）")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--user", help="用户名")
    g.add_argument("--id", type=int, dest="user_id", help="用户 id")
    g.add_argument("--all", action="store_true", help="吊销所有用户的登录")
    args = ap.parse_args()

    conn = await asyncpg.connect(_dsn())
    try:
        if args.all:
            before = await conn.fetchval("select count(*) from users")
            await conn.execute("update users set token_version = coalesce(token_version,0) + 1")
            print(f"已吊销全部 {before} 个用户的登录，他们需要重新登录。")
            return 0

        where, param = ("username = $1", args.user) if args.user else ("id = $1", args.user_id)
        row = await conn.fetchrow(
            f"select id, username, name, coalesce(token_version,0) as tv from users where {where}", param
        )
        if row is None:
            print(f"找不到用户：{args.user or args.user_id}")
            return 1

        await conn.execute(
            f"update users set token_version = coalesce(token_version,0) + 1 where {where}", param
        )
        print(
            f"已吊销 {row['username']}（id={row['id']}, {row['name']}）的登录："
            f"token_version {row['tv']} → {row['tv'] + 1}"
        )
        print("该用户已签发的 token 立即失效，需要重新登录。")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
