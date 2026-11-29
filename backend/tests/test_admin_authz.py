"""admin 接口的**课程归属**校验（负向测试）。

背景：`app/api/v1/admin.py` 原本所有写接口只依赖 `require_teacher`
（只判断"是不是老师"），不判断"是不是这门课的老师"。结果是任意教师
拿别人的 course_id 就能改别人的课程内容 —— 与 `courses.py` 的
`can_edit_content` 两套标准。

本测试守住这条边界：B 老师操作 A 老师的课必须 403，A 操作自己的课必须 200。

用法::

    python tests/test_admin_authz.py [base_url]
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

import httpx
from sqlalchemy import delete

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.course import Course  # noqa: E402
from app.services.packs import get_store  # noqa: E402

# 直接跑脚本时 sys.path[0] 是 tests/，与其它测试保持一致的导入方式
from _authx import register  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = f"{BASE}/api/v1"
SRC = "discrete-math"  # 内容齐全的源包，复制一份用来建测试课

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


async def main() -> int:
    store = get_store()
    cid = f"zz-authz-{uuid.uuid4().hex[:6]}"
    print(f"测试课程：{cid}（owner = A 老师）")

    async with httpx.AsyncClient(timeout=40, trust_env=False) as c:
        a_id, a_h, a_u = await register(API, c, role="teacher", name="课程主人A")
        b_id, b_h, b_u = await register(API, c, role="teacher", name="别的老师B")
        print(f"  A = {a_u}(id={a_id})   B = {b_u}(id={b_id})")

        store.duplicate(SRC, cid)
        async with AsyncSessionLocal() as db:
            db.add(Course(id=cid, owner_id=a_id, name="权限测试课", direction="测试",
                          status="draft", source_path=f"packs/{cid}.yaml"))
            await db.commit()

        meta = {"id": cid, "name": "权限测试课（改名）", "direction": "测试"}
        try:
            # ---- 读 ----
            r = await c.get(f"{API}/admin/{cid}/pack", headers=a_h)
            check("A 读自己的课程包", r.status_code == 200, f"→ {r.status_code}")

            r = await c.get(f"{API}/admin/{cid}/pack", headers=b_h)
            check("B 读 A 的课程包 → 403", r.status_code == 403, f"→ {r.status_code}")

            # ---- 写 ----
            r = await c.put(f"{API}/admin/{cid}/course", json=meta, headers=b_h)
            check("B 改 A 的课程信息 → 403", r.status_code == 403, f"→ {r.status_code}")

            r = await c.put(f"{API}/admin/{cid}/levels", json=[], headers=b_h)
            check("B 改 A 的关卡 → 403", r.status_code == 403, f"→ {r.status_code}")

            r = await c.delete(f"{API}/admin/{cid}/items/whatever-id", headers=b_h)
            check("B 删 A 的题目 → 403", r.status_code == 403, f"→ {r.status_code}")

            r = await c.put(f"{API}/admin/{cid}/ability-dims", json=[], headers=b_h)
            check("B 改 A 的能力维度 → 403", r.status_code == 403, f"→ {r.status_code}")

            # ---- 主人自己 ----
            r = await c.put(f"{API}/admin/{cid}/course", json=meta, headers=a_h)
            check("A 改自己的课程信息 → 200", r.status_code == 200, f"→ {r.status_code}")

            # ---- 未登录 ----
            r = await c.get(f"{API}/admin/{cid}/pack")
            check("未登录读课程包 → 401/403", r.status_code in (401, 403), f"→ {r.status_code}")

            # ---- 学生账号 ----
            s_id, s_h, _ = await register(API, c, role="student", name="普通学生")
            r = await c.get(f"{API}/admin/{cid}/pack", headers=s_h)
            check("学生读后台课程包 → 403", r.status_code == 403, f"→ {r.status_code}")
        finally:
            store.delete(cid)
            async with AsyncSessionLocal() as db:
                await db.execute(delete(Course).where(Course.id == cid))
                await db.commit()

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
