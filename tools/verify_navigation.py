"""导航出口回归：每个二级页面都必须能出去，深链进入也不能卡住。"""
import asyncio

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
from _auth_token import teacher_token
TOKEN = teacher_token()
COURSE = "math-g1"


async def check(page, name, path, selector, expect_prefix, timeout=2600):
    """直接打开 path（模拟从外部链接进入，没有历史），点 selector，看落到哪。"""
    await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(3000)
    # 闯关页首次进入会弹「关卡指引」，它的遮罩会拦截点击，先关掉
    for sel in (".pp-guide-go", ".pp-guide .pp-btn", ".pp-guide-close"):
        try:
            el = page.locator(sel)
            if await el.count():
                await el.first.click(timeout=1500)
                await page.wait_for_timeout(500)
                break
        except Exception:
            continue
    before = page.url
    try:
        await page.locator(selector).first.click(timeout=5000)
    except Exception:
        # 偶发：首屏还没稳定（如闯关页的关卡指引弹窗），等一会再点一次
        await page.wait_for_timeout(1500)
        try:
            await page.locator(selector).first.click(timeout=6000)
        except Exception as e2:
            print(f"[{name}] ✗ 点不到 {selector}: {type(e2).__name__}")
            return False
    await page.wait_for_timeout(1400)
    after = page.url
    ok = after.startswith(WEB + expect_prefix)
    print(f"[{name}]")
    print(f"   从 {before.replace(WEB,'')}  →  {after.replace(WEB,'')}")
    print(f"   {'PASS' if ok else 'FAIL'}（期望落在 {expect_prefix}）")
    return ok


async def main():
    res = []
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 920})
        await ctx.add_init_script(
            f"localStorage.setItem('token','{TOKEN}');"
            "localStorage.setItem('user_id','24');"
            "localStorage.setItem('user_role','teacher');"
            f"localStorage.setItem('dsh_course_id','{COURSE}');")
        page = await ctx.new_page()

        res.append(await check(page, "教师后台 → 门户首页（品牌区）", "/admin",
                               "a.ad-brand-home", "/"))
        res.append(await check(page, "能力页 → 首页（⌂）", f"/capability/{COURSE}",
                               "button.cap-home", "/"))
        res.append(await check(page, "闯关页 → 首页（⌂）", f"/play/{COURSE}",
                               'a.pp-btn-ghost[href="/"]', "/"))
        res.append(await check(page, "选课中心 → 门户首页", "/courses",
                               "a.cp-btn-ghost:has-text('门户首页')", "/"))
        # 深链直接进排行榜：没有历史，返回必须自己找落点
        res.append(await check(page, "排行榜 → 返回（无历史兜底）", "/leaderboard",
                               "button.back-btn", "/capability/"))
        # 未登录访问 /admin：必须被路由守卫挡回首页（不是先进去再报 403）
        anon = await b.new_context(viewport={"width": 1200, "height": 800})
        ap = await anon.new_page()
        await ap.goto(WEB + "/admin", wait_until="domcontentloaded", timeout=45000)
        await ap.wait_for_timeout(1800)
        ok = ap.url.rstrip("/") == WEB
        print(f"[未登录访问 /admin]\n   落到 {ap.url.replace(WEB,'/')}\n   {'PASS' if ok else 'FAIL'}")
        res.append(ok)
        await anon.close()

        # 未知路径兜底
        await page.goto(WEB + "/a-path-that-does-not-exist", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(1500)
        ok = page.url.rstrip("/") == WEB
        print(f"[未知路径兜底]\n   落到 {page.url.replace(WEB,'/')}\n   {'PASS' if ok else 'FAIL'}")
        res.append(ok)

        await b.close()
    print("\n总计:", "全部通过" if all(res) else f"{res.count(False)} 项失败")


asyncio.run(main())
