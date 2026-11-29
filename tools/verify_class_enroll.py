"""班级 / 选课 / 权限 端到端验证。

覆盖：
A 建班（教师）→ 拿班级码
B 学生凭码入班 / 重复入班 / 无效码
C 成员列表的可见性（教师、本班成员、非成员）
D 移除成员：只有教师能移除，学生越权被拒
E 选课：选课 / 查状态 / 我的课程 / 退课 / 幂等
F 班级排行榜只含同班学生
G 班级学情：教师可看，学生与非本班教师不可看
H 越权读他人进度（P0-2 回归）
"""
import asyncio
import os
import sys
import uuid

import httpx

sys.path.insert(0, "D:/DSH/backend")
from sqlalchemy import update  # noqa: E402
from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.base import User  # noqa: E402

API = os.getenv("E2E_API", "http://127.0.0.1:8000/api/v1")
COURSE = "math-g1"
PASS = FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail and not ok else ""))
    PASS += bool(ok)
    FAIL += (not ok)


async def user(c, role, name):
    u = f"{role[:2]}_{uuid.uuid4().hex[:6]}"
    await c.post(f"{API}/auth/register",
                 json={"username": u, "password": "c_123456", "name": name})
    if role != "student":
        async with AsyncSessionLocal() as db:
            await db.execute(update(User).where(User.username == u).values(role=role))
            await db.commit()
    j = (await c.post(f"{API}/auth/login",
                      json={"username": u, "password": "c_123456"})).json()
    return int(j.get("user_id") or 0), {"Authorization": f"Bearer {j.get('token','')}"}


