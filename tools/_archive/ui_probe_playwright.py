"""浏览器探查：把前端页面跑起来，截图 + 抓控制台错误/失败请求。

只做"看清楚现在长什么样"，不做断言。产出的截图给人看。
"""
import asyncio
import json
import sys
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://127.0.0.1:5174"
OUT = Path("D:/DSH/docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)


async def login_student():
    u = f"ui_{uuid.uuid4().hex[:6]}"
    async with httpx.AsyncClient(timeout=30) as c:
        await c.post(f"{API}/auth/register",
                     json={"username": u, "password": "ui_123456", "name": "界面测试学生"})
        r = await c.post(f"{API}/auth/login", json={"username": u, "password": "ui_123456"})
        j = r.json()
    return str(j.get("user_id") or 0), j.get("token", "")


async def main():
    uid, token = await login_student()
    print(f"学生 uid={uid}")

    errors, failed = [], []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1440, "height": 900},
                                        device_scale_factor=1)
        page = await ctx.new_page()

        page.on("console", lambda m: errors.append(f"[{m.type}] {m.text[:200]}")
                if m.type in ("error", "warning") else None)
        page.on("requestfailed", lambda r: failed.append(f"{r.method} {r.url[:120]} {r.failure}"))
        page.on("response", lambda r: failed.append(f"HTTP {r.status} {r.url[:120]}")
                if r.status >= 400 else None)

        # 用 localStorage 注入登录态（前端 http.ts 从这里取 token）
        await ctx.add_init_script(
            f"localStorage.setItem('token','{token}');"
            f"localStorage.setItem('user_id','{uid}');"
        )

        for name, path in [("01-courses", "/courses"), ("02-play", "/play/math-g1")]:
            await page.goto(WEB + path, wait_until="networkidle", timeout=60000)
            await page.wait_for_timeout(1500)
            await page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
            title = await page.title()
            body = (await page.inner_text("body"))[:400].replace("\n", " | ")
            btns = await page.locator("button").all_inner_texts()
            print(f"\n== {path} ==")
            print("  title:", title)
            print("  text:", body[:260])
            print(f"  buttons({len(btns)}):", [b.strip()[:14] for b in btns if b.strip()][:14])

        await browser.close()

    print("\n== 控制台错误/警告 ==")
    for e in dict.fromkeys(errors):
        print("  ", e)
    print("== 失败请求 ==")
    for f in dict.fromkeys(failed):
        print("  ", f)
    print("\n截图目录:", OUT)


if __name__ == "__main__":
    asyncio.run(main())
