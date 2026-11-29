"""选课（多学科）接口端到端测试（真实 HTTP）。

对应「多课程选课」这条链路：学生选了课 -> 我的课程里能看到 -> 带出学科包统计与学习进度。

用法::

    python tests/test_enrollments.py [base_url]
"""
from __future__ import annotations

import asyncio
import sys
import uuid

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = BASE + "/api/v1"

FAILS = []
PASSES = 0


def check(name, cond, extra=""):
    global PASSES
    if cond:
        PASSES += 1
        print("  [PASS] " + name + (" " + extra if extra else ""))
    else:
        FAILS.append(name)
        print("  [FAIL] " + name + (" " + extra if extra else ""))
    return cond


async def main() -> int:
    print("目标: " + API + "\n")
    async with httpx.AsyncClient(timeout=60) as c:
        uname = "enr_" + uuid.uuid4().hex[:8]
        r = await c.post(API + "/auth/register", json={"username": uname, "password": "enr_123456",
                                                      "name": "选课测试", "role": "student"})
        check("注册学生", r.status_code == 200, "status=" + str(r.status_code))
        r = await c.post(API + "/auth/login", json={"username": uname, "password": "enr_123456"})
        H = {"Authorization": "Bearer " + (r.json().get("token") or "")}
        check("学生登录", r.status_code == 200 and bool(H["Authorization"].strip()))

        print("\n== 未登录 ==")
        # 说明：缺凭证时 FastAPI 的 HTTPBearer 返回 403（本平台统一如此），
        # 凭证无效/过期才是 401（前端见到 401 会清 token）。
        r = await c.get(API + "/enrollments/mine")
        check("未登录访问我的课程 → 403", r.status_code == 403, "status=" + str(r.status_code))
        r = await c.post(API + "/enrollments/database")
        check("未登录选课 → 403", r.status_code == 403, "status=" + str(r.status_code))
        r = await c.get(API + "/enrollments/mine", headers={"Authorization": "Bearer not-a-jwt"})
        check("无效 token → 401", r.status_code == 401, "status=" + str(r.status_code))

        print("\n== 我的课程（空） ==")
        r = await c.get(API + "/enrollments/mine", headers=H)
        check("初始我的课程为空", r.status_code == 200 and r.json().get("count") == 0,
              "status=" + str(r.status_code) + " body=" + r.text[:80])

        print("\n== 选课 ==")
        r = await c.get(API + "/enrollments/database", headers=H)
        check("选课前状态为未选", r.status_code == 200 and r.json().get("enrolled") is False)
        r = await c.post(API + "/enrollments/database", headers=H)
        check("选课成功", r.status_code == 200 and r.json().get("enrolled") is True,
              "status=" + str(r.status_code))
        r = await c.post(API + "/enrollments/database", headers=H)
        check("重复选课幂等", r.status_code == 200, "status=" + str(r.status_code))
        r = await c.get(API + "/enrollments/database", headers=H)
        check("选课后状态为已选", r.json().get("enrolled") is True)

        print("\n== 我的课程（带统计与进度） ==")
        r = await c.get(API + "/enrollments/mine", headers=H)
        body = r.json()
        check("我的课程有 1 门", body.get("count") == 1 and len(body["courses"]) == 1,
              "count=" + str(body.get("count")))
        cour = body["courses"][0] if body.get("courses") else {}
        check("带出学科包统计", int((cour.get("stats") or {}).get("tasks") or 0) > 0,
              "tasks=" + str((cour.get("stats") or {}).get("tasks")))
        check("带出进度字段", cour.get("progress_percent") == 0 and cour.get("tasks_completed") == 0,
              "progress=" + str(cour.get("progress_percent")))
        check("课程名来自学科包", bool(cour.get("name")) and cour.get("role") == "student",
              str(cour.get("name")))

        print("\n== 不存在的学科包 ==")
        r = await c.post(API + "/enrollments/no-such-course", headers=H)
        check("选不存在的课 → 404", r.status_code == 404, "status=" + str(r.status_code))

        print("\n== 退课 ==")
        r = await c.delete(API + "/enrollments/database", headers=H)
        check("退课成功", r.status_code == 200 and r.json().get("enrolled") is False)
        r = await c.get(API + "/enrollments/mine", headers=H)
        check("退课后我的课程为空", r.json().get("count") == 0)
        r = await c.delete(API + "/enrollments/database", headers=H)
        check("重复退课幂等（200 且 was_enrolled=false）",
              r.status_code == 200 and r.json().get("was_enrolled") is False, "status=" + str(r.status_code))

        print("\n== 两门课可并存 ==")
        for cid in ("database", "discrete-math"):
            await c.post(API + "/enrollments/" + cid, headers=H)
        r = await c.get(API + "/enrollments/mine", headers=H)
        ids = sorted(x["id"] for x in r.json()["courses"])
        check("可以同时选两门学科", ids == ["database", "discrete-math"], str(ids))
        for cid in ("database", "discrete-math"):
            await c.delete(API + "/enrollments/" + cid, headers=H)

    print("\n===== 通过 " + str(PASSES) + " 项，失败 " + str(len(FAILS)) + " 项 =====")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