async def main():
    async with httpx.AsyncClient(timeout=60) as c:
        tid, TH = await user(c, "teacher", "班务教师")
        tid2, TH2 = await user(c, "teacher", "外班教师")
        sa, SA = await user(c, "student", "学生甲")
        sb, SB = await user(c, "student", "学生乙")
        sc, SC = await user(c, "student", "学生丙")
        print(f"\n教师={tid}/{tid2} 学生={sa}/{sb}/{sc}")

        print("\n=== A) 建班 ===")
        # 新权限模型：老师必须先有权读这门课（选课即可），才能为它建班
        await c.post(f"{API}/me/courses/{COURSE}", headers=TH)
        r = await c.post(f"{API}/classes/", headers=TH,
                         json={"name": "高一(1)班-联调", "course_id": COURSE})
        check("教师建班成功", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
        cls = r.json() if r.status_code == 200 else {}
        cid, code = cls.get("id"), cls.get("code")
        check("返回 6 位班级码", isinstance(code, str) and len(code) == 6, str(code))
        r = await c.post(f"{API}/classes/", headers=SA,
                         json={"name": "学生想建班", "course_id": COURSE})
        check("学生建班被拒", r.status_code in (401, 403), f"{r.status_code}")

        print("\n=== B) 入班 ===")
        r = await c.post(f"{API}/classes/join", headers=SA, json={"code": code})
        check("学生甲入班", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        r = await c.post(f"{API}/classes/join", headers=SB, json={"code": code.lower()})
        check("学生乙用小写码入班（应容错）", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        r = await c.post(f"{API}/classes/join", headers=SA, json={"code": code})
        check("重复入班被拒", r.status_code == 400, f"{r.status_code} {r.text[:80]}")
        r = await c.post(f"{API}/classes/join", headers=SC, json={"code": "ZZZZZZ"})
        check("无效班级码被拒", r.status_code == 404, f"{r.status_code}")

        print("\n=== C) 成员可见性 ===")
        r = await c.get(f"{API}/classes/{cid}/members", headers=TH)
        n = len((r.json() or {}).get("members") or []) if r.status_code == 200 else -1
        check("教师看到 2 名成员", r.status_code == 200 and n == 2, f"{r.status_code} n={n}")
        r = await c.get(f"{API}/classes/{cid}/members", headers=SA)
        check("本班成员可看成员列表", r.status_code == 200, f"{r.status_code}")
        r = await c.get(f"{API}/classes/{cid}/members", headers=SC)
        check("非成员看成员列表被拒 (403)", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/classes/{cid}/members", headers=TH2)
        check("非本班教师看成员被拒 (403)", r.status_code == 403, f"{r.status_code}")

        print("\n=== D) 移除成员 ===")
        r = await c.delete(f"{API}/classes/{cid}/members/{sb}", headers=SA)
        check("学生越权移除成员被拒", r.status_code in (400, 401, 403), f"{r.status_code} {r.text[:80]}")
        r = await c.delete(f"{API}/classes/{cid}/members/{sb}", headers=TH)
        check("教师移除成员成功", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
        r = await c.get(f"{API}/classes/{cid}/members", headers=TH)
        n = len((r.json() or {}).get("members") or [])
        check("移除后剩 1 名成员", n == 1, f"n={n}")

        print("\n=== E) 选课 ===")
        r = await c.post(f"{API}/enrollments/{COURSE}", headers=SA)
        check("选课成功", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        r = await c.get(f"{API}/enrollments/{COURSE}", headers=SA)
        check("选课状态为已选", r.status_code == 200 and (r.json() or {}).get("enrolled") is True,
              str(r.text[:120]))
        r = await c.get(f"{API}/enrollments/mine", headers=SA)
        # 该接口的课程项用 `id`（与 /courses/ 列表一致），不是 course_id
        mine = [x.get("id") or x.get("course_id") for x in ((r.json() or {}).get("courses") or [])]
        check("我的课程含 math-g1", COURSE in mine, str(mine))
        r = await c.post(f"{API}/enrollments/{COURSE}", headers=SA)
        check("重复选课幂等（不报错）", r.status_code == 200, f"{r.status_code}")
        r = await c.delete(f"{API}/enrollments/{COURSE}", headers=SA)
        check("退课成功", r.status_code == 200, f"{r.status_code}")
        r = await c.get(f"{API}/enrollments/{COURSE}", headers=SA)
        check("退课后状态为未选", (r.json() or {}).get("enrolled") is False, str(r.text[:120]))
        await c.post(f"{API}/enrollments/{COURSE}", headers=SA)

        print("\n=== F) 班级排行榜 ===")
        # 让学生甲产生一点成绩，才能进榜
        from app.services.packs import get_store
        pack = get_store().load(COURSE, use_cache=False)
        st = pack.stages["1.1"][0]
        ans = {}
        for it in st.items:
            p = it.payload
            ans[it.id] = (p.get("answer") if it.type == "choice" else
                          p.get("answers") if it.type == "multi_choice" else
                          p.get("answer") if it.type == "judge" else
                          [b["accept"][0] for b in p.get("blanks", [])])
        await c.post(f"{API}/submit/{COURSE}/1.1/stage/0", headers=SA,
                     json={"answers": ans, "elapsed_ms": 10000})

        r = await c.get(f"{API}/submit/{COURSE}/leaderboard", headers=SA, params={"scope": "class", "limit": 50})
        board = (r.json() or {}).get("leaderboard") or []
        names = [x.get("name") for x in board]
        check("班级榜包含学生甲", "学生甲" in names, str(names[:6]))
        check("班级榜不含未入班的学生丙", "学生丙" not in names, str(names[:8]))
        check("班级榜不含已移出的学生乙", "学生乙" not in names, str(names[:8]))

        print("\n=== G) 班级学情 ===")
        r = await c.get(f"{API}/classes/{cid}/stats", headers=TH)
        check("教师看班级学情", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        r = await c.get(f"{API}/classes/{cid}/stats", headers=SA)
        check("学生看班级学情被拒", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/classes/{cid}/stats", headers=TH2)
        check("非本班教师看学情被拒", r.status_code == 403, f"{r.status_code}")

        print("\n=== H) 越权读他人进度 ===")
        r = await c.get(f"{API}/submit/{COURSE}/progress", headers=SC, params={"user_id": sa})
        check("学生读他人进度被拒", r.status_code in (401, 403), f"{r.status_code} {r.text[:80]}")
        r = await c.get(f"{API}/submit/{COURSE}/progress", headers=TH, params={"user_id": sa})
        check("教师读学生进度允许", r.status_code == 200, f"{r.status_code}")

    print(f"\n===== 通过 {PASS} 项，失败 {FAIL} 项 =====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
