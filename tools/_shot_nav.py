"""导航入口视觉确认截图。"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
from _auth_token import teacher_token
TOKEN = teacher_token()
OUT = Path("D:/DSH/.shots/polish")


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 920})
        await ctx.add_init_script(
            f"localStorage.setItem('token','{TOKEN}');"
            "localStorage.setItem('user_id','24');"
            "localStorage.setItem('user_role','teacher');"
            "localStorage.setItem('dsh_course_id','math-g1');")
        page = await ctx.new_page()
        for name, path in [("20-admin-nav", "/admin"),
                           ("21-cap-nav", "/capability/math-g1"),
                           ("22-play-nav", "/play/math-g1"),
                           ("23-lb-nav", "/leaderboard")]:
            await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(2600)
            # 首次进闯关页会弹「关卡指引」，先关掉再截图
            try:
                guide = page.locator(".pp-guide-go")
                if await guide.count():
                    await guide.first.click(timeout=2000)
                    await page.wait_for_timeout(700)
            except Exception:
                pass
            await page.screenshot(path=str(OUT / f"{name}.png"))
            print("shot:", name)
        await b.close()


asyncio.run(main())
