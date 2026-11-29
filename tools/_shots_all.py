"""美化基线截图：学生态（有数据的学生）+ 教师端全部关键页。

用法::
    python tools/_shots_all.py           # 存到 .shots/beautify/before
    python tools/_shots_all.py after     # 存到 .shots/beautify/after
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
TAG = sys.argv[1] if len(sys.argv) > 1 else "before"
OUT = Path("D:/DSH/.shots/beautify") / TAG
OUT.mkdir(parents=True, exist_ok=True)

from _auth_token import teacher_token, user_token

TEACHER = teacher_token()
STUDENT = user_token(1793, "student")   # 朱婉清：math-g1 满数据
COURSE = "math-g1"


def auth(token: str, uid: int, role: str, theme: str = "duo") -> str:
    return f"""() => {{
        localStorage.clear();
        localStorage.setItem('token','{token}');
        localStorage.setItem('user_id','{uid}');
        localStorage.setItem('user_role','{role}');
        localStorage.setItem('dsh_course_id','{COURSE}');
        localStorage.setItem('dsh_theme','{theme}');
    }}"""


PAGES = [
    ("s1-portal", "/"),
    ("s2-courses", "/courses"),
    ("s3-capability", f"/capability/{COURSE}"),
    ("s4-play", f"/play/{COURSE}"),
    ("s5-leaderboard", "/leaderboard"),
    ("s6-graph", f"/graph/{COURSE}"),
    ("s7-abilities", "/abilities"),
    ("t1-home", "/teacher"),
    ("t2-studio", f"/studio/{COURSE}"),
    ("t3-levels", f"/studio/{COURSE}/levels"),
    ("t4-stats", f"/studio/{COURSE}/stats"),
    ("t5-review", f"/studio/{COURSE}/review"),
    ("t6-settings", f"/studio/{COURSE}/settings"),
]


async def main() -> None:
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        for role, token, uid, prefix in (
            ("student", STUDENT, 1793, "s"),
            ("teacher", TEACHER, 24, "t"),
        ):
            ctx = await b.new_context(
                viewport={"width": 1500, "height": 940},
                reduced_motion="reduce",
            )
            page = await ctx.new_page()
            await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
            await page.evaluate(auth(token, uid, role))
            for name, path in PAGES:
                if not name.startswith(prefix):
                    continue
                await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(2600)
                await page.screenshot(path=str(OUT / f"{name}.png"), full_page=False)
                print("shot", name, flush=True)
            await ctx.close()
        await b.close()
    print("out:", OUT)


asyncio.run(main())
