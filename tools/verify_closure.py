"""补齐最后两段闭环验证。

A) 第 4 关以「学生身份」通关：含 SQL 实验题与编程题，走学生提交路径（trusted=False）
B) AI 出题落库闭环：AI 生成 → apply 写入学科包 → 学生看到 → 作答 → 判分
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path("D:/DSH")
sys.path.insert(0, str(ROOT / "backend"))
from sqlalchemy import update  # noqa: E402
from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.base import User  # noqa: E402
from app.models.course import CourseGrant  # noqa: E402
from app.services.packs import get_store  # noqa: E402

API = os.getenv("E2E_API", "http://127.0.0.1:8000/api/v1")
COURSE = "math-g1"
PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail and not ok else ""))
    PASS += bool(ok)
    FAIL += (not ok)


async def make_user(c, role, name):
    u = f"{role[:2]}_{uuid.uuid4().hex[:6]}"
    await c.post(f"{API}/auth/register",
                 json={"username": u, "password": "x_123456", "name": name})
    if role != "student":
        async with AsyncSessionLocal() as db:
            await db.execute(update(User).where(User.username == u).values(role=role))
            await db.commit()
    j = (await c.post(f"{API}/auth/login",
                      json={"username": u, "password": "x_123456"})).json()
    return int(j.get("user_id") or 0), {"Authorization": f"Bearer {j.get('token','')}"}


def answer_of(item):
    p, t = item.payload, item.type
    if t == "choice":
        return p["answer"]
    if t == "multi_choice":
        return p["answers"]
    if t == "judge":
        return p["answer"]
    if t == "fill_blank":
        return [b["accept"][0] for b in p["blanks"]]
    if t == "order":
        return p["items"]
    if t == "line_match":
        return {"mapping": {str(i): pr["right"] for i, pr in enumerate(p["pairs"])}}
    if t == "short_answer":
        return p.get("reference") or "（略）"
    if t == "sql_exec":
        return {"sql": p["expected_sql"]}
    if t == "code_run":
        return {"code": p["solution"]}
    return None


async def part_a(c):
    print("\n=== A) 第 4 关：学生身份通关（含 SQL + 编程）===")
    pack = get_store().load(COURSE, use_cache=False)
    uid, H = await make_user(c, "student", "第四关学生")
    print(f"  学生 uid={uid}")

    tasks = [t.id for lv in pack.levels if lv.lv == 4 for t in lv.tasks]
    print(f"  第 4 关任务: {tasks}")

    results = {}
    for tid in tasks:
        for st in pack.stages[tid]:
            answers = {it.id: answer_of(it) for it in st.items}
            r = await c.post(f"{API}/submit/{COURSE}/{tid}/stage/{st.stage}",
                             headers=H, json={"answers": answers, "elapsed_ms": 45000})
            ok = r.status_code == 200
            body = r.json() if ok else {}
            results[(tid, st.stage)] = body
            check(f"{tid} 阶段{st.stage}（{st.title}）提交", ok,
                  f"{r.status_code} {r.text[:140]}")
            if ok:
                for v in body.get("verdicts", []):
                    if v["type"] in ("sql_exec", "code_run"):
                        check(f"  {v['item_id']}({v['type']}) 判分 = {v['score']}",
                              v["score"] == 100, str(v.get("feedback"))[:120])

    done = sorted({tid for (tid, st), b in results.items()
                   if b.get("task_completed") and b.get("stage") == 2})
    check("第 4 关 4 个子任务全部完成", done == sorted(tasks), f"completed={done}")

    r = await c.get(f"{API}/submit/{COURSE}/progress", headers=H)
    prog = r.json()
    check("进度里含第 4 关任务", set(tasks).issubset(set(prog.get("completed_tasks") or [])),
          f"{prog.get('completed_tasks')}")
    return uid


async def part_b(c):
    print("\n=== B) AI 出题落库闭环 ===")
    tid, TH = await make_user(c, "teacher", "闭环教师")
    # 新权限模型：改课需要该课的 content_edit 授权（模拟课程创建者批准）
    async with AsyncSessionLocal() as db:
        db.add(CourseGrant(course_id=COURSE, grantee_id=tid,
                           scope="content_edit", granted_by=1))
        await db.commit()
    probe = f"zz-ai-{uuid.uuid4().hex[:5]}"

    # 复制课程现在只有 owner 能做（B 复制等于把 A 的内容带走）。
    # 测试里直接落盘 + 登记归属，模拟"这是这名老师自己建的课"。
    from app.models.course import Course
    get_store().duplicate(COURSE, probe, "AI闭环验证副本")
    async with AsyncSessionLocal() as db:
        db.add(Course(id=probe, owner_id=tid, name="AI闭环验证副本", direction="测试",
                      status="published", source_path=f"packs/{probe}.yaml"))
        await db.commit()
    check("准备测试用课程（本地复制 + 登记归属）", get_store().exists(probe))

    before = get_store().load(probe, use_cache=False)
    before_ids = {it.id for it in before.stages["1.1"][0].items}
    print(f"  生成前 1.1 阶段0 题目: {sorted(before_ids)}")

    r = await c.post(f"{API}/admin/{probe}/agent/generate-items", headers=TH, json={
        "task_id": "1.1", "type_id": "choice", "count": 1, "difficulty": 2,
        "knowledge_point": "集合的表示法", "apply": True,
    })
    check("AI 出题 + 落库（apply=true）", r.status_code == 200, f"{r.status_code} {r.text[:160]}")
    gen = r.json() if r.status_code == 200 else {}
    check("服务端接受了至少 1 道题", len(gen.get("items") or []) >= 1 and (gen.get("accepted") or 0) >= 1,
          f"generated={gen.get('generated')} accepted={gen.get('accepted')} "
          f"rejected={len(gen.get('rejected') or [])} items={len(gen.get('items') or [])}")

    after = get_store().load(probe, use_cache=False)
    after_items = after.stages["1.1"][0].items
    after_ids = {it.id for it in after_items}
    new_ids = after_ids - before_ids
    check("学科包里真的多了新题", bool(new_ids), f"新增={sorted(new_ids)}")

    if new_ids:
        nid = sorted(new_ids)[0]
        new_item = next(it for it in after_items if it.id == nid)
        print(f"  新题 {nid}: {new_item.payload.get('stem','')[:50]}")

        # 学生视角：能读到这道新题，并能作答判分
        sid, SH = await make_user(c, "student", "AI题学生")
        r = await c.post(f"{API}/submit/{probe}/1.1/stage/0", headers=SH,
                         json={"answers": {it.id: answer_of(it) for it in after_items},
                               "elapsed_ms": 20000})
        check("学生提交含 AI 新题的阶段", r.status_code == 200, f"{r.status_code} {r.text[:160]}")
        if r.status_code == 200:
            body = r.json()
            judged = {v["item_id"]: v for v in body.get("verdicts", [])}
            check("AI 新题被真正判分", nid in judged, f"判分题目={sorted(judged)}")
            if nid in judged:
                check(f"AI 新题得分 = {judged[nid]['score']}",
                      judged[nid]["score"] == 100, str(judged[nid].get("feedback"))[:120])
            check("阶段总分（学生按标准答案作答）", body.get("stage_score") == 100,
                  f"stage_score={body.get('stage_score')}")

    # 清理验证副本
    r = await c.delete(f"{API}/courses/{probe}", headers=TH)
    check("清理验证副本", r.status_code == 200, f"{r.status_code}")


async def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    async with httpx.AsyncClient(timeout=300) as c:
        if only != "b":
            await part_a(c)
        if only != "a":
            await part_b(c)
    print(f"\n===== 通过 {PASS} 项，失败 {FAIL} 项 =====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
