"""验证双端分开登录：/ 学生端、/teacher/login 教师端。

用法: python tools/_check_split_login.py
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/login")
OUT.mkdir(parents=True, exist_ok=True)


async def main() -> None:
    ok: list[str] = []
    bad: list[str] = []

    def check(name: str, cond: bool, extra: str = "") -> None:
        (ok if cond else bad).append(name)
        print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 940}, reduced_motion="reduce")
        page = await ctx.new_page()

        # --- 1) 游客访问学生端 ---
        await page.goto(WEB + "/", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
        title = (await page.locator(".pt-card-head h2").inner_text()).strip()
        check("学生端首页标题=学生登录", title == "学生登录", title)
        check("学生端无身份切换", await page.locator(".pt-roles").count() == 0)
        check("学生端无任何教师端入口", await page.locator('a[href^="/teacher"]').count() == 0)
        check("学生端右上角不显示教师端", await page.get_by_text("教师端登录").count() == 0)
        await page.screenshot(path=str(OUT / "1-student-login.png"))

        # --- 2) 游客访问教师端 ---
        await page.goto(WEB + "/teacher", wait_until="domcontentloaded")
        await page.wait_for_timeout(1800)
        check("游客访问 /teacher → 教师登录页", page.url.endswith("/teacher/login"), page.url)
        t_title = (await page.locator(".tl-card-head h2").inner_text()).strip()
        check("教师端标题=教师登录", t_title == "教师登录", t_title)
        await page.screenshot(path=str(OUT / "2-teacher-login.png"))

        # --- 2.5) 教师账号在学生端登录 → 拒绝，且提示不点名另一端 ---
        await page.goto(WEB + "/", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
        await page.fill(".login-input >> nth=0", "teacher01")
        await page.fill(".login-input >> nth=1", "demo_123456")
        await page.click(".login-btn")
        await page.wait_for_timeout(1800)
        err = ""
        if await page.locator(".login-error").count():
            err = (await page.locator(".login-error").inner_text()).strip()
        check("教师号在学生端被拒", "不是学生账号" in err, err)
        await page.screenshot(path=str(OUT / "1b-teacher-blocked.png"))

        # --- 3) 教师端登录 ---
        await page.goto(WEB + "/teacher/login", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        await page.fill(".login-input >> nth=0", "teacher01")
        await page.fill(".login-input >> nth=1", "demo_123456")
        await page.click(".login-btn")
        await page.wait_for_timeout(3500)
        check("教师登录后进入工作台", "/teacher" in page.url and "login" not in page.url, page.url)
        await page.screenshot(path=str(OUT / "3-teacher-home.png"))

        # --- 4) 教师账号访问学生端 → 提示 ---
        await page.goto(WEB + "/", wait_until="domcontentloaded")
        await page.wait_for_timeout(1500)
        note = await page.locator(".pt-note").count()
        check("非学生账号在学生端有提示", note == 1)
        note_txt = (await page.locator(".pt-note").inner_text()) if note else ""
        check("提示里不出现教师端字样", "教师端" not in note_txt, note_txt.replace("\n", " "))
        await page.screenshot(path=str(OUT / "4-teacher-on-student.png"))

        # --- 5) 学生端登录 ---
        # 退出登录（.pt-ghost 现在也用在「教师端登录」链接上，按文案点更稳）
        await page.goto(WEB + "/", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)
        out_btn = page.get_by_role("button", name="退出登录")
        if await out_btn.count():
            await out_btn.first.click()
        await page.wait_for_timeout(900)
        await page.fill(".login-input >> nth=0", "demo_mg1_054")
        await page.fill(".login-input >> nth=1", "demo_123456")
        await page.click(".login-btn")
        await page.wait_for_timeout(3500)
        check("学生登录后进入选课中心", "/courses" in page.url, page.url)

        # --- 6) 学生账号访问教师端 → 打回教师登录 ---
        await page.goto(WEB + "/teacher", wait_until="domcontentloaded")
        await page.wait_for_timeout(1800)
        check("学生访问 /teacher → 教师登录页", page.url.endswith("/teacher/login"), page.url)
        warn = await page.locator(".tl-warn").count()
        check("教师登录页提示学生账号", warn == 1)
        await page.screenshot(path=str(OUT / "5-student-on-teacher.png"))

        await b.close()

    print(f"\n通过 {len(ok)}/{len(ok) + len(bad)}")
    if bad:
        print("失败:", bad)
    print("out:", OUT)


asyncio.run(main())
