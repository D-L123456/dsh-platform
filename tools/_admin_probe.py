"""教师后台侧栏截图：验证功能区顺序与命名。"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from _auth_token import teacher_token
TOKEN = teacher_token()
OUT = Path("D:/DSH/.shots/polish")
OUT.mkdir(parents=True, exist_ok=True)


async def main():
    bad = []
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 940})
        page = await ctx.new_page()
        page.on("response", lambda r: bad.append(f"HTTP {r.status} {r.url[:90]}")
                if r.status >= 400 else None)
        await ctx.add_init_script(
            f"localStorage.setItem('token','{TOKEN}');"
            "localStorage.setItem('user_id','24');"
            "localStorage.setItem('user_role','teacher');"
            "localStorage.setItem('dsh_course_id','math-g1');")

        await page.goto("http://localhost:5174/admin", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3200)

        items = await page.locator(".ad-nav-item").all_inner_texts()
        print("侧栏项：")
        for i, t in enumerate(items, 1):
            print(f"  {i}. {' '.join(t.split())}")

        caption = await page.locator(".ad-nav-caption").count()
        print("流程说明行存在:", caption == 1,
              await page.locator(".ad-nav-caption").inner_text() if caption else "")

        await page.screenshot(path=str(OUT / "10-admin-nav.png"))
        await page.locator(".ad-nav-item", has_text="知识库导入").click()
        await page.wait_for_timeout(1200)
        await page.screenshot(path=str(OUT / "11-admin-kb.png"))
        h2 = await page.locator(".ad-panel:visible .ad-h2").first.inner_text()
        print("知识库面板标题:", h2)

        await b.close()
    print("\n4xx/5xx:", dict.fromkeys(bad) or "无")


asyncio.run(main())
