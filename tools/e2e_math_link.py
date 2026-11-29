"""端到端联调：高一数学（math-g1）完整链路。

覆盖：
1. 教师建号（注册 + 提权）
2. 学科包读取（5 关 / 13 任务 / 39 阶段）
3. AI 出题（选择题 + 编程题，验证服务端约束）
4. 教师试跑 SQL 题（验证 env_templates 建工作区）
5. 学生完成第 1 关全部 3 个子任务 × 3 个阶段
6. 进度 / 能力 / 排行榜 / 断点续做
7. AI 助学对话

用法：python /tmp/e2e_math.py
"""
import asyncio
import json
import os
import sys
import uuid

import httpx

sys.path.insert(0, "D:/DSH/backend")
from sqlalchemy import update  # noqa: E402
from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.base import User  # noqa: E402
from app.models.course import CourseGrant  # noqa: E402
from app.services.packs import get_store  # noqa: E402

API = os.getenv("E2E_API", "http://127.0.0.1:8000/api/v1")
COURSE = "math-g1"
PASS, FAIL = 0, 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail and not ok else ""))
    PASS += ok
    FAIL += (not ok)


async def register(c, role, name):
    uname = f"e2e_{role}_{uuid.uuid4().hex[:6]}"
    await c.post(f"{API}/auth/register",
                 json={"username": uname, "password": "e2e_123456", "name": name})
    if role != "student":
        async with AsyncSessionLocal() as db:
            await db.execute(update(User).where(User.username == uname).values(role=role))
            await db.commit()
    r = await c.post(f"{API}/auth/login", json={"username": uname, "password": "e2e_123456"})
    j = r.json()
    return int(j.get("user_id") or 0), {"Authorization": f"Bearer {j.get('token','')}"}


def correct_answer(item):
    """按题型从 payload 里推出标准答案（保证学生这次全对）。"""
    p = item.payload
    t = item.type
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
        # 注意：连线题的作答格式是 {"mapping": {序号或左项: 右项}}，
        # 直接传一个扁平 dict 会被判 0 分（契约不够直观，已记录）。
        return {"mapping": {str(i): pr["right"] for i, pr in enumerate(p["pairs"])}}
    if t == "short_answer":
        return p.get("reference") or "（略）"
    if t == "sql_exec":
        return {"sql": p["expected_sql"]}
    if t == "code_run":
        return {"code": p["solution"]}
    return None


