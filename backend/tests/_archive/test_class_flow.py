"""班级链路测试：建班发码 → 学生输码入班 → 班级口径生效（排行榜 class_name 同步）。

修复的断链：
1. 学生端没有输码入班入口（前端在选课中心补了「我的班级」区块，本测试走同一条 HTTP 链路）
2. join_class 不写 User.class_name，排行榜 scope=class 永远空口径

用法：
    python tests/test_class_flow.py http://127.0.0.1:8000
"""
from __future__ import annotations

import asyncio
import sys
import uuid

import httpx

API = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/") + "/api/v1"

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail: str = ""):
    global PASS, FAIL
    tag = "PASS" if ok else "FAIL"
    print(f"  [{tag}] {name}" + (f" {detail}" if detail and not ok else ""))
    PASS += ok
    FAIL += not ok


async def register(c: httpx.AsyncClient, role: str, name: str):
    uname = f"cf_{role}_{uuid.uuid4().hex[:8]}"
    await c.post(API + "/auth/register", json={
        "username": uname, "password": "cf_123456", "name": name, "role": role,
    })
    r = await c.post(API + "/auth/login", json={"username": uname, "password": "cf_123456"})
    j = r.json()
    token = j.get("token")
    return int(j.get("user_id") or 0), ({"Authorization": f"Bearer {token}"} if token else {})


async def main():
    async with httpx.AsyncClient(timeout=60) as c:
        uid_t, TH = await register(c, "teacher", "班级测试老师")
        uid_s, SH = await register(c, "student", "班级测试学生")

        print("\n== 1) 老师建班 → 自动生成班级码 ==")
        r = await c.post(API + "/classes/", json={"name": "zz-测试班", "teacher_id": 999999})
        check("不存在老师建班 → 404", r.status_code == 404, f"status={r.status_code}")

        uid_t = await me_uid(c, TH) if uid_t == 0 else uid_t
        r = await c.post(API + "/classes/", json={"name": "zz-测试班-" + uuid.uuid4().hex[:4], "teacher_id": uid_t})
        check("老师建班 status=200", r.status_code == 200, r.text[:200])
        cls = r.json()
        code = cls.get("code", "")
        cname = cls.get("name", "")
        check("返回 6 位班级码", isinstance(code, str) and len(code) == 6, f"code={code}")

        r = await c.get(API + "/classes/", params={"user_id": uid_t})
        mine = r.json().get("classes", [])
        check("老师视角我的班级含该班（role=teacher）",
              any(x["id"] == cls["id"] and x["role"] == "teacher" and x["code"] == code for x in mine), str(mine))

        print("\n== 2) 学生输码入班（含错误码） ==")
        uid_s = await me_uid(c, SH) if uid_s == 0 else uid_s
        r = await c.post(API + "/classes/join", json={"code": "ZZZZZZ", "user_id": uid_s})
        check("错误码 → 404 班级码无效", r.status_code == 404, f"status={r.status_code}")

        r = await c.post(API + "/classes/join", json={"code": code.lower(), "user_id": uid_s})
        check("小写码也能加入（后端统一大写）", r.status_code == 200, f"status={r.status_code} {r.text[:120]}")

        r = await c.post(API + "/classes/join", json={"code": code, "user_id": uid_s})
        check("重复加入 → 400", r.status_code == 400, f"status={r.status_code}")

        print("\n== 3) 入班后的班级口径 ==")
        r = await c.get(API + "/classes/", params={"user_id": uid_s})
        mine = r.json().get("classes", [])
        hit = next((x for x in mine if x["id"] == cls["id"]), None)
        check("学生视角我的班级含该班（role=student）", hit is not None and hit["role"] == "student", str(mine))

        r = await c.get(API + "/classes/", params={"user_id": uid_t})
        hit = next((x for x in r.json().get("classes", []) if x["id"] == cls["id"]), None)
        check("老师视角 member_count=1", hit is not None and hit["member_count"] == 1, str(hit))

        r = await c.get(API + f"/classes/{cls['id']}/members", params={"user_id": uid_t})
        members = r.json().get("members", [])
        check("成员列表含该学生（按班级码入的班）",
              any(m["user_id"] == uid_s for m in members), str(members))

        print("\n== 4) 排行榜班级口径（User.class_name 同步） ==")
        r = await c.get(API + f"/user/{uid_s}")
        got_name = r.json().get("class_name")
        check("学生 class_name 已同步为班名（排行榜 scope=class 依据）", got_name == cname,
              f"class_name={got_name!r} 期望={cname!r}")

    print(f"\n===== 通过 {PASS} 项，失败 {FAIL} 项 =====")
    sys.exit(1 if FAIL else 0)



async def me_uid(c: httpx.AsyncClient, headers) -> int:
    """兜底：login 没给出 user_id 时（不应发生）从 /user/{id} 路径查。"""
    r = await c.get(API + "/auth/me", headers=headers)
    if r.status_code == 200:
        return r.json().get("user_id") or r.json().get("id") or 0
    return 0


if __name__ == "__main__":
    asyncio.run(main())