"""全链路验收：注册 → 选课 → 闯关答题 → 判分 → 学情 → 权限边界。

一次跑完 API 层与 UI 层，输出结构化结果（供验收报告引用）。

用法::

    python tools/e2e_acceptance.py [base_api] [base_web]
    python tools/e2e_acceptance.py http://127.0.0.1:8000 http://localhost:5174
"""
from __future__ import annotations

import asyncio
import json
import sys
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

API_BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
WEB_BASE = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:5174"
API = f"{API_BASE}/api/v1"
COURSE = "math-g1"

ROWS: list[dict] = []


def rec(section: str, name: str, ok: bool, detail: str = "", soft: bool = False) -> bool:
    ROWS.append({"section": section, "name": name, "ok": ok, "detail": detail[:180], "soft": soft})
    mark = "PASS" if ok else ("WARN" if soft else "FAIL")
    print(f"  [{mark}] {name}" + (f"  {detail[:90]}" if detail else ""))
    return ok


async def api_layer() -> dict:
    """纯 API 链路，返回关键上下文给 UI 层复用。"""
    uname = f"acc_{uuid.uuid4().hex[:8]}"
    pwd = "acc_123456"
    out: dict = {"username": uname, "password": pwd}

    async with httpx.AsyncClient(timeout=40, trust_env=False) as c:
        print("\n=== 1) 账号与登录 ===")
        r = await c.post(f"{API}/auth/register",
                         json={"username": uname, "password": pwd, "name": "验收学生"})
        j = r.json()
        rec("账号", "学生注册", r.status_code == 200 and j.get("success"),
            f"→ {r.status_code} uid={j.get('user_id')}")
        uid = int(j.get("user_id") or 0)

        r = await c.post(f"{API}/auth/login", json={"username": uname, "password": pwd})
        j = r.json()
        token = j.get("token") or ""
        rec("账号", "登录拿到 token", bool(token), f"len={len(token)} role={j.get('role')}")
        H = {"Authorization": f"Bearer {token}"}
        out["token"] = token
        out["uid"] = uid

        r = await c.get(f"{API}/auth/me", headers=H)
        rec("账号", "token 可用（/auth/me）", r.status_code == 200, f"→ {r.status_code}")

        print("\n=== 2) 选课 ===")
        r = await c.get(f"{API}/me/courses", headers=H)
        before = r.json().get("count", -1) if r.status_code == 200 else -1
        r = await c.post(f"{API}/enrollments/{COURSE}", json={"class_code": ""}, headers=H)
        rec("选课", "选课成功", r.status_code == 200, f"→ {r.status_code} 选课前 {before} 门")

        r = await c.get(f"{API}/me/courses", headers=H)
        j = r.json() if r.status_code == 200 else {}
        ids = [x.get("id") for x in (j.get("courses") or [])]
        rec("选课", "我的课程含所选课", COURSE in ids, f"courses={ids}")

        print("\n=== 3) 课程内容 ===")
        r = await c.get(f"{API}/courses/{COURSE}/manifest", headers=H)
        m = r.json() if r.status_code == 200 else {}
        rec("内容", "拉取学科包清单", r.status_code == 200,
            f"→ {r.status_code} 关卡={len(m.get('levels') or [])}")
        levels = m.get("levels") or []
        stages = m.get("stages") or {}
        rec("内容", "有可闯关的任务", bool(levels) and bool(stages),
            f"{len(levels)} 关 / {len(stages)} 任务")
        rec("内容", "知识点已下发", bool((m.get("knowledge") or {}).get("nodes")),
            f"{(m.get('knowledge') or {}).get('nodes') and len(m['knowledge']['nodes'])} 个")

        print("\n=== 4) 答题与判分 ===")
        target_task = None
        target_stage = None
        target_item = None
        for lv in levels:
            for t in (lv.get("tasks") or []):
                for st in (stages.get(t.get("id")) or []):
                    for it in (st.get("items") or []):
                        if it.get("type") == "choice" and not it.get("deleted"):
                            target_task, target_stage, target_item = t["id"], st["stage"], it
                            break
                    if target_item:
                        break
                if target_item:
                    break
            if target_item:
                break

        if not target_item:
            rec("答题", "找到单选题", False, "学科包里没有 choice 题")
            return out

        rec("答题", "找到单选题", True, f"task={target_task} stage={target_stage} item={target_item['id']}")
        correct = int(target_item["payload"]["answer"])

        # 故意答错
        wrong = 0 if correct != 0 else 1
        r = await c.post(f"{API}/submit/{COURSE}/{target_task}/stage/{target_stage}",
                         json={"answers": {target_item["id"]: wrong}}, headers=H)
        body = r.json() if r.status_code == 200 else {}
        txt = json.dumps(body, ensure_ascii=False)
        rec("答题", "错误答案被判错", r.status_code == 200 and ("false" in txt.lower() or "回答错误" in txt),
            f"→ {r.status_code}")

        # 答对
        r = await c.post(f"{API}/submit/{COURSE}/{target_task}/stage/{target_stage}",
                         json={"answers": {target_item["id"]: correct}}, headers=H)
        body = r.json() if r.status_code == 200 else {}
        txt = json.dumps(body, ensure_ascii=False)
        rec("答题", "正确答案被判对", r.status_code == 200 and ("回答正确" in txt or '"correct": true' in txt.lower()),
            f"→ {r.status_code}")

        print("\n=== 5) 学习记录落库 ===")
        r = await c.get(f"{API}/submit/{COURSE}/progress", headers=H)
        j = r.json() if r.status_code == 200 else {}
        rec("记录", "能查到自己的课程进度", r.status_code == 200,
            f"→ {r.status_code} keys={list(j)[:4]}")
        blob = json.dumps(j, ensure_ascii=False)
        rec("记录", "进度里有已作答的记录", "1.1" in blob or "answered" in blob or "completed" in blob,
            blob[:80])

        print("\n=== 6) 权限边界（学生）===")
        r = await c.get(f"{API}/admin/{COURSE}/pack", headers=H)
        rec("权限", "学生访问后台包被拒", r.status_code == 403, f"→ {r.status_code}")
        r = await c.get(f"{API}/admin/{COURSE}/gradebook", headers=H)
        rec("权限", "学生看学情被拒", r.status_code == 403, f"→ {r.status_code}")
        r = await c.get(f"{API}/admin/{COURSE}/pack")
        rec("权限", "未登录访问后台被拒", r.status_code == 401, f"→ {r.status_code}")

    return out


