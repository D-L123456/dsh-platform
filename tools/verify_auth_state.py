"""验证：残留登录信息 + 过期 token 时，首页必须显示"未登录"。"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
EXPIRED = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIyNCIsInJvbGUiOiJ0ZWFjaGVyIiwiZXhwIjoxNzkyNzE4NzMwLCJpYXQiOjE3OTI2MzIzMzB9.WrD8Dik8WagRrDbQkm3jbcHrNi0WZZQijHsMrkJpDL0"
OUT = Path("D:/DSH/.shots/run")
OUT.mkdir(parents=True, exist_ok=True)


async def case(page, name, init_script, expect_logged_in):
    ctx = page.context
    await ctx.clear_cookies()
    await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
    await page.evaluate("() => localStorage.clear()")
    await page.evaluate(init_script)
    await page.reload(wait_until="domcontentloaded")
    await page.wait_for_timeout(2200)

    head = await page.locator(".portal-actions").inner_text()
    head = " ".join(head.split())
    left = await page.evaluate(
        "() => ({id: localStorage.getItem('user_id'), name: localStorage.getItem('user_name'),"
        " role: localStorage.getItem('user_role'), token: !!localStorage.getItem('token')})")
    print(f"\n[{name}]")
    print("  右上角:", head)
    print("  残留:", left)

    ok = True
    if expect_logged_in:
        if "未登录" in head:
            print("  ✗ 期望已登录，却显示未登录")
            ok = False
    else:
        if "未登录" not in head:
            print("  ✗ 期望未登录，却没显示「未登录」")
            ok = False
        if "DL" in head or "老师" in head:
            print("  ✗ 未登录却显示了身份信息")
            ok = False
        if left["name"] or left["role"]:
            print("  ✗ localStorage 里仍有残留身份字段")
            ok = False
    print("  结果:", "PASS" if ok else "FAIL")
    return ok


async def main():
    results = []
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 900})
        page = await ctx.new_page()

        results.append(await case(
            page, "残留身份 + 过期 token（本次 bug 场景）",
            "() => {localStorage.setItem('user_id','24');"
            "localStorage.setItem('user_name','DL');"
            "localStorage.setItem('user_username','dl');"
            "localStorage.setItem('user_role','teacher');"
            f"localStorage.setItem('token','{EXPIRED}');}}",
            expect_logged_in=False))

        results.append(await case(
            page, "只有残留身份、没有 token",
            "() => {localStorage.setItem('user_id','24');"
            "localStorage.setItem('user_name','DL');"
            "localStorage.setItem('user_role','teacher');}",
            expect_logged_in=False))

        await page.screenshot(path=str(OUT / "12-portal-loggedout.png"))

        # 真实登录一次，确认正常路径没被破坏
        await page.evaluate("() => localStorage.clear()")
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(1800)
        await page.locator(".portal-side.student").first.click()
        await page.wait_for_timeout(600)
        inputs = page.locator(".portal-side.student .login-input")
        await inputs.nth(0).fill("fix_026c3f")
        await inputs.nth(1).fill("fix_123456")
        await page.locator(".portal-side.student .login-btn").click()
        await page.wait_for_timeout(2400)
        await page.goto(WEB + "/", wait_until="domcontentloaded")
        await page.wait_for_timeout(2000)
        head = " ".join((await page.locator(".portal-actions").inner_text()).split())
        print("\n[真实登录后回到首页]")
        print("  右上角:", head)
        ok = "未登录" not in head
        print("  结果:", "PASS" if ok else "FAIL")
        results.append(ok)

        await page.screenshot(path=str(OUT / "13-portal-loggedin.png"))
        await b.close()

    print("\n总计:", "全部通过" if all(results) else "存在失败")


asyncio.run(main())