async def main():
    pack = get_store().load(COURSE, use_cache=False)
    tasks_by_level = {lv.lv: [t.id for t in lv.tasks] for lv in pack.levels}

    async with httpx.AsyncClient(timeout=180, trust_env=False) as c:
        uid_t, TH = await register(c, "teacher", "联调教师")
        # 新权限模型：后台写接口要求课程归属/授权，这里给联调教师一份 content_edit
        async with AsyncSessionLocal() as db:
            db.add(CourseGrant(course_id=COURSE, grantee_id=uid_t,
                               scope="content_edit", granted_by=1))
            await db.commit()
        uid_s, SH = await register(c, "student", "联调学生")
        print(f"\n教师 uid={uid_t} · 学生 uid={uid_s}")

        # ---------------- 1. 学科包结构 ----------------
        print("\n== 1) 学科包结构 ==")
        r = await c.get(f"{API}/admin/{COURSE}/pack", headers=TH)
        ok = r.status_code == 200
        check("教师可读取学科包", ok, f"status={r.status_code} {r.text[:120]}")
        data = r.json() if ok else {}
        lv_counts = {lv["lv"]: len(lv.get("tasks") or []) for lv in data.get("levels", [])}
        check("5 个关卡且任务分布为 3/2/2/4/2",
              lv_counts == {1: 3, 2: 2, 3: 2, 4: 4, 5: 2}, str(lv_counts))
        kg = data.get("knowledge") or {}
        check("知识图谱有层级（节点 19 / 边 9）",
              len(kg.get("nodes") or []) == 19 and len(kg.get("edges") or []) == 9,
              f"nodes={len(kg.get('nodes') or [])} edges={len(kg.get('edges') or [])}")
        parents = {n.get("parent") for n in (kg.get("nodes") or []) if n.get("parent")}
        check("存在父子层级（知识点挂在主题下）", len(parents) >= 5, f"父节点={sorted(parents)}")

        # ---------------- 2. AI 出题 ----------------
        print("\n== 2) AI 出题 ==")
        r = await c.post(f"{API}/admin/{COURSE}/agent/generate-items", headers=TH, json={
            "task_id": "1.1", "type_id": "choice", "count": 2, "difficulty": 3,
            "knowledge_point": "集合的表示法", "apply": False,
        })
        check("AI 生成选择题（HTTP 200）", r.status_code == 200, r.text[:200])
        gen = r.json() if r.status_code == 200 else {}
        items = gen.get("items") or []
        check("至少产出 1 道合规选择题", len(items) >= 1,
              f"generated={gen.get('generated')} accepted={gen.get('accepted')} rejected={len(gen.get('rejected') or [])}")
        if items:
            p0 = items[0].get("payload") or {}
            check("选择题含 stem / options / answer",
                  bool(p0.get("stem")) and len(p0.get("options") or []) >= 2 and isinstance(p0.get("answer"), int),
                  json.dumps(p0, ensure_ascii=False)[:150])

        r = await c.post(f"{API}/admin/{COURSE}/agent/generate-items", headers=TH, json={
            "task_id": "4.4", "type_id": "code_run", "count": 1, "difficulty": 3,
            "knowledge_point": "数组求和", "apply": False,
        })
        check("AI 生成编程题（HTTP 200）", r.status_code == 200, r.text[:200])
        gen2 = r.json() if r.status_code == 200 else {}
        code_items = gen2.get("items") or []
        print(f"     programming: accepted={gen2.get('accepted')} rejected={len(gen2.get('rejected') or [])}")
        if code_items:
            cp = code_items[0].get("payload") or {}
            check("AI 编程题符合函数式契约（judge_mode=return + function_name + input/expected）",
                  cp.get("judge_mode") == "return" and bool(cp.get("function_name"))
                  and all("input" in tc and "expected" in tc for tc in (cp.get("testcases") or [])),
                  json.dumps(cp, ensure_ascii=False)[:200])
        else:
            rej = (gen2.get("rejected") or [])
            detail = rej[0]["problems"][:2] if rej else "无产出"
            check("AI 编程题被服务端约束校验（不合规则拒收）", False, str(detail)[:200])

        # ---------------- 3. 教师试跑 SQL 题 ----------------
        print("\n== 3) 教师试跑 SQL 题（验证学科包驱动的工作区） ==")
        sql_item = None
        for st in pack.stages.get("4.3", []):
            for it in st.items:
                if it.type == "sql_exec":
                    sql_item = it
                    break
            if sql_item:
                break
        if sql_item:
            r = await c.post(f"{API}/admin/{COURSE}/items/preview", headers=TH, json={
                "type_id": "sql_exec",
                "payload": sql_item.payload,
                "answer": {"sql": sql_item.payload["expected_sql"]},
            })
            ok = r.status_code == 200
            v = r.json() if ok else {}
            check("教师试跑 SQL 得满分（说明模板建表成功）",
                  ok and v.get("score") == 100,
                  f"status={r.status_code} score={v.get('score')} feedback={v.get('feedback')}")

        # ---------------- 4. 学生通关第 1 关 ----------------
        print("\n== 4) 学生完成第 1 关全部子任务 ==")
        level1 = tasks_by_level[1]
        stage_results = []
        for tid in level1:
            for st in pack.stages[tid]:
                answers = {}
                for it in st.items:
                    answers[it.id] = correct_answer(it)
                r = await c.post(
                    f"{API}/submit/{COURSE}/{tid}/stage/{st.stage}",
                    headers=SH, json={"answers": answers, "elapsed_ms": 60000},
                )
                ok = r.status_code == 200
                body = r.json() if ok else {}
                stage_results.append((tid, st.stage, ok, body.get("stage_score"), body.get("task_completed")))
                check(f"{tid} 阶段{st.stage}（{st.title}）提交成功", ok,
                      f"status={r.status_code} {r.text[:160]}")

        print("\n    逐阶段得分：")
        for tid, st, ok, sc, done in stage_results:
            print(f"      {tid} 阶段{st}: score={sc} task_completed={done}")

        completed = sorted({tid for tid, st, ok, sc, done in stage_results if done})
        check("第 1 关 3 个子任务全部完成", completed == sorted(level1),
              f"completed={completed} 期望={sorted(level1)}")

        # ---------------- 5. 进度 / 能力 / 排行榜 ----------------
        print("\n== 5) 进度与排行 ==")
        r = await c.get(f"{API}/submit/{COURSE}/progress", headers=SH)
        prog = r.json() if r.status_code == 200 else {}
        check("进度接口返回已完成任务", set(prog.get("completed_tasks") or []) == set(level1),
              f"completed={prog.get('completed_tasks')}")
        check("能力向量已计算", bool(prog.get("abilities")), str(prog.get("abilities"))[:120])
        check("星级/进度有值", (prog.get("stars") or 0) > 0 and bool(prog.get("progress")),
              f"stars={prog.get('stars')} progress={prog.get('progress')}")

        r = await c.get(f"{API}/submit/{COURSE}/leaderboard", headers=SH, params={"scope": "global"})
        lb = r.json() if r.status_code == 200 else {}
        me = lb.get("me") or {}
        # 名次取决于同榜其他人，这里只断言"在榜上且完成数为 3"
        check("排行榜里能看到自己且完成 3 个任务",
              (me.get("rank") or 0) >= 1 and me.get("completed") == 3,
              f"me={json.dumps(me, ensure_ascii=False)[:160]}")

        r = await c.get(f"{API}/submit/{COURSE}/{level1[0]}/state", headers=SH)
        state = r.json() if r.status_code == 200 else {}
        check("断点续做能读回作答", len(state.get("answers") or []) >= 3,
              f"answers={len(state.get('answers') or [])}")

        # ---------------- 6. AI 助学 ----------------
        print("\n== 6) AI 助学 ==")
        r = await c.post(f"{API}/ai/chat", headers=SH, json={
            "messages": [{"role": "user", "content": "集合的列举法和描述法有什么区别？请举一个例子。"}],
            "stream": False, "course_id": COURSE, "task_id": "1.1",
        })
        body_text = r.text or ""
        check("AI 助学返回 200", r.status_code == 200, f"status={r.status_code} {body_text[:150]}")
        answer = ""
        try:
            j = r.json()
            answer = j.get("content") or (j.get("message") or {}).get("content") or ""
        except Exception:
            answer = body_text
        check("AI 助学给出了实质回答（>40 字）", len(str(answer)) > 40, str(answer)[:120])

    print(f"\n===== 通过 {PASS} 项，失败 {FAIL} 项 =====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
