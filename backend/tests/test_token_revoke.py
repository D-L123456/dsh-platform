"""会话吊销（token_version）端到端测试。

场景：token 没过期，但服务端把它作废了 —— 改密码、踢下线、怀疑泄露时都需要这个能力。
没有 token_version 时只能等 JWT 自然过期（本项目是 24 小时）。

用法::

    python tests/test_token_revoke.py [base_url]
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

import httpx
from sqlalchemy import update

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.base import User  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = f"{BASE}/api/v1"

FAILS: list[str] = []
PASSES = 0


def check(name: str, cond: bool, extra: object = "") -> bool:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [PASS] {name} {extra}".rstrip())
    else:
        FAILS.append(name)
        print(f"  [FAIL] {name} {extra}".rstrip())
    return cond


async def bump_version(user_id: int) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(User)
            .where(User.id == user_id)
            .values(token_version=User.token_version + 1)
        )
        await db.commit()


async def main() -> int:
    uname = f"tv_{uuid.uuid4().hex[:8]}"
    pwd = "tv_123456"
    async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
        await c.post(f"{API}/auth/register", json={"username": uname, "password": pwd, "name": "会话测试"})
        r = await c.post(f"{API}/auth/login", json={"username": uname, "password": pwd})
        payload = r.json()
        uid = int(payload.get("user_id") or 0)
        token = payload.get("token") or ""
        H = {"Authorization": f"Bearer {token}"}
        check("登录成功", bool(token) and uid > 0, f"uid={uid}")

        r = await c.get(f"{API}/auth/me", headers=H)
        check("吊销前：token 可用", r.status_code == 200, f"→ {r.status_code}")

        # ---- 吊销 ----
        await bump_version(uid)

        r = await c.get(f"{API}/auth/me", headers=H)
        check("吊销后：旧 token 立即 401", r.status_code == 401, f"→ {r.status_code}")

        r = await c.get(f"{API}/me/courses", headers=H)
        check("吊销后：业务接口也 401", r.status_code == 401, f"→ {r.status_code}")

        # ---- 重新登录应拿到可用 token ----
        r = await c.post(f"{API}/auth/login", json={"username": uname, "password": pwd})
        new_token = r.json().get("token") or ""
        r2 = await c.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {new_token}"})
        check("重新登录后新 token 可用", r2.status_code == 200, f"→ {r2.status_code}")

        # ---- 新 token 不应被上一步的吊销影响 ----
        r3 = await c.get(f"{API}/auth/me", headers=H)
        check("旧 token 仍然失效", r3.status_code == 401, f"→ {r3.status_code}")

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：")
        for f in FAILS:
            print("  -", f)
        return 1
    print(f"全部通过（{PASSES} 项）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
