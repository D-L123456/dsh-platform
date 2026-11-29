"""验证教师端「AI 分析 5C」按钮：走真实 UI 点击，记录耗时、请求结果与弹窗文案。

用 c-xjp59n（寄生虫研究课，0 学生、测试用课）做实验，避免覆盖真实课程的 5C。
用法: python tools/_check_ai5c.py [course_id]
"""
from __future__ import annotations

import sys
import time

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
COURSE = sys.argv[1] if len(sys.argv) > 1 else "c-xjp59n"

from _auth_token import teacher_token

TOKEN = teacher_token()

AUTH = f"""() => {{
    localStorage.clear();
    localStorage.setItem('token','{TOKEN}');
    localStorage.setItem('user_id','24');
    localStorage.setItem('user_role','teacher');
    localStorage.setItem('dsh_course_id','{COURSE}');
    localStorage.setItem('dsh_theme','book');
}}"""


async def main() -> None:
    dialogs: list[str] = []
    reqs: list[str] = []
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 940}, reduced_motion="reduce")
        page = await ctx.new_page()

        async def on_dialog(d):
            dialogs.append(f"{d.type}: {d.message}")
            print("DIALOG>", d.message.replace("\n", " "))
            await d.accept()

        page.on("dialog", lambda d: __import__("asyncio").ensure_future(on_dialog(d)))
        page.on("requestfailed", lambda r: reqs.append(f"FAILED {r.url} {r.failure}"))
        page.on("response", lambda r: reqs.append(f"{r.status} {r.url.split('/api/v1')[-1]}")
                if "/agent/outcome" in r.url else None)

        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
        await page.evaluate(AUTH)
        await page.goto(WEB + f"/studio/{COURSE}/stats", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3000)

        btn = page.locator(".db-ops .db-btn").first
        print("button:", await btn.inner_text())
        t0 = time.time()
        await btn.click()

        # 等到按钮文案回到「AI 分析 5C」（成功/失败都会回到初始态）
        for _ in range(200):
            await page.wait_for_timeout(1000)
            try:
                txt = await btn.inner_text()
            except Exception:
                txt = ""
            if "分析中" not in txt:
                break
            if int(time.time() - t0) % 15 == 0:
                print(f"  …{int(time.time() - t0)}s  {txt}")

        print(f"用时 {round(time.time() - t0, 1)}s")
        print("请求:", [r for r in reqs if r])
        print("弹窗:", dialogs)
        await page.screenshot(path="D:/DSH/.shots/beautify/ai5c-result.png")
        await b.close()


import asyncio
asyncio.run(main())