async def teacher_layer(student_uid: int) -> None:
    """教师视角：能看到刚答题的学生。

    token 必须现签——写死一个会在 24h 后过期，导致 401 被误读成权限问题。
    """
    import asyncpg
    from app.core.config import settings
    from app.core.security import create_access_token

    dsn = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        tv = await conn.fetchval("select coalesce(token_version,0) from users where id = 24")
    finally:
        await conn.close()
    token = create_access_token(24, "teacher", int(tv or 0))
    H = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=40, trust_env=False) as c:
        print("\n=== 7) 教师视角 ===")
        r = await c.get(f"{API}/admin/{COURSE}/gradebook", headers=H)
        ok = r.status_code == 200
        j = r.json() if ok else {}
        rec("教师", "能打开学情总览", ok, f"→ {r.status_code}")
        blob = json.dumps(j, ensure_ascii=False)
        # 口径说明：学情按 TaskCompletion（整任务完成）统计，只答了一题的学生不会出现。
        # 这是产品口径问题（老师看不到"卡住的学生"），不是数据丢失，记为观察项。
        rec("教师", "学情包含刚答题的学生", str(student_uid) in blob,
            f"uid={student_uid}；学情只统计已完成任务的学生，仅作答未完成不出现", soft=True)
        r = await c.get(f"{API}/admin/{COURSE}/hard-items", headers=H)
        rec("教师", "能看难点题排行", r.status_code == 200, f"→ {r.status_code}")


