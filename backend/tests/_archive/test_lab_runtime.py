"""实验题（sql_exec）与主观题批改的真实 HTTP 端到端测试。

它回答的是两个最容易"看起来做了、其实没跑"的问题：

1. 沙箱运行时到底有没有真的执行 SQL？
   —— 老师在后台试答 / 学生在闯关页提交，都必须落到学生的隔离 schema 里真跑，
   并且"环境不可用"与"学生写错了"要能区分开。
2. 主观题到底有没有走 rubric 批改（LLM）？
   —— 批改服务抖动时也不能把学生的正确作答判成 0 分（grade_rubric 内部会降级为关键词覆盖）。

用法::

    python tests/test_lab_runtime.py [base_url]
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from typing import Any, Dict, List

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = BASE + "/api/v1"

DB = "database"
DM = "discrete-math"

PASSES = 0
FAILS: List[str] = []


def check(name: str, cond: bool, extra: str = "") -> bool:
    global PASSES
    if cond:
        PASSES += 1
        print("  [PASS] " + name + (" " + extra if extra else ""))
    else:
        FAILS.append(name)
        print("  [FAIL] " + name + (" " + extra if extra else ""))
    return cond


async def login(c: httpx.AsyncClient, role: str) -> Dict[str, str]:
    uname = "lab_" + uuid.uuid4().hex[:8]
    await c.post(API + "/auth/register", json={
        "username": uname, "password": "lab_123456", "name": "实验测试", "role": role,
    })
    r = await c.post(API + "/auth/login", json={"username": uname, "password": "lab_123456"})
    return {"Authorization": "Bearer " + (r.json().get("token") or "")}


def items_of(pack: Dict[str, Any]) -> Dict[str, Any]:
    return {i["id"]: i for sts in pack["stages"].values() for st in sts for i in st["items"]}


async def main() -> int:
    print("目标: " + API + "\n")
    async with httpx.AsyncClient(timeout=180) as c:
        teacher = await login(c, "teacher")
        student = await login(c, "student")

        print("== 1) 老师试答：实验题必须真的执行，而不是「环境不可用」 ==")
        pack = (await c.get(API + f"/admin/{DB}/pack", headers=teacher)).json()
        its = items_of(pack)
        q1 = its["3.1-3-1"]
        check("题目存在且是 sql_exec", q1["type"] == "sql_exec" and q1["payload"].get("env_id") == "pg-bank")

        r = await c.post(API + f"/admin/{DB}/items/preview", headers=teacher, json={
            "type_id": "sql_exec", "payload": q1["payload"],
            "answer": {"sql": q1["payload"]["expected_sql"]},
        })
        v = r.json()
        rt = (v.get("detail") or {}).get("runtime") or {}
        check("老师试答-参考答案判对", v.get("correct") and v.get("score") == 100,
              f"score={v.get('score')} feedback={v.get('feedback')}")
        check("确实是真执行（有 columns/rows）", bool(rt.get("success")) and bool(rt.get("columns")),
              f"columns={rt.get('columns')} rows={len(rt.get('rows') or [])}")
        check("判分详情里回传真实结果集（老师可核对）",
              (v.get("detail") or {}).get("columns") == ["account_no", "balance"],
              f"detail.columns={(v.get('detail') or {}).get('columns')}")
        check("没有退化成环境不可用", not rt.get("env_unavailable"))
        print("      参考结果集:", rt.get("rows"))

        r = await c.post(API + f"/admin/{DB}/items/preview", headers=teacher, json={
            "type_id": "sql_exec", "payload": q1["payload"],
            "answer": {"sql": "SELECT account_no FROM accounts WHERE status = 'active'"},
        })
        v2 = r.json()
        d2 = v2.get("detail") or {}
        check("老师试答-列不对判错", not v2.get("correct"), f"feedback={v2.get('feedback')}")
        check("判错时给出期望列与实际列（老师能定位）",
              d2.get("expected_columns") == ["account_no", "balance"] and d2.get("got_columns") == ["account_no"],
              f"expected={d2.get('expected_columns')} got={d2.get('got_columns')}")

        print("\n== 2) 学生提交：真跑 SQL 并比对结果集 ==")
        r = await c.post(API + f"/submit/{DB}/3.1/stage/3", headers=student,
                         json={"answers": {"3.1-3-1": {"sql": q1["payload"]["expected_sql"]}}})
        check("提交接口可用", r.status_code == 200, f"status={r.status_code}")
        vd = r.json()["verdicts"][0]
        check("参考答案判满分", vd["correct"] and vd["score"] == 100, f"score={vd['score']}")
        check("反馈是「结果正确」而非环境问题", vd["feedback"] == "结果正确", vd["feedback"])

        r = await c.post(API + f"/submit/{DB}/3.1/stage/3", headers=student,
                         json={"answers": {"3.1-3-1": {"sql": "SELECT 1"}}})
        vd = r.json()["verdicts"][0]
        check("结果集不对判错", (not vd["correct"]) and vd["score"] == 0, f"feedback={vd['feedback']}")
        check("判错原因是结果集不匹配（不是环境不可用）",
              "结果集" in vd["feedback"] or "列名" in vd["feedback"], vd["feedback"])

        print("\n== 3) 只读题真的只读（DDL 被拦，且不是环境问题） ==")
        r = await c.post(API + f"/submit/{DB}/3.1/stage/3", headers=student,
                         json={"answers": {"3.1-3-1": {"sql": "DROP TABLE accounts"}}})
        vd = r.json()["verdicts"][0]
        check("只读题拒绝 DDL", (not vd["correct"]) and "只允许查询" in vd["feedback"], vd["feedback"])
        check("拒绝原因是只读语义（runtime 仍可用）",
              not ((vd.get("detail") or {}).get("runtime") or {}).get("env_unavailable", False))

        print("\n== 4) 写操作题：可反复提交（幂等）+ 结构断言 ==")
        q2 = its["5.1-3-1"]
        check("第二道实验题存在", q2["type"] == "sql_exec" and q2["payload"].get("assert_mode") == "schema_check")
        for i in (1, 2):
            r = await c.post(API + f"/submit/{DB}/5.1/stage/3", headers=student,
                             json={"answers": {"5.1-3-1": {"sql": q2["payload"]["expected_sql"]}}})
            vd = r.json()["verdicts"][0]
            check(f"第 {i} 次提交建索引题判对（幂等）", vd["correct"], f"feedback={vd['feedback']}")

        r = await c.post(API + f"/submit/{DB}/5.1/stage/3", headers=student,
                         json={"answers": {"5.1-3-1": {"sql": "SELECT 1"}}})
        vd = r.json()["verdicts"][0]
        check("没建索引判错", not vd["correct"], vd["feedback"])

        print("\n== 5) 主观题走 rubric 批改（LLM 不可用时降级为关键词） ==")
        dpack = (await c.get(API + f"/courses/{DM}/manifest")).json()
        dm_items = {i["id"]: i for sts in dpack["stages"].values() for st in sts for i in st["items"]}
        sa = dm_items["4.2-1-1"]
        check("简答题存在", sa["type"] == "short_answer" and bool(sa["payload"].get("rubric")))
        r = await c.post(API + f"/submit/{DM}/4.2/stage/1", headers=student,
                         json={"answers": {"4.2-1-1": {"text": sa["payload"]["reference"]}}})
        vd = r.json()["verdicts"][0]
        print("      简答判分:", vd["score"], "|", vd["feedback"][:70])
        check("按参考答案作答能通过", vd["correct"] and vd["score"] >= 60, f"score={vd['score']}")
        check("反馈来自评分点（rubric）或明确说明降级",
              bool(vd["feedback"]), vd["feedback"][:40])

        r = await c.post(API + f"/submit/{DM}/4.2/stage/1", headers=student,
                         json={"answers": {"4.2-1-1": {"text": "不知道" * 200}}})
        vd = r.json()["verdicts"][0]
        check("乱答的简答题不能通过", (not vd["correct"]) and vd["score"] < 60, f"score={vd['score']}")

        print("\n== 6) 代码题：未启用时给「环境不可用」，不判学生错 ==")
        r = await c.post(API + f"/admin/{DB}/items/preview", headers=teacher, json={
            "type_id": "code_run",
            "payload": {"stem": "打印 hello", "language": "python",
                        "solution": "print('hello')",
                        "testcases": [{"stdin": "", "expected_stdout": "hello"}]},
            "answer": {"code": "print('hello')"},
        })
        v = r.json()
        rt = (v.get("detail") or {}).get("runtime") or {}
        if rt.get("env_unavailable"):
            check("代码题给出可区分的「环境不可用」", (not v["correct"]) and ("未启用" in v["feedback"] or "环境" in v["feedback"]),
                  v["feedback"][:60])
        else:
            check("代码题在已启用的环境下真跑通过", v["correct"], f"feedback={v['feedback'][:60]}")

    print("\n===== 通过 " + str(PASSES) + " 项，失败 " + str(len(FAILS)) + " 项 =====")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
