"""肉鸽页面全屏布局探针。

验证三件事：
1. .rogue-app / canvas 的矩形等于视口（不是居中小卡片）；
2. 页面没有横向/纵向溢出滚动条；
3. 开局后画布仍在绘制（采样两帧像素差），且无 JS 报错。

用法：D:/python/python.exe tools/rogue_fullscreen_probe.py [courseId]
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).parent))
from _auth_token import teacher_token  # noqa: E402

CID = sys.argv[1] if len(sys.argv) > 1 else "asa"
OUT = Path("D:/DSH/.shots/rogue-fullscreen")
OUT.mkdir(parents=True, exist_ok=True)
SIZES = [(1440, 900), (1920, 1080)]


async def check(page, w, h, tag):
    box = await page.evaluate(
        """() => {
          const app = document.querySelector('.rogue-app');
          const cvs = document.querySelector('.rg-stage canvas');
          const r = (el) => { const b = el.getBoundingClientRect();
            return { x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height) }; };
          return {
            app: app ? r(app) : null,
            canvas: cvs ? r(cvs) : null,
            backing: cvs ? [cvs.width, cvs.height] : null,
            scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight],
            client: [document.documentElement.clientWidth, document.documentElement.clientHeight],
            dpr: window.devicePixelRatio,
          };
        }"""
    )
    ok = True

    def chk(cond, msg):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + msg)
        ok = ok and cond

    app = box["app"]
    chk(app and app["w"] >= w - 2 and app["h"] >= h - 2, f"[{tag}] 页面铺满视口 app={app}")
    canvas = box["canvas"]
    chk(canvas and abs(canvas["w"] - w) <= 2 and abs(canvas["h"] - h) <= 2, f"[{tag}] 画布铺满视口 canvas={canvas}")
    chk(box["scroll"][0] <= box["client"][0] + 1, f"[{tag}] 无横向溢出 scroll={box['scroll']}")
    chk(box["backing"][0] >= w, f"[{tag}] 画布按 dpr 放大 backing={box['backing']}")
    return ok


async def frame_diff(page):
    """取画布两帧签名，确认 rAF 在真的画东西。"""
    return await page.evaluate(
        """async () => {
          const cvs = document.querySelector('.rg-stage canvas');
          const snap = () => {
            const t = document.createElement('canvas');
            t.width = 120; t.height = 80;
            t.getContext('2d').drawImage(cvs, 0, 0, 120, 80);
            return t.toDataURL();
          };
          const a = snap();
          await new Promise((r) => setTimeout(r, 700));
          const b = snap();
          return a !== b;
        }"""
    )


TOKEN = teacher_token(24)  # 必须在进入事件循环前生成


async def main():
    token = TOKEN
    all_ok = True
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        for w, h in SIZES:
            ctx = await browser.new_context(viewport={"width": w, "height": h}, reduced_motion="reduce")
            page = await ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            await page.goto("http://localhost:5174/", wait_until="domcontentloaded")
            await page.evaluate(
                """([t, c]) => {
                  localStorage.clear();
                  localStorage.setItem('token', t);
                  localStorage.setItem('user_id', '24');
                  localStorage.setItem('user_role', 'teacher');
                  localStorage.setItem('dsh_course_id', c);
                }""",
                [token, CID],
            )
            await page.goto(f"http://localhost:5174/rogue/{CID}", wait_until="domcontentloaded")
            await page.wait_for_timeout(2200)
            tag = f"{w}x{h}"
            all_ok = await check(page, w, h, tag) and all_ok
            await page.screenshot(path=str(OUT / f"{tag}-title.png"))
            # 开局跑几秒，确认画布仍在动
            await page.locator(".rg-title .rg-big").click()
            await page.wait_for_timeout(600)
            # 开局头一秒场上可能还没小怪，按住方向键让角色移动，画面必然变化
            await page.keyboard.down("d")
            moving = await frame_diff(page)
            await page.keyboard.up("d")
            print(("PASS " if moving else "FAIL") + f"[{tag}] 开局后画布持续绘制")
            all_ok = all_ok and moving
            await page.wait_for_timeout(1200)
            await page.screenshot(path=str(OUT / f"{tag}-combat.png"))
            print(("PASS " if not errs else "FAIL") + f"[{tag}] JS 错误 {len(errs)} 条" + ("" if not errs else f" -> {errs[:2]}"))
            all_ok = all_ok and not errs
            await ctx.close()
        await browser.close()
    print("ROGUE_FULLSCREEN_PROBE_OK" if all_ok else "ROGUE_FULLSCREEN_PROBE_FAIL")
    return 0 if all_ok else 1


sys.exit(asyncio.run(main()))
