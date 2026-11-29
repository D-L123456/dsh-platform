"""验证登录页能真正登录（修复 404 之后）。"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
USER = "fix_026c3f"
PWD = "fix_123456"
OUT = Path("D:/DSH/.shots/run")
OUT.mkdir(parents=True, exist_ok=True)


async def main():
    bad = []
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 900})
        page = await ctx.new_page()
        page.on("response", lambda r: bad.append(f"HTTP {r.status} {r.url[:90]}")
                if r.status >= 400 else None)
        page.on("requestfailed", lambda r: bad.append(f"FAIL {r.method} {r.url[:90]}"))

        await page.goto(WEB, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2200)

        # 展开学生卡登录表单
        await page.locator(".portal-side.student").first.click()
        await page.wait_for_timeout(700)
        await page.screenshot(path=str(OUT / "8-login-open.png"))

        inputs = page.locator(".portal-side.student .login-input")
        n = await inputs.count()
        print("表单输入框数量:", n)
        await inputs.nth(0).fill(USER)
        await inputs.nth(1).fill(PWD)
        await page.locator(".portal-side.student .login-btn").click()
        await page.wait_for_timeout(2600)
        await page.screenshot(path=str(OUT / "9-login-done.png"))

        token = await page.evaluate("() => localStorage.getItem('token') || ''")
        print("登录后 token 长度:", len(token))
        body = (await page.inner_text("body"))[:220].replace("\n", " | ")
        print("页面文本:", body)

        await b.close()
    print("\n== 4xx/5xx ==")
    for x in dict.fromkeys(bad):
        print("  ", x)


asyncio.run(main())
