"""测试账号辅助：注册 + 提升角色（仅测试用）。

背景：注册接口不再接受客户端传入的 role（审查报告 P0-3），自助注册一律是学生。
测试需要教师账号时只能走"注册成学生 → 直接改库"，因此统一收在这里。

这一层**只服务测试**，不参与任何生产路径。真机上创建教师请用
`python tools/promote_user.py <username>`。
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Dict, Tuple

import httpx

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select, update  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.base import User  # noqa: E402


async def promote(user_id: int, role: str = "teacher") -> None:
    """直接改库把用户提升到指定角色。"""
    async with AsyncSessionLocal() as db:
        await db.execute(update(User).where(User.id == user_id).values(role=role))
        await db.commit()


async def promote_username(username: str, role: str = "teacher") -> bool:
    """按用户名提权。测试里通常在"注册后、登录前"调用，让登录返回的 role 就是目标角色。"""
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()
        if user is None:
            return False
        user.role = role
        await db.commit()
    return True


async def register(
    api: str,
    client: httpx.AsyncClient,
    role: str = "student",
    name: str = "",
    password: str = "test_123456",
) -> Tuple[int, Dict[str, str], str]:
    """注册一个账号并返回 (user_id, auth_headers, username)。

    role != "student" 时，注册后再改库提权并重新登录（让返回体里的 role 与库一致）。
    """
    username = f"t_{role}_{uuid.uuid4().hex[:8]}"
    await client.post(
        f"{api}/auth/register",
        json={"username": username, "password": password, "name": name or username},
    )
    r = await client.post(f"{api}/auth/login", json={"username": username, "password": password})
    payload = r.json()
    user_id = int(payload.get("user_id") or 0)

    if role != "student" and user_id:
        await promote(user_id, role)
        r = await client.post(f"{api}/auth/login", json={"username": username, "password": password})
        payload = r.json()

    token = payload.get("token") or ""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return user_id, headers, username


def owner_headers(owner_id: int = 24) -> Dict[str, str]:
    """课程 owner 的 token（直签，不依赖密码）。

    用途：`POST /courses/{id}/duplicate` 等接口要求课程归属权限，测试若以匿名身份
    调用会 401 —— 那是正确行为，测试需要带上 owner 身份。
    """
    from app.core.security import create_access_token

    return {"Authorization": f"Bearer {create_access_token(owner_id, 'teacher', 0)}"}


#: 默认测试用 owner（本项目 8 门课的 owner 都是 id=24）
OWNER_H = owner_headers()
