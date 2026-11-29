"""上传类接口在权限改造后的回归（教材导入 + 知识点资源上传）。

这两个接口都在 admin.py，本次权限改造把它俩从 `require_teacher`（只看角色）
换成了 `require_course_editor`（看课程归属）。业务逻辑没动，但需要确认：
owner 还能正常上传，别的老师会被挡住。

用法::

    python tests/test_upload_authz.py [base_url]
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

from _authx import register  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = f"{BASE}/api/v1"
SRC = "discrete-math"

FAILS: list[str] = []
PASSES = 0

TEXTBOOK_MD = """# 第1章 测试章节

## 命题与联结词

这是回归测试用的最小教材片段，用于验证上传 → 解析 → 挂载这条链路。

## 数理逻辑基础

第二小节，用来确认能切出多个小节。
""".encode("utf-8")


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
    cid = f"zz-up-{uuid.uuid4().hex[:6]}"
    print(f"测试课程：{cid}")

    async with httpx.AsyncClient(timeout=120, trust_env=False) as c:
        a_id, a_h, a_u = await register(API, c, role="teacher", name="上传测试A")
        b_id, b_h, b_u = await register(API, c, role="teacher", name="上传测试B")
        store.duplicate(SRC, cid)
        async with AsyncSessionLocal() as db:
            db.add(Course(id=cid, owner_id=a_id, name="上传测试课", direction="测试",
                          status="draft", source_path=f"packs/{cid}.yaml"))
            await db.commit()

        try:
            # ---------- 知识点资源上传 ----------
            files = {"file": ("讲义片段.md", TEXTBOOK_MD, "text/markdown")}
            r = await c.post(f"{API}/admin/{cid}/knowledge/upload-resource", files=files, headers=a_h)
            ok = r.status_code == 200
            body = r.json() if ok else {}
            check("owner 上传知识点资源", ok, f"→ {r.status_code}")
            check("返回可挂载的 url", bool(body.get("url")), str(body.get("url", ""))[:60])
            check("返回资源类型 doc", body.get("type") == "doc", body.get("type"))

            files2 = {"file": ("讲义片段.md", TEXTBOOK_MD, "text/markdown")}
            r = await c.post(f"{API}/admin/{cid}/knowledge/upload-resource", files=files2, headers=b_h)
            check("别的老师上传知识点资源 → 403", r.status_code == 403, f"→ {r.status_code}")

            # ---------- 教材导入 ----------
            files3 = {"file": ("回归教材.md", TEXTBOOK_MD, "text/markdown")}
            r = await c.post(f"{API}/admin/{cid}/textbook/upload",
                             params={"replace": "false"}, files=files3, headers=a_h)
            ok3 = r.status_code == 200
            b3 = r.json() if ok3 else {}
            check("owner 导入教材", ok3, f"→ {r.status_code}")
            check("解析出章节", int(b3.get("sections_count") or 0) > 0, b3.get("sections_count"))
            check("创建或复用了知识点",
                  int(b3.get("nodes_created") or 0) + int(b3.get("nodes_reused") or 0) > 0,
                  f"created={b3.get('nodes_created')} reused={b3.get('nodes_reused')}")
            check("挂了教材资源", int(b3.get("resources_added") or 0) > 0, b3.get("resources_added"))

            files4 = {"file": ("别人的教材.md", TEXTBOOK_MD, "text/markdown")}
            r = await c.post(f"{API}/admin/{cid}/textbook/upload",
                             params={"replace": "false"}, files=files4, headers=b_h)
            check("别的老师导入教材 → 403", r.status_code == 403, f"→ {r.status_code}")

            # ---------- 未登录 ----------
            files5 = {"file": ("匿名.md", TEXTBOOK_MD, "text/markdown")}
            r = await c.post(f"{API}/admin/{cid}/textbook/upload", files=files5)
            check("未登录导入教材 → 401", r.status_code == 401, f"→ {r.status_code}")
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
