"""课程数据隔离验证（核心安全用例）。

覆盖：
A 课程归属与写权限：非 owner 改不了别人的课
B 内容读取：未选课读不到 manifest，选课后可以
C 我的课程 / 选课中心：登录后看到的是自己的课
D 班级绑定课程：建班必须选课、班级码不能跨课程
E 学生数据可见性：本班授课老师可看、其他老师 403、**跨课程 403（核心洞）**
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, "D:/DSH/backend")
from sqlalchemy import delete, select, update  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models.base import User  # noqa: E402
from app.models.course import Course, CourseGrant  # noqa: E402
from app.services.packs import get_store  # noqa: E402

API = os.getenv("E2E_API", "http://127.0.0.1:8000/api/v1")
PASS = FAIL = 0
COURSE = "math-g1"


def check(name, ok, detail=""):
    global PASS, FAIL
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail and not ok else ""))
    PASS += bool(ok)
    FAIL += (not ok)


async def mk(c, role, name):
    u = f"iso_{uuid.uuid4().hex[:6]}"
    await c.post(f"{API}/auth/register",
                 json={"username": u, "password": "i_123456", "name": name})
    if role != "student":
        async with AsyncSessionLocal() as db:
            await db.execute(update(User).where(User.username == u).values(role=role))
            await db.commit()
    j = (await c.post(f"{API}/auth/login", json={"username": u, "password": "i_123456"})).json()
    return int(j.get("user_id") or 0), {"Authorization": f"Bearer {j.get('token','')}"}


async def ensure_test_course(owner_id: int) -> str:
    """复制一份 math-g1 作为 T1 自己的课，并登记归属。"""
    cid = "zz-iso-" + uuid.uuid4().hex[:5]
    get_store().duplicate(COURSE, cid, "隔离测试课程")
    async with AsyncSessionLocal() as db:
        exists = (await db.execute(select(Course).where(Course.id == cid))).scalar_one_or_none()
        if exists is None:
            db.add(Course(id=cid, owner_id=owner_id, name="隔离测试课程",
                          direction="测试", status="published",
                          source_path=f"packs/{cid}.yaml"))
            await db.commit()
    return cid


async def main():
    async with httpx.AsyncClient(timeout=120, trust_env=False) as c:
        t1, T1 = await mk(c, "teacher", "课程主人A")
        t2, T2 = await mk(c, "teacher", "别的老师B")
        t3, T3 = await mk(c, "teacher", "无关老师C")
        s1, S1 = await mk(c, "student", "学生甲")
        s2, S2 = await mk(c, "student", "学生乙")
        print(f"\nA={t1} B={t2} C={t3} 学生={s1}/{s2}")

        test_course = await ensure_test_course(t1)
        print(f"T1 的课程: {test_course}")

        print("\n=== A) 课程归属与写权限 ===")
        r = await c.put(f"{API}/courses/{test_course}", headers=T2,
                        json={"pack_version": 1, "course": {"id": test_course, "name": "被篡改"},
                              "levels": []})
        check("别的老师改不了课程（PUT 403）", r.status_code == 403, f"{r.status_code}")
        r = await c.delete(f"{API}/courses/{test_course}", headers=T2)
        check("别的老师删不了课程（DELETE 403）", r.status_code == 403, f"{r.status_code}")
        r = await c.post(f"{API}/admin/{test_course}/agent/generate-items", headers=T2,
                         json={"task_id": "1.1", "type_id": "choice", "count": 1})
        check("别的老师用不了出题接口（403）", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/admin/{test_course}/pack", headers=T2)
        check("别的老师读不了后台课程包（403）", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/admin/{test_course}/pack", headers=T1)
        check("owner 可以读自己的后台课程包", r.status_code == 200, f"{r.status_code}")

        print("\n=== B) 内容读取 ===")
        r = await c.get(f"{API}/courses/{test_course}/manifest", headers=T2)
        check("未选课的老师读不到题目（403）", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/courses/{test_course}/manifest", headers=S1)
        check("未选课的学生读不到题目（403）", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/catalog/courses", headers=S1)
        cat = [x["id"] for x in (r.json() or {}).get("courses") or []]
        check("选课中心能看到摘要（含该课）", test_course in cat, str(cat[:5]))
        r = await c.post(f"{API}/enrollments/{test_course}", headers=S1, json={})
        check("学生自主学习选课", r.status_code == 200 and (r.json() or {}).get("mode") == "self",
              f"{r.status_code} {r.text[:100]}")
        r = await c.get(f"{API}/courses/{test_course}/manifest", headers=S1)
        check("选课后可以读题目", r.status_code == 200, f"{r.status_code}")

        print("\n=== C) 我的课程 / 选课中心 ===")
        r = await c.get(f"{API}/me/courses", headers=T2)
        mine = [x["id"] for x in (r.json() or {}).get("courses") or []]
        check("B 老师我的课程为空（还没选课）", mine == [], str(mine))
        r = await c.post(f"{API}/me/courses/{test_course}", headers=T2)
        check("B 老师把课程加入我的课程", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
        r = await c.get(f"{API}/me/courses", headers=T2)
        mine = [x["id"] for x in (r.json() or {}).get("courses") or []]
        check("加入后我的课程里有它", test_course in mine, str(mine))
        r = await c.get(f"{API}/catalog/courses", headers=T2)
        cat = [x["id"] for x in (r.json() or {}).get("courses") or []]
        check("已选的课仍在选课中心显示为已选", test_course in cat)
        r = await c.get(f"{API}/me/courses", headers=T1)
        mine = [x["id"] for x in (r.json() or {}).get("courses") or []]
        check("owner 的我的课程包含自己创建的课", test_course in mine, str(mine[:3]))

        print("\n=== D) 班级绑定课程 ===")
        r = await c.post(f"{API}/classes/", headers=T2, json={"name": "无课程班"})
        check("建班不指定课程被拒（422）", r.status_code == 422, f"{r.status_code}")
        r = await c.post(f"{API}/classes/", headers=T2,
                         json={"name": "隔离测试班", "course_id": test_course})
        check("选课老师可以为该课开班", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
        cls = r.json() if r.status_code == 200 else {}
        code = cls.get("code")
        check("班级回显 course_id", cls.get("course_id") == test_course, str(cls))

        r = await c.post(f"{API}/enrollments/{test_course}", headers=S2, json={"class_code": "ZZZZZZ"})
        check("错误班级码被拒（404）", r.status_code == 404, f"{r.status_code}")
        r = await c.post(f"{API}/enrollments/{COURSE}", headers=S2, json={"class_code": code})
        check("班级码跨课程使用被拒（422）", r.status_code == 422, f"{r.status_code} {r.text[:120]}")
        r = await c.post(f"{API}/enrollments/{test_course}", headers=S2,
                         json={"class_code": code.lower()})
        check("用正确班级码选课并进班", r.status_code == 200
              and (r.json() or {}).get("mode") == "class", f"{r.status_code} {r.text[:120]}")

        print("\n=== E) 学生数据可见性（核心） ===")
        r = await c.get(f"{API}/submit/{test_course}/progress", headers=T2, params={"user_id": s2})
        check("本班授课老师能看学生数据", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        r = await c.get(f"{API}/submit/{test_course}/progress", headers=T2, params={"user_id": s1})
        check("本班授课老师看不到非本班学生（403）", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/submit/{test_course}/progress", headers=T3, params={"user_id": s2})
        check("无关老师看不了（403）", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/submit/{COURSE}/progress", headers=T2, params={"user_id": s2})
        check("**B 老师看不了该学生在别的课程的数据（403，核心洞）**",
              r.status_code == 403, f"{r.status_code} {r.text[:100]}")
        r = await c.get(f"{API}/submit/{test_course}/progress", headers=S1, params={"user_id": s2})
        check("学生看不了别人的数据（403）", r.status_code == 403, f"{r.status_code}")

        print("\n=== F) 授权与审批 ===")
        # B（已选课的老师）申请 student_data
        r = await c.post(f"{API}/courses/{test_course}/access-requests", headers=T2,
                         json={"scope": "student_data", "reason": "我带的班需要看学情"})
        check("B 提交数据访问申请", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        rid = (r.json() or {}).get("id")
        r = await c.post(f"{API}/courses/{test_course}/access-requests", headers=T2,
                         json={"scope": "student_data", "reason": "重复提交"})
        check("重复申请被拒（409）", r.status_code == 409, f"{r.status_code}")
        r = await c.get(f"{API}/courses/{test_course}/access-requests", headers=T2)
        check("非 owner 看不了申请列表（403）", r.status_code == 403, f"{r.status_code}")
        r = await c.get(f"{API}/courses/{test_course}/access-requests", headers=T1)
        pend = (r.json() or {}).get("requests") or []
        check("owner 能看到待审申请", r.status_code == 200 and rid in [x["id"] for x in pend],
              str(pend)[:120])
        r = await c.post(f"{API}/courses/{test_course}/access-requests/{rid}/decide",
                         headers=T1, json={"approve": True})
        check("owner 同意申请", r.status_code == 200 and (r.json() or {}).get("status") == "approved",
              f"{r.status_code} {r.text[:100]}")
        r = await c.get(f"{API}/courses/{test_course}/access", headers=T3)
        check("无关老师此前仍无权", (r.json() or {}).get("can_view_student_data") is False,
              str(r.text[:100]))

        # owner 直接授权 T3 看学生数据
        r = await c.post(f"{API}/courses/{test_course}/grants", headers=T1,
                         json={"grantee_id": t3, "scope": "student_data"})
        check("owner 直接授权第三方", r.status_code == 200, f"{r.status_code} {r.text[:100]}")
        r = await c.get(f"{API}/submit/{test_course}/progress", headers=T3, params={"user_id": s2})
        check("被授权后无关老师能看该课学生数据", r.status_code == 200, f"{r.status_code}")
        r = await c.get(f"{API}/submit/{COURSE}/progress", headers=T3, params={"user_id": s2})
        check("授权只对那一门课生效（别课仍 403）", r.status_code == 403, f"{r.status_code}")

        # 撤销
        r = await c.delete(f"{API}/courses/{test_course}/grants/{t3}",
                           headers=T1, params={"scope": "student_data"})
        check("owner 撤销授权", r.status_code == 200, f"{r.status_code}")
        r = await c.get(f"{API}/submit/{test_course}/progress", headers=T3, params={"user_id": s2})
        check("撤销后立即失效（403）", r.status_code == 403, f"{r.status_code}")

        # 越权：B 不能给自己授权
        r = await c.post(f"{API}/courses/{test_course}/grants", headers=T2,
                         json={"grantee_id": t2, "scope": "student_data"})
        check("非 owner 不能授权（403）", r.status_code == 403, f"{r.status_code}")

        # 清理
        async with AsyncSessionLocal() as db:
            await db.execute(delete(CourseGrant).where(CourseGrant.course_id == test_course))
            await db.execute(delete(Course).where(Course.id == test_course))
            await db.commit()
        get_store().delete(test_course)

    print(f"\n===== 通过 {PASS} 项，失败 {FAIL} 项 =====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