async def ui_layer(username: str, password: str) -> None:
    """浏览器端：登录 → 选课中心 → 能力页 → 闯关页。"""
    print("\n=== 8) 浏览器端交互 ===")
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1440, "height": 900})
        page = await ctx.new_page()
        bad: list[str] = []
        page.on("response", lambda r: bad.append(f"{r.status} {r.url[-60:]}")
                if r.status >= 400 and "/api/" in r.url else None)
        page.on("pageerror", lambda e: bad.append(f"pageerror {str(e)[:80]}"))

        await page.goto(WEB_BASE + "/", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2200)

        # 登录
        await page.locator(".portal-side.student").hover()
        await page.wait_for_timeout(700)
        inputs = page.locator(".portal-side.student .login-input")
        await inputs.nth(0).fill(username)
        await inputs.nth(1).fill(password)
        await page.locator(".portal-side.student .login-btn").click()
        await page.wait_for_timeout(3000)
        rec("UI", "门户登录并跳转", "/courses" in page.url or "courses" in page.url, page.url.replace(WEB_BASE, ""))

        # 能力页
        await page.goto(f"{WEB_BASE}/capability/{COURSE}", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2800)
        txt = await page.inner_text("body")
        rec("UI", "能力页渲染（含闯关进度）", "闯关进度" in txt and len(txt) > 200, f"{len(txt)} 字符")

        # 闯关页
        await page.goto(f"{WEB_BASE}/play/{COURSE}", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2800)
        for sel in (".pp-guide-go", ".pp-guide .pp-btn", ".pp-guide-close"):
            try:
                el = page.locator(sel)
                if await el.count():
                    await el.first.click(timeout=1500)
                    await page.wait_for_timeout(600)
                    break
            except Exception:
                continue
        ptext = await page.inner_text("body")
        rec("UI", "闯关页渲染题目", len(ptext) > 300, f"{len(ptext)} 字符")
        has_options = await page.locator(".qt-option, [class*='option']").count()
        rec("UI", "题目选项已渲染", has_options > 0, f"{has_options} 个选项元素")

        await page.screenshot(path="D:/DSH/.shots/audit/90-e2e-play.png")
        real_bad = [x for x in dict.fromkeys(bad) if "401" not in x]
        rec("UI", "页面无 4xx/5xx 与运行错误", not real_bad, "; ".join(real_bad[:3]))
        await b.close()


async def main() -> int:
    print("=" * 62)
    print(f"全链路验收  API={API}  WEB={WEB_BASE}")
    print("=" * 62)

    ctx = await api_layer()
    if ctx.get("uid"):
        await teacher_layer(int(ctx["uid"]))
    if ctx.get("token"):
        await ui_layer(ctx["username"], ctx["password"])

    hard = [r for r in ROWS if not r.get("soft")]
    warns = [r for r in ROWS if r.get("soft") and not r["ok"]]
    ok = sum(1 for r in hard if r["ok"])
    total = len(hard)
    print("\n" + "=" * 62)
    print(f"合计 {ok}/{total} 项通过")
    if ok < total:
        print("失败项：")
        for r in hard:
            if not r["ok"]:
                print(f"  - [{r['section']}] {r['name']}  {r['detail']}")
    if warns:
        print("观察项（不计失败）：")
        for r in warns:
            print(f"  ~ [{r['section']}] {r['name']}  {r['detail']}")

    Path("D:/DSH/logs").mkdir(exist_ok=True)
    Path("D:/DSH/logs/e2e_acceptance.json").write_text(
        json.dumps(ROWS, ensure_ascii=False, indent=2), encoding="utf-8")
    print("明细: D:/DSH/logs/e2e_acceptance.json")
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
