"""全站巡检测 bug：逐页抓 控制台错误 / 未捕获异常 / 4xx·5xx 请求，并做几次关键交互。

用法::
    python tools/_bug_sweep.py                 # 全部页面
    python tools/_bug_sweep.py play stats      # 只跑名字含关键词的

产出：控制台摘要 + .shots/bugs/<page>.png
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/bugs")
OUT.mkdir(parents=True, exist_ok=True)

from _auth_token import teacher_token, user_token

TEACHER = teacher_token(24)
STUDENT = user_token(1793)
COURSE = "math-g1"

# 前端自己吃掉、不算 bug 的噪音
IGNORE = ("favicon", "lucide-vue-next.js?v=", "ERR_ABORTED", "Download the Vue Devtools")


def auth(token: str, uid: int, role: str, course: str = COURSE) -> str:
    return f"""() => {{
        localStorage.clear();
        localStorage.setItem('token','{token}');
        localStorage.setItem('user_id','{uid}');
        localStorage.setItem('user_role','{role}');
        localStorage.setItem('dsh_course_id','{course}');
        localStorage.setItem('dsh_theme','book');
    }}"""


PAGES = [
    ("portal", "student", "/"),
    ("courses", "student", "/courses"),
    ("capability", "student", f"/capability/{COURSE}"),
    ("play", "student", f"/play/{COURSE}"),
    ("leaderboard", "student", "/leaderboard"),
    ("graph", "student", f"/graph/{COURSE}"),
    ("abilities", "student", "/abilities"),
    ("teacher-home", "teacher", "/teacher"),
    ("studio", "teacher", f"/studio/{COURSE}"),
    ("levels", "teacher", f"/studio/{COURSE}/levels"),
    ("stats", "teacher", f"/studio/{COURSE}/stats"),
    ("review", "teacher", f"/studio/{COURSE}/review"),
    ("settings", "teacher", f"/studio/{COURSE}/settings"),
    ("admin", "teacher", "/admin"),
]


class Rec:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.http: list[str] = []

    def clear(self) -> None:
        self.errors.clear()
        self.http.clear()

    def noisy(self, t: str) -> bool:
        return any(k.lower() in t.lower() for k in IGNORE)


async def main() -> None:
    only = sys.argv[1:]
    todo = [p for p in PAGES if not only or any(k in p[0] for k in only)]
    rec = Rec()

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        pages = {}
        for role, token, uid in (("student", STUDENT, 1793), ("teacher", TEACHER, 24)):
            if not any(x[1] == role for x in todo):
                continue
            ctx = await b.new_context(viewport={"width": 1500, "height": 940}, reduced_motion="reduce")
            pg = await ctx.new_page()
            pg.on("console", lambda m: rec.errors.append(f"console.{m.type}: {m.text[:220]}")
                  if m.type in ("error", "warning") and not rec.noisy(m.text) else None)
            pg.on("pageerror", lambda e: rec.errors.append(f"pageerror: {str(e)[:220]}"))
            pg.on("response", lambda r: rec.http.append(f"{r.status} {r.url.split('/api/v1')[-1][:110]}")
                  if r.status >= 400 and not rec.noisy(r.url) else None)
            await pg.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
            await pg.evaluate(auth(token, uid, role))
            pages[role] = pg

        for name, role, path in todo:
            pg = pages[role]
            rec.clear()
            await pg.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
            await pg.wait_for_timeout(3200)
            await pg.keyboard.press("Escape")
            await pg.wait_for_timeout(300)
            await pg.screenshot(path=str(OUT / f"{name}.png"))
            bad = list(dict.fromkeys(rec.errors))
            http = list(dict.fromkeys(rec.http))
            flag = "❌" if (bad or http) else "✓"
            print(f"{flag} {name:14s} {path}")
            for e in bad[:6]:
                print("     ", e)
            for h in http[:6]:
                print("      HTTP", h)
            sys.stdout.flush()

        await b.close()
    print("out:", OUT)


asyncio.run(main())
