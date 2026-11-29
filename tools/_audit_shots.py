"""全站截图：学生态 + 教师态 + 后台各页签，用于统一美化的问题盘点。"""
import asyncio
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/audit")
OUT.mkdir(parents=True, exist_ok=True)
COURSE = "math-g1"

from _auth_token import teacher_token
TEACHER_TOKEN = teacher_token()
async def login_student():
    u = f"beauty_{uuid.uuid4().hex[:6]}"
    async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
        await c.post(f"{API}/auth/register",
                     json={"username": u, "password": "b_123456", "name": "美化学生"})
        j = (await c.post(f"{API}/auth/login",
                          json={"username": u, "password": "b_123456"})).json()
        t = j["token"]
        await c.post(f"{API}/enrollments/{COURSE}",
                     json={"class_code": ""}, headers={"Authorization": "Bearer " + t})
    return str(j["user_id"]), t


async def shot(page, name, path, wait=2400, before=None):
    await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(wait)
    if before:
        try:
            await before()
        except Exception:
            pass
    await page.screenshot(path=str(OUT / f"{name}.png"))
    print("shot", name)


def _auth_js(token, uid, role):
    return f"""() => {{
        localStorage.clear();
        localStorage.setItem('token','{token}');
        localStorage.setItem('user_id','{uid}');
        localStorage.setItem('user_role','{role}');
        localStorage.setItem('dsh_course_id','{COURSE}');
    }}"""


async def main():
    uid, stoken = await login_student()
    print("student uid", uid)

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 920})
        page = await ctx.new_page()

        async def use_student():
            await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
            await page.evaluate(_auth_js(stoken, uid, "student"))

        async def use_teacher():
            await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
            await page.evaluate(_auth_js(TEACHER_TOKEN, 24, "teacher"))

        async def close_guide():
            g = page.locator(".pp-guide-go")
            if await g.count():
                await g.first.click(timeout=2000)
                await page.wait_for_timeout(600)

        # 学生态
        await use_student()
        await shot(page, "01-portal", "/")
        await shot(page, "02-courses", "/courses")
        await shot(page, "03-capability", f"/capability/{COURSE}")
        await shot(page, "04-play", f"/play/{COURSE}", before=close_guide)
        await shot(page, "05-leaderboard", "/leaderboard")
        await shot(page, "06-graph", f"/knowledge-graph/{COURSE}", wait=4200)

        # 教师后台各页签
        await use_teacher()
        await shot(page, "10-admin-course", "/admin")
        tab_map = [("kb", "知识库导入"), ("ability", "能力维度"), ("levels", "关卡与任务"),
                   ("items", "题目编辑"), ("review", "草稿待审"), ("outcomes", "5C 审核"),
                   ("gradebook", "学情总览")]
        for key, label in tab_map:
            async def click_tab(l=label):
                await page.locator(".ad-nav-item", has_text=l).first.click()
                await page.wait_for_timeout(1200)
            await shot(page, f"10-admin-{key}", "/admin", wait=1200, before=click_tab)

        await b.close()
    print("out:", OUT)


asyncio.run(main())
