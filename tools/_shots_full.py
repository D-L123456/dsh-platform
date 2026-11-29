"""逐页长截图（整页），用来看整体版式与留白。

用法: python tools/_shots_full.py before|after [页面名...]
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
TAG = sys.argv[1] if len(sys.argv) > 1 else "before"
ONLY = sys.argv[2:]
OUT = Path("D:/DSH/.shots/beautify") / TAG
OUT.mkdir(parents=True, exist_ok=True)

from _auth_token import teacher_token, user_token

TEACHER = teacher_token()
STUDENT = user_token(1793, "student")   # 朱婉清：math-g1 满数据
COURSE = "math-g1"
THEME = __import__('os').environ.get('DSH_THEME','book')


def auth(token: str, uid: int, role: str) -> str:
    return f"""() => {{
        localStorage.clear();
        localStorage.setItem('token','{token}');
        localStorage.setItem('user_id','{uid}');
        localStorage.setItem('user_role','{role}');
        localStorage.setItem('dsh_course_id','{COURSE}');
        localStorage.setItem('dsh_theme','{THEME}');
    }}"""


PAGES = [
    ("s1-portal", "student", "/"),
    ("s2-courses", "student", "/courses"),
    ("s3-capability", "student", f"/capability/{COURSE}"),
    ("s4-play", "student", f"/play/{COURSE}"),
    ("s5-leaderboard", "student", "/leaderboard"),
    ("s6-graph", "student", f"/graph/{COURSE}"),
    ("s7-abilities", "student", "/abilities"),
    ("t1-home", "teacher", "/teacher"),
    ("t2-studio", "teacher", f"/studio/{COURSE}"),
    ("t3-levels", "teacher", f"/studio/{COURSE}/levels"),
    ("t4-stats", "teacher", f"/studio/{COURSE}/stats"),
    ("t5-review", "teacher", f"/studio/{COURSE}/review"),
    ("t6-settings", "teacher", f"/studio/{COURSE}/settings"),
]


async def main() -> None:
    todo = [p for p in PAGES if not ONLY or any(k in p[0] for k in ONLY)]
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctxs = {}
        for role, token, uid in (("student", STUDENT, 1793), ("teacher", TEACHER, 24)):
            if not any(pp[1] == role for pp in todo):
                continue
            ctx = await b.new_context(viewport={"width": 1500, "height": 940}, reduced_motion="reduce")
            page = await ctx.new_page()
            await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
            await page.evaluate(auth(token, uid, role))
            ctxs[role] = page
        for name, role, path in todo:
            page = ctxs[role]
            await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(6200)
            # 收起顶部抽屉（Esc 是它自带的关闭键），避免遮挡页面顶部
            await page.keyboard.press("Escape")
            await page.wait_for_timeout(400)
            # 闯关页开场会弹「关卡指引」，点掉它再截图
            for sel in (".pp-guide-go", ".pp-guide-skip"):
                try:
                    if await page.locator(sel).count():
                        await page.locator(sel).first.click(timeout=1200)
                        await page.wait_for_timeout(700)
                except Exception:
                    pass
            await page.screenshot(path=str(OUT / f"{name}-full.png"), full_page=True)
            print("shot", name, flush=True)
        await b.close()
    print("out:", OUT)


asyncio.run(main())
