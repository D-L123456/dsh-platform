"""把用户提升为教师 / 查看现有角色（首个教师引导用）。

用法（在 backend 目录执行）：

    python tools/promote_user.py --list
    python tools/promote_user.py teacher01
    python tools/promote_user.py teacher01 --role admin
    python tools/promote_user.py teacher01 --demote

为什么需要它：注册接口不再接受客户端传入的 role（审查报告 P0-3），
自助注册一律是学生。所以**全新部署时第一个教师只能由运维在服务器上创建**。
这是有意的：把"谁能当老师"从公网请求转移到有服务器权限的人手上。

数据库连接复用 backend/.env 里的 DATABASE_URL，无需额外配置。
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.base import User  # noqa: E402

VALID_ROLES = ("student", "teacher", "admin")


async def list_users() -> int:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(select(User.id, User.username, User.name, User.role).order_by(User.id))
        ).all()
    if not rows:
        print("库里还没有用户。请先注册一个账号，再执行本脚本。")
        return 0
    print(f"{'ID':>6}  {'USERNAME':<24} {'NAME':<16} ROLE")
    for r in rows:
        print(f"{r.id:>6}  {(r.username or '-'):<24} {(r.name or '-'):<16} {r.role or 'student'}")
    teachers = [r for r in rows if (r.role or "student") in ("teacher", "admin")]
    print(f"\n共 {len(rows)} 个用户，其中教师/管理员 {len(teachers)} 个。")
    return 0


async def set_role(username: str, role: str) -> int:
    if role not in VALID_ROLES:
        print(f"非法角色 {role!r}，可选：{', '.join(VALID_ROLES)}")
        return 2
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()
        if user is None:
            print(f"用户不存在：{username}")
            return 1
        old = user.role or "student"
        if old == role:
            print(f"{username} 当前已是 {role}，无需变更。")
            return 0
        user.role = role
        await db.commit()
    print(f"{username} 的角色：{old} -> {role}")
    print("提示：旧 token 里的 role 不再作为权限依据（角色以数据库为准），但为稳妥起见可让该用户重新登录。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="用户角色管理（首个教师引导）")
    parser.add_argument("username", nargs="?", help="要修改的用户名")
    parser.add_argument("--role", default="teacher", choices=VALID_ROLES, help="目标角色")
    parser.add_argument("--demote", action="store_true", help="降级为学生")
    parser.add_argument("--list", action="store_true", help="列出所有用户及其角色")
    args = parser.parse_args()

    if args.list or not args.username:
        return asyncio.run(list_users())
    role = "student" if args.demote else args.role
    return asyncio.run(set_role(args.username, role))


if __name__ == "__main__":
    sys.exit(main())
