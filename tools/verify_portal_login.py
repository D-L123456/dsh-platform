"""门户登录卡的三态回归：未登录 / 已登录 / 退出后。

核心断言：已登录时卡片里应该是"当前已登录 + 进入 + 退出"，而不是又要一遍账号密码
（否则会出现"右上角显示已登录、卡片里却让你登录"的矛盾）。
"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
from _auth_token import teacher_token
TOKEN = teacher_token()
OUT = Path("D:/DSH/.shots/run")
OUT.mkdir(parents=True, exist_ok=True)


async def head_text(page):
    return " ".join((await page.locator(".portal-actions").inner_text()).split())


async def card_text(page, side):
    loc = page.locator(f".portal-side.{side}")
    return " ".join((await loc.inner_text()).split())


async def open_card(page, side):
    """悬停展开（比点击稳定：点击是 toggle，鼠标位置不同会翻回去）。"""
    await page.locator(f".portal-side.{side}").hover()
    await page.wait_for_timeout(800)
    await page.locator(f".portal-side.{side} .portal-login").wait_for(state="visible", timeout=5000)


async def main():
    res = []
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 920})
        page = await ctx.new_page()
        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)

        # ---- 1. 未登录 ----
        await page.evaluate("() => localStorage.clear()")
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(2000)
        head = await head_text(page)
        await open_card(page, "teacher")
        t = await card_text(page, "teacher")
        n_input = await page.locator(".portal-side.teacher .login-input").count()
        cond = {
            "右上角含未登录": "未登录" in head,
            "卡内标题是教师登录": "教师登录" in t,
            "有两个输入框": n_input == 2,   # placeholder 不进 inner_text，只能数元素
        }
        ok1 = all(cond.values())
        print("[1] 未登录")
        print("    右上角:", head)
        print("    卡内文案:", t[-90:])
        print("    条件:", cond)
        print("   ", "PASS" if ok1 else "FAIL")
        res.append(ok1)
        await page.screenshot(path=str(OUT / "30-portal-anon.png"))

        # ---- 2. 已登录（教师）----
        await page.evaluate(f"""() => {{
            localStorage.setItem('token','{TOKEN}');
            localStorage.setItem('user_id','24');
            localStorage.setItem('user_name','陈教授');
            localStorage.setItem('user_username','teacher01');
            localStorage.setItem('user_role','teacher');
        }}""")
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_timeout(2400)
        head = await head_text(page)
        await open_card(page, "teacher")
        t = await card_text(page, "teacher")
        inputs_in_teacher = await page.locator(".portal-side.teacher .login-input").count()
        ok2 = ("教师 · 陈教授" in head) and ("当前已登录" in t) and inputs_in_teacher == 0
        print("\n[2] 已登录（教师）")
        print("    右上角:", head)
        print("    教师卡:", t[:90])
        print("    教师卡内输入框数:", inputs_in_teacher, "（应为 0）")
        print("   ", "PASS" if ok2 else "FAIL")
        res.append(ok2)
        await page.screenshot(path=str(OUT / "31-portal-teacher-in.png"))

        # 学生卡：应提示会替换身份，而不是静默给表单
        await open_card(page, "student")
        st = await card_text(page, "student")
        ok3 = "会替换为学生身份" in st
        print("\n[3] 已登录教师看学生卡")
        print("    学生卡:", st[:100])
        print("   ", "PASS" if ok3 else "FAIL")
        res.append(ok3)

        # ---- 4. 卡片内退出 ----
        await open_card(page, "teacher")
        await page.locator(".portal-side.teacher .login-switch span").click()
        await page.wait_for_timeout(1200)
        head = await head_text(page)
        t = await card_text(page, "teacher")
        left = await page.evaluate(
            "() => ({name: localStorage.getItem('user_name'), token: !!localStorage.getItem('token')})")
        ok4 = ("未登录" in head) and left["name"] is None and left["token"] is False
        print("\n[4] 卡片内退出登录")
        print("    右上角:", head)
        print("    localStorage:", left)
        print("   ", "PASS" if ok4 else "FAIL")
        res.append(ok4)
        await page.screenshot(path=str(OUT / "32-portal-after-logout.png"))

        await b.close()
    print("\n总计:", "全部通过" if all(res) else f"{res.count(False)} 项失败")


asyncio.run(main())
