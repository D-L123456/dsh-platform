"""交互链路：选课弹窗 -> 能力页 -> 闯关页。"""
import asyncio
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/run")
OUT.mkdir(parents=True, exist_ok=True)
COURSE = "math-g1"


async def login():
    u = f"flow_{uuid.uuid4().hex[:6]}"
    async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
        await c.post(f"{API}/auth/register",
                     json={"username": u, "password": "flow_123456", "name": "流程学生"})
        r = await c.post(f"{API}/auth/login", json={"username": u, "password": "flow_123456"})
        j = r.json()
    return str(j.get("user_id") or 0), j.get("token", "")


async def main():
    uid, token = await login()
    failed = []
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1600, "height": 900})
        page = await ctx.new_page()
        page.on("requestfailed", lambda r: failed.append(f"FAIL {r.method} {r.url[:100]}"))
        page.on("response", lambda r: failed.append(f"HTTP {r.status} {r.url[:100]}")
                if r.status >= 400 else None)
        await ctx.add_init_script(
            f"localStorage.setItem('token','{token}');localStorage.setItem('user_id','{uid}');")

        await page.goto(f"{WEB}/courses", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2500)

        card = page.locator(".cp-card", has_text="高一数学").first
        if not await card.count():
            card = page.locator(".cp-card").first
        name = (await card.locator("h3").inner_text()).strip()
        print("选中课程:", name)
        await card.locator("button", has_text="选择这门课").click()
        await page.wait_for_timeout(700)
        print("弹窗出现:", await page.locator(".cp-modal").count() == 1)
        await page.screenshot(path=str(OUT / "5-enroll-modal.png"))

        # 先测空班级码报错，再切自主学习
        await page.locator(".cp-mode", has_text="班级学习").click()
        await page.wait_for_timeout(300)
        await page.locator(".cp-modal-foot .cp-btn").click()
        await page.wait_for_timeout(600)
        err = await page.locator(".cp-class-msg.bad").inner_text() if await page.locator(".cp-class-msg.bad").count() else "(无报错)"
        print("空班级码校验:", err)

        await page.locator(".cp-mode", has_text="自主学习").click()
        await page.wait_for_timeout(300)
        await page.locator(".cp-modal-foot .cp-btn").click()
        await page.wait_for_timeout(3000)
        print("选课后 URL:", page.url)

        await page.screenshot(path=str(OUT / "6-capability.png"))
        body = (await page.inner_text("body"))[:300].replace("\n", " | ")
        print("能力页文本:", body)

        await page.goto(f"{WEB}/play/{COURSE}", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3000)
        await page.screenshot(path=str(OUT / "7-play.png"))
        body2 = (await page.inner_text("body"))[:400].replace("\n", " | ")
        print("闯关页文本:", body2)

        await b.close()

    print("\n== 失败请求 ==")
    for f in dict.fromkeys(failed):
        print("  ", f)


asyncio.run(main())
