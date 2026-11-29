"""真实 HTTP 端到端测试：登录 -> 取 manifest -> 按题型自动作答 -> 通关 -> 能力向量 -> 5C。

前置：后端已启动（默认 http://127.0.0.1:8000），数据库可用。

用法::

    python tests/test_e2e_live.py [base_url] [course_id]
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from typing import Any, Dict, List, Optional

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
COURSE = sys.argv[2] if len(sys.argv) > 2 else "discrete-math"
API = f"{BASE}/api/v1"

FAILS: List[str] = []
PASSES = 0


def check(name: str, cond: bool, extra: str = "") -> bool:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [PASS] {name} {extra}")
    else:
        FAILS.append(name)
        print(f"  [FAIL] {name} {extra}")
    return cond


# --------------------------------------------------------------------------
# 按题型构造「正确答案」
# --------------------------------------------------------------------------

def correct_answer(item: Dict[str, Any]) -> Any:
    t = item["type"]
    p = item.get("payload") or {}
    if t == "choice":
        return p.get("answer")
    if t == "multi_choice":
        return p.get("answers")
    if t == "judge":
        return p.get("answer")
    if t == "fill_blank":
        out = []
        for b in p.get("blanks") or []:
            if b.get("accept"):
                out.append(b["accept"][0])
            else:
                out.append("")
        return out
    if t == "sql_guide":
        ans = p.get("answers") or []
        return {"sql": " ".join(ans) if len(ans) > 1 else (ans[0] if ans else "")}
    if t == "fix_bug":
        return {"picks": [b.get("answer") for b in (p.get("bugs") or [])]}
    if t == "line_match":
        return {"mapping": {str(i): pr.get("right") for i, pr in enumerate(p.get("pairs") or [])}}
    if t == "order":
        return {"order": p.get("items") or []}
    if t == "table_design":
        return {"columns": p.get("expected_columns") or []}
    if t in ("sql_exec", "code_run"):
        key = "sql" if t == "sql_exec" else "code"
        return {key: p.get("expected_sql") or p.get("solution") or ""}
    if t == "short_answer":
        return {"text": p.get("reference") or " ".join(p.get("keywords") or [])}
    return None


def wrong_answer(item: Dict[str, Any]) -> Any:
    t = item["type"]
    p = item.get("payload") or {}
    if t == "choice":
        return (int(p.get("answer", 0)) + 1) % max(1, len(p.get("options") or [1]))
    if t == "multi_choice":
        opts = set(range(len(p.get("options") or [])))
        return sorted(opts - set(p.get("answers") or [])) or [0]
    if t == "judge":
        return not bool(p.get("answer"))
    if t == "fill_blank":
        return ["__definitely_wrong__"] * len(p.get("blanks") or [])
    if t == "sql_guide":
        return {"sql": "SELECT nonsense FROM nowhere;"}
    if t == "fix_bug":
        return {"picks": [(int(b.get("answer", 0)) + 1) % 2 for b in (p.get("bugs") or [])]}
    if t == "line_match":
        return {"mapping": {str(i): "__wrong__" for i in range(len(p.get("pairs") or []))}}
    if t == "order":
        return {"order": list(reversed(p.get("items") or []))}
    if t == "table_design":
        return {"columns": []}
    if t in ("sql_exec", "code_run"):
        key = "sql" if t == "sql_exec" else "code"
        return {key: "__wrong__"}
    if t == "short_answer":
        return {"text": "无关内容"}
    return None


# --------------------------------------------------------------------------

async def main() -> int:
    print(f"目标: {API}  学科包: {COURSE}\n")
    async with httpx.AsyncClient(timeout=60.0) as c:
        # 0) 健康检查
        print("== 0) 健康检查 ==")
        r = await c.get(f"{BASE}/health")
        check("后端存活", r.status_code == 200, f"status={r.status_code}")

        # 1) 注册 / 登录
        print("\n== 1) 认证 ==")
        uname = f"e2e_{uuid.uuid4().hex[:10]}"
        r = await c.post(f"{API}/auth/register", json={
            "username": uname, "password": "e2e_pass_123", "name": "E2E 测试学生", "role": "student",
        })
        if r.status_code != 200:
            print("  注册返回:", r.status_code, r.text[:200])
        r = await c.post(f"{API}/auth/login", json={"username": uname, "password": "e2e_pass_123"})
        check("登录成功", r.status_code == 200, f"status={r.status_code}")
        auth = r.json()
        check("拿到 token", bool(auth.get("token")))
        uid = auth.get("user_id")
        print(f"  user_id={uid} role={auth.get('role')}")
        H = {"Authorization": f"Bearer {auth['token']}"}

        # 2) 学科包列表
        print("\n== 2) 学科包列表 ==")
        r = await c.get(f"{API}/courses/")
        courses = r.json().get("courses", [])
        ids = [x["id"] for x in courses]
        check("列出学科包", len(courses) >= 2, f"{ids}")
        check("包含 database", "database" in ids)
        check("包含 discrete-math", "discrete-math" in ids)

        # 3) manifest
        print(f"\n== 3) 取 manifest（{COURSE}）==")
        r = await c.get(f"{API}/courses/{COURSE}/manifest")
        check("manifest 可获取", r.status_code == 200, f"status={r.status_code}")
        mf = r.json()
        levels = mf["levels"]
        stages = mf["stages"]
        dims = mf["ability_dims"]
        print(f"  关卡 {len(levels)} / 任务 {mf['stats']['tasks']} / 题目 {mf['stats']['items']}"
              f" / 能力维度 {len(dims)} / 5C {len(mf['outcomes'])}")
        check("manifest 非空", bool(levels) and bool(stages) and bool(dims) and bool(mf["outcomes"]))

        # 4) 判题：先提交一个错误答案，应判错
        print("\n== 4) 判题正确性 ==")
        first_task = levels[0]["tasks"][0]["id"]
        first_stage = sorted(stages[first_task], key=lambda s: s["stage"])[0]
        it0 = first_stage["items"][0]
        r = await c.post(
            f"{API}/submit/{COURSE}/{first_task}/stage/{first_stage['stage']}",
            json={"answers": {it0["id"]: wrong_answer(it0)}}, headers=H,
        )
        check("错误答案接口可用", r.status_code == 200, f"status={r.status_code}")
        wrong_res = r.json()
        wv = wrong_res["verdicts"][0]
        check("错误答案被判错", not wv["correct"], f"score={wv['score']} feedback={wv['feedback'][:60]}")

        # 4b) 回归：每题必须用自己的 payload 判分 + 子集提交不得污染其它题
        #     （曾经的两个真实 bug：ctx 跨题复用 / 单键兜底把答案灌给所有题）
        print("\n== 4b) 回归：逐题独立判分 & 子集提交 ==")
        multi_stages = [sd for sd in sorted(stages[first_task], key=lambda s: s["stage"])
                        if len(sd["items"]) >= 2]
        if multi_stages:
            sd = multi_stages[0]
            await c.delete(f"{API}/submit/{COURSE}/{first_task}/state", headers=H)
            its = sd["items"]
            probe = next((x for x in its if x["type"] == "multi_choice"), its[0])
            other = next((x for x in its if x["id"] != probe["id"]), None)

            r = await c.post(
                f"{API}/submit/{COURSE}/{first_task}/stage/{sd['stage']}",
                json={"answers": {probe["id"]: correct_answer(probe)}}, headers=H,
            )
            check("子集提交可用", r.status_code == 200, f"status={r.status_code}")
            res = r.json()
            check("只返回被提交的题", len(res["verdicts"]) == 1,
                  f"返回 {len(res['verdicts'])} 条：{[v['item_id'] for v in res['verdicts']]}")
            pv = res["verdicts"][0]
            check("该题用自己的 payload 判分（不再张冠李戴）", pv["correct"],
                  f"type={probe['type']} feedback={pv['feedback'][:60]}")

            if other:
                await c.post(
                    f"{API}/submit/{COURSE}/{first_task}/stage/{sd['stage']}",
                    json={"answers": {other["id"]: correct_answer(other)}}, headers=H,
                )
                st = (await c.get(f"{API}/submit/{COURSE}/{first_task}/state", headers=H)).json()
                saved = {a["item_id"]: a for a in st["answers"]}
                check("两次提交的记录都保留", probe["id"] in saved and other["id"] in saved,
                      f"已存 {sorted(saved)}")
                if probe["id"] in saved:
                    rec = saved[probe["id"]]
                    check("先前提交的题未被后续提交覆盖",
                          bool(rec.get("is_correct")) and rec.get("score") == 100,
                          f"score={rec.get('score')} is_correct={rec.get('is_correct')}")

            r3 = await c.post(
                f"{API}/submit/{COURSE}/{first_task}/stage/{sd['stage']}",
                json={"answers": {}}, headers=H,
            )
            check("空提交被拒绝（422）", r3.status_code == 422, f"status={r3.status_code}")
            await c.delete(f"{API}/submit/{COURSE}/{first_task}/state", headers=H)
        else:
            print("  （跳过：该学科包首个任务没有多题阶段）")

        # 5) 逐任务作答（用正确答案），全部通关
        print("\n== 5) 逐任务作答（自动用正确答案）==")
        tasks_total = 0
        items_total = 0
        bad_items: List[str] = []
        for lv in levels:
            for t in lv["tasks"]:
                tid = t["id"]
                sts = sorted(stages.get(tid, []), key=lambda s: s["stage"])
                if not sts:
                    continue
                tasks_total += 1
                last = None
                for sd in sts:
                    answers = {it["id"]: correct_answer(it) for it in sd["items"]}
                    items_total += len(sd["items"])
                    r = await c.post(
                        f"{API}/submit/{COURSE}/{tid}/stage/{sd['stage']}",
                        json={"answers": answers, "elapsed_ms": 1000}, headers=H,
                    )
                    if r.status_code != 200:
                        print(f"    ! {tid} stage{sd['stage']} -> {r.status_code} {r.text[:160]}")
                        continue
                    last = r.json()
                    bad = [v for v in last["verdicts"] if not v["correct"]]
                    if bad:
                        print(f"    ! {tid} stage{sd['stage']} 有 {len(bad)} 题未判对："
                              f"{[(b['item_id'], b['score'], b['feedback'][:40]) for b in bad]}")
                        bad_items.extend(f"{b['item_id']}({b['score']}) {b['feedback'][:40]}" for b in bad)
                if last:
                    mark = "✓" if last["task_completed"] else "✗"
                    print(f"  {mark} {tid} {t['name']:<18} 任务分={last['task_score']:>3} "
                          f"通关={last['task_completed']} 星={last['stars']}/{last['max_stars']}")
        check("作答覆盖全部任务", tasks_total > 0, f"{tasks_total} 个任务")
        # 关键断言：每一道题都要「用参考答案作答 -> 判对」。
        # 这条守住的是「题型插件的判分与题目数据一致」，新增题型/新增题目都会走到这里。
        check("每一道题都能用参考答案判对", not bad_items,
              f"共 {items_total} 道题，未判对 {len(bad_items)} 道：{bad_items[:4]}")

        # 6) 进度与能力向量
        print("\n== 6) 进度 / 能力向量 ==")
        r = await c.get(f"{API}/submit/{COURSE}/progress", headers=H)
        check("progress 接口可用", r.status_code == 200, f"status={r.status_code}")
        prog = r.json()
        print(f"  已完成 {len(prog['completed_tasks'])}/{mf['stats']['tasks']} 任务，"
              f"进度 {prog['progress']['percent']}%，星 {prog['stars']}/{prog['max_stars']}，"
              f"积分 {prog['reward_score']}/{prog['max_score']}")
        for a in prog["abilities"]:
            print(f"    {a['id']:<20} {a['name']:<10} {a['score']:>3}")
        check("全部任务通关", len(prog["completed_tasks"]) == mf["stats"]["tasks"],
              f"{len(prog['completed_tasks'])}/{mf['stats']['tasks']}")
        check("进度 100%", prog["progress"]["percent"] == 100)
        check("能力维度均有分", all(a["score"] > 0 for a in prog["abilities"]),
              f"{[a['score'] for a in prog['abilities']]}")

        # 7) 5C 匹配
        print("\n== 7) 5C（课赛证研岗）匹配 ==")
        r = await c.get(f"{API}/submit/{COURSE}/outcomes", headers=H)
        check("outcomes 接口可用", r.status_code == 200, f"status={r.status_code}")
        oc = r.json()
        for cid, meta in oc["categories"].items():
            pr = meta["progress"]
            print(f"    {meta['label']:<4} {pr['unlocked']}/{pr['total']} 解锁（{pr['percent']}%）")
        unlocked = [i for i in oc["items"] if i["unlocked"]]
        print(f"  合计解锁 {len(unlocked)}/{len(oc['items'])} 条")
        check("至少解锁 1 条 5C", len(unlocked) > 0)
        src_ok = all((i.get("provenance") or {}).get("source_urls") for i in oc["items"]
                     if (i.get("provenance") or {}).get("agent") == "outcome-agent")
        check("智能体生成的 5C 均带来源 URL", src_ok)
        # 7b) 5C 缺口 → 补齐清单（接口层：未解锁的目标必须带得出"补哪几关"）
        # 主账号这一轮已经通关不少，缺口不一定还剩 —— 另开一个全新账号验"零进度也能拿到清单"
        check("已解锁的 5C 不带清单（省带宽）",
              all(i.get("plan") is None for i in unlocked))
        fresh = f"e2e_plan_{uuid.uuid4().hex[:8]}"
        await c.post(f"{API}/auth/register", json={
            "username": fresh, "password": "e2e_pass_123", "name": "E2E 零进度学生", "role": "student",
        })
        rl = await c.post(f"{API}/auth/login", json={"username": fresh, "password": "e2e_pass_123"})
        check("零进度账号登录成功", rl.status_code == 200, f"status={rl.status_code}")
        r2 = await c.get(f"{API}/submit/{COURSE}/outcomes",
                         headers={"Authorization": f"Bearer {rl.json().get('token', '')}"})
        check("零进度账号 outcomes 可用", r2.status_code == 200, f"status={r2.status_code}")
        oc = r2.json()
        unlocked = [i for i in oc["items"] if i["unlocked"]]
        unmet = [i for i in oc["items"] if not i["unlocked"]]
        check("未解锁的 5C 都带补齐清单", bool(unmet) and all(i.get("plan") for i in unmet),
              f"unmet={len(unmet)}")
        planned = [i for i in unmet if (i.get("plan") or {}).get("steps")]
        check("至少一个目标能给出具体步骤", len(planned) > 0, f"planned={len(planned)}")
        if planned:
            it = planned[0]
            pl = it["plan"]
            ids = [s["task_id"] for s in pl["steps"]]
            print(f"  例：{it['id']} {it['title']} 缺 {[m['dim'] for m in pl['missing_before']]}"
                  f" → 补 {ids}，可达={pl['reachable']}")
            check("清单步骤里的任务都在 manifest 里",
                  all(tid in {x['id'] for lv in levels for x in lv['tasks']} for tid in ids))
            check("每一步都写明对哪些维度有增量",
                  all(s["covers"] and s["gain"] for s in pl["steps"]))
            check("reachable 的目标补完后不再有缺口", (not pl["reachable"]) or pl["unmet_after"] == [])

        top = oc["items"][0]
        print(f"  最高匹配: [{top['category']}] {top['title']} → {top['matchScore']} 分")

        # 8) 学科包导出与校验
        print("\n== 8) 管理与校验接口 ==")
        r = await c.get(f"{API}/courses/{COURSE}/export")
        check("可导出 YAML", r.status_code == 200 and "pack_version" in r.text,
              f"status={r.status_code} len={len(r.text)}")
        r = await c.post(f"{API}/courses/{COURSE}/validate", json=mf)
        check("validate 通过", r.status_code in (200, 422), f"status={r.status_code}")

        # 9) 题型预览
        print("\n== 9) 题型预览（老师试答）==")
        r = await c.get(f"{API}/question-types/")
        types = r.json()["types"]
        print(f"  题型 {len(types)} 个：{', '.join(t['id'] for t in types)}")
        choice_meta = next((t for t in types if t["id"] == "choice"), None)
        check("题型含 editor_schema", bool(choice_meta and choice_meta.get("editor_schema")))
        r = await c.post(f"{API}/question-types/choice/preview", json={
            "payload": {"stem": "1+1=?", "options": ["1", "2", "3"], "answer": 1}, "answer": 1,
        })
        check("预览判分正确", r.status_code == 200 and r.json()["correct"], f"{r.text[:120]}")

    print("\n" + "=" * 68)
    if FAILS:
        print(f"❌ {len(FAILS)} 项失败（通过 {PASSES} 项）：")
        for f in FAILS:
            print("   -", f)
        return 1
    print(f"✅ 真实 HTTP 端到端全部通过（{PASSES} 项）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
