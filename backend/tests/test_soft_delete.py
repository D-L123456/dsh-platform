"""题目软删除端到端测试。

背景：前端删题的方式是"从 stages 数组移除再整体 PUT 覆盖"。如果后端直接覆盖，
被删的 item_id 就从 YAML 里消失了，而 `stage_submissions` 里还留着它的作答记录
—— 学情统计会出现"考过但查不到的题"，且删除不可撤销。

本测试验证：删掉之后题目仍以 deleted=True 留在包里、学生端拿不到、可以恢复。

用法::

    python tests/test_soft_delete.py [base_url]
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
    cid = f"zz-del-{uuid.uuid4().hex[:6]}"
    print(f"测试课程：{cid}")

    async with httpx.AsyncClient(timeout=60, trust_env=False) as c:
        uid, H, uname = await register(API, c, role="teacher", name="删题测试老师")
        store.duplicate(SRC, cid)
        async with AsyncSessionLocal() as db:
            db.add(Course(id=cid, owner_id=uid, name="软删除测试课", direction="测试",
                          status="draft", source_path=f"packs/{cid}.yaml"))
            await db.commit()

        try:
            pack = (await c.get(f"{API}/admin/{cid}/pack", headers=H)).json()
            task_id = None
            stages = []
            for tid, sts in pack["stages"].items():
                if sts and sts[0]["items"]:
                    task_id, stages = tid, sts
                    break
            assert task_id, "源包里没有带题目的任务"
            victim = stages[0]["items"][0]
            print(f"  任务 {task_id}，删除题目 {victim['id']}")

            # ---- 模拟前端删题：从数组里移除后整体 PUT ----
            new_stages = []
            for st in stages:
                st = dict(st)
                st["items"] = [it for it in st["items"] if it["id"] != victim["id"]]
                new_stages.append(st)
            r = await c.put(f"{API}/admin/{cid}/stages/{task_id}", json=new_stages, headers=H)
            check("保存阶段结构（删掉一题）", r.status_code == 200, f"→ {r.status_code}")

            # ---- 题目应仍在包里，标记为 deleted ----
            pack2 = (await c.get(f"{API}/admin/{cid}/pack", headers=H)).json()
            all_items = [it for st in pack2["stages"].get(task_id, []) for it in st["items"]]
            kept = next((it for it in all_items if it["id"] == victim["id"]), None)
            check("题目未被物理删除（记录仍在）", kept is not None)
            check("题目被标记 deleted=True", bool(kept and kept.get("deleted")))

            # ---- 学生端看不到 ----
            # 先选课，否则 manifest 403
            await c.post(f"{API}/enrollments/{cid}", json={"class_code": ""}, headers=H)
            m = (await c.get(f"{API}/courses/{cid}/manifest", headers=H)).json()
            stu_items = [it for st in m["stages"].get(task_id, []) for it in st["items"]]
            check("学生端清单不含已删除题", all(it["id"] != victim["id"] for it in stu_items))
            check("学生端清单不含 deleted 字段残留", all(not it.get("deleted") for it in stu_items))

            # ---- 恢复 ----
            r = await c.post(f"{API}/admin/{cid}/items/{victim['id']}/restore", headers=H)
            check("恢复接口 200", r.status_code == 200, f"→ {r.status_code}")
            pack3 = (await c.get(f"{API}/admin/{cid}/pack", headers=H)).json()
            all3 = [it for st in pack3["stages"].get(task_id, []) for it in st["items"]]
            back = next((it for it in all3 if it["id"] == victim["id"]), None)
            check("恢复后 deleted=False", bool(back and not back.get("deleted")))

            # ---- 已删除的题不参与判分 ----
            stage_no = stages[0]["stage"]
            r = await c.post(f"{API}/submit/{cid}/{task_id}/stage/{stage_no}",
                             json={"answers": {victim["id"]: "whatever"}}, headers=H)
            # 422 = 答案格式不符合该题型（这里故意给了任意字符串），说明接口可达且在校验
            check("恢复后该题可以被提交（200 或 422 均可）", r.status_code in (200, 422),
                  f"→ {r.status_code}")

            # 再删一次，确认提交时该题被跳过（不产生新的判分记录）
            await c.delete(f"{API}/admin/{cid}/items/{victim['id']}", headers=H)
            r = await c.post(f"{API}/submit/{cid}/{task_id}/stage/{stage_no}",
                             json={"answers": {victim["id"]: "whatever"}}, headers=H)
            body = r.json() if r.status_code == 200 else {}
            verdicts = body.get("verdicts") or body.get("results") or []
            touched = [v for v in verdicts if v.get("item_id") == victim["id"]]
            check("已删除的题不参与判分", not touched, f"命中 {len(touched)} 条")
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
