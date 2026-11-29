"""启动后的快速巡检：登录 -> 首页 -> 课程中心 -> 能力页 -> 闯关页，截图并抓错误。"""
import asyncio
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/run")
OUT.mkdir(parents=True, exist_ok=True)


async def login_student():
    u = f"run_{uuid.uuid4().hex[:6]}"
    async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
        await c.post(f"{API}/auth/register",
                     json={"username": u, "password": "run_123456", "name": "巡检学生"})
        r = await c.post(f"{API}/auth/login", json={"username": u, "password": "run_123456"})
        j = r.json()
    return str(j.get("user_id") or 0), j.get("token", "")


async def main():
    uid, token = await login_student()
    print(f"学生 uid={uid} token_len={len(token)}")
    errors, failed = [], []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1600, "height": 900})
        page = await ctx.new_page()
        page.on("console", lambda m: errors.append(f"[{m.type}] {m.text[:180]}")
                if m.type in ("error", "warning") else None)
        page.on("requestfailed", lambda r: failed.append(f"FAIL {r.method} {r.url[:110]}"))
        page.on("response", lambda r: failed.append(f"HTTP {r.status} {r.url[:110]}")
                if r.status >= 400 else None)
        await ctx.add_init_script(
            f"localStorage.setItem('token','{token}');"
            f"localStorage.setItem('user_id','{uid}');"
        )

        targets = [("1-root", "/"), ("2-courses", "/courses"),
                   ("3-capability", "/capability/math-g1"), ("4-play", "/play/math-g1")]
        for name, path in targets:
            try:
                await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(2500)
                await page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)
                txt = (await page.inner_text("body"))[:200].replace("\n", " | ")
                print(f"\n== {path} == title={await page.title()}")
                print("   text:", txt)
                ov = await page.evaluate(
                    "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,"
                    " sh: document.documentElement.scrollHeight, ch: document.documentElement.clientHeight})")
                print("   overflow:", ov, "H-SCROLL!" if ov["sw"] > ov["cw"] + 2 else "")
            except Exception as e:
                print(f"\n== {path} == EXCEPTION {type(e).__name__}: {e}")

        await browser.close()

    print("\n== console errors ==")
    for e in dict.fromkeys(errors):
        print("  ", e)
    print("== failed requests ==")
    for f in dict.fromkeys(failed):
        print("  ", f)
    print("shots:", OUT)


asyncio.run(main())
