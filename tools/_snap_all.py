"""全站页面快照：用于统一打磨前后的目视对比。"""
import asyncio
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/polish")
OUT.mkdir(parents=True, exist_ok=True)

PAGES = [
    ("01-portal", "/"),
    ("02-courses", "/courses"),
    ("03-capability", "/capability/math-g1"),
    ("04-play", "/play/math-g1"),
    ("05-leaderboard", "/leaderboard"),
    ("06-admin", "/admin"),
    ("07-graph", "/knowledge-graph/math-g1"),
]


async def login(role="student"):
    u = f"pol_{uuid.uuid4().hex[:6]}"
    async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
        await c.post(f"{API}/auth/register",
                     json={"username": u, "password": "pol_123456", "name": "打磨用户", "role": role})
        j = (await c.post(f"{API}/auth/login",
                          json={"username": u, "password": "pol_123456"})).json()
    return str(j.get("user_id") or 0), j.get("token", ""), j.get("role", role)


async def main():
    uid, token, role = await login()
    async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
        await c.post(f"{API}/enrollments/math-g1",
                     json={"class_code": ""}, headers={"Authorization": "Bearer " + token})
    print("uid", uid, "role", role)

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1600, "height": 900})
        page = await ctx.new_page()
        await ctx.add_init_script(
            f"localStorage.setItem('token','{token}');"
            f"localStorage.setItem('user_id','{uid}');"
            f"localStorage.setItem('user_role','{role}');")
        for name, path in PAGES:
            try:
                await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(2600)
                await page.screenshot(path=str(OUT / f"{name}.png"))
                ov = await page.evaluate(
                    "() => ({sw:document.documentElement.scrollWidth,cw:document.documentElement.clientWidth,"
                    "sh:document.documentElement.scrollHeight,ch:document.documentElement.clientHeight})")
                flag = "H-OVERFLOW" if ov["sw"] > ov["cw"] + 2 else ""
                print(f"{name:16s} {path:28s} {ov['sw']}x{ov['sh']} {flag}")
            except Exception as e:
                print(f"{name} FAIL {type(e).__name__}: {e}")
        await b.close()
    print("out:", OUT)


asyncio.run(main())
