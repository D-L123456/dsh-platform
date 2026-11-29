"""稀疏数据课程的学情看板截图（验证等高拉伸不会裂开）。"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/stats")
OUT.mkdir(parents=True, exist_ok=True)

from _auth_token import teacher_token

TOKEN = teacher_token()
AUTH = f"""() => {{
    localStorage.clear();
    localStorage.setItem('token','{TOKEN}');
    localStorage.setItem('user_id','24');
    localStorage.setItem('user_role','teacher');
}}"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 1000}, reduced_motion="reduce")
        page = await ctx.new_page()
        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
        await page.evaluate(AUTH)
        for cid in ["c-xjp59n", "biology-g1", "database"]:
            await page.goto(WEB + f"/studio/{cid}/stats", wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(2600)
            await page.screenshot(path=str(OUT / f"sparse-{cid}.png"), full_page=True)
            print("shot", cid)
        await b.close()


asyncio.run(main())
