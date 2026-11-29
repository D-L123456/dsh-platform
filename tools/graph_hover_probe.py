"""能力图谱悬停口径探针（真实浏览器）。

同一张 StudioView 画布被两端复用，悬停规则必须分开：
  - 教师端 /studio/:cid（编辑态）：悬停完全不响应，不虚化 / 不高亮 / 不弹卡
  - 学生端 /graph/:cid（只读态）：压暗模糊其余子树 + 高亮当前子树 + 权重关系卡

用法: python tools/graph_hover_probe.py [course_id]
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
COURSE = sys.argv[1] if len(sys.argv) > 1 else "c-xjp59n"
OUT = Path("D:/DSH/.shots/graph")
OUT.mkdir(parents=True, exist_ok=True)

from _auth_token import teacher_token

TOKEN = teacher_token(24)
AUTH = f"""() => {{
  localStorage.clear();
  localStorage.setItem('token','{TOKEN}');
  localStorage.setItem('user_id','24');
  localStorage.setItem('user_role','teacher');
  localStorage.setItem('dsh_course_id','{COURSE}');
  for (const k of ['teacher','studio','graph','capability']) {{
    localStorage.setItem('dsh_guide_v2_teacher_'+k,'done');
    localStorage.setItem('dsh_guide_v2_student_'+k,'done');
  }}
}}"""

SAMPLE = """(() => {
  const dimNodes = document.querySelectorAll('.st-node.st-dim').length;
  const dimLinks = document.querySelectorAll('.st-link.dim').length;
  const dimLabels = document.querySelectorAll('.st-wlabel.dim').length;
  const dimCenter = document.querySelectorAll('.st-center.st-dim').length;
  const probe = document.querySelector('.st-node.st-dim') || document.querySelector('.st-node');
  return {
    caps: document.querySelectorAll('.st-node.is-cap').length,
    labels: document.querySelectorAll('.st-wlabel').length,
    dimNodes, dimLinks, dimLabels, dimCenter,
    dimTotal: dimNodes + dimLinks + dimLabels + dimCenter,
    blur: probe ? getComputedStyle(probe).filter : 'none',
    card: !!document.querySelector('.st-wcard'),
    hotLinks: document.querySelectorAll('.st-link.hot').length,
    hotLabels: document.querySelectorAll('.st-wlabel.hot').length,
  };
})()"""


async def inspect(page, path: str, tag: str) -> dict:
    await page.goto(WEB + path, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(2800)
    cap = page.locator(".st-node.is-cap").first
    if await cap.count() == 0:
        print(f"[SKIP] {tag}: no capability node at {path}")
        return {}
    await cap.hover()
    await page.wait_for_timeout(500)
    d = await page.evaluate(SAMPLE)
    await page.screenshot(path=str(OUT / f"hover-{tag}.png"))
    print(f"[{tag}] {path} -> {d}")
    return d


async def main() -> None:
    bad: list[str] = []

    def check(name: str, cond: bool) -> None:
        print(f"[{'PASS' if cond else 'FAIL'}] {name}")
        if not cond:
            bad.append(name)

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 950}, reduced_motion="reduce")
        page = await ctx.new_page()
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        page.on("console", lambda m: errs.append(m.text[:200]) if m.type == "error" else None)

        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
        await page.evaluate(AUTH)

        t = await inspect(page, f"/studio/{COURSE}", "teacher")
        r = await inspect(page, f"/graph/{COURSE}", "readonly")

        check("教师端有可悬停的能力节点", t.get("caps", 0) > 0)
        check("教师端悬停后没有任何虚化类", t.get("dimTotal") == 0)
        check("教师端悬停后节点无 blur 滤镜", "blur" not in t.get("blur", "none"))
        check("教师端悬停不产生子树高亮", t.get("hotLinks", 0) + t.get("hotLabels", 0) == 0)
        check("教师端悬停不弹权重关系卡", not t.get("card"))

        check("只读视图有可悬停的能力节点", r.get("caps", 0) > 0)
        check("只读视图悬停后虚化其余子树", r.get("dimTotal", 0) > 0)
        check("只读视图节点带 blur 滤镜", "blur" in r.get("blur", ""))
        check("只读视图保留子树高亮", r.get("hotLinks", 0) + r.get("hotLabels", 0) > 0)
        check("只读视图保留权重关系卡", bool(r.get("card")))
        check("无 JS 报错", not errs)

        await b.close()

    if errs:
        print("JS ERRORS:", errs[:5])
    print("GRAPH_HOVER_PROBE_OK" if not bad else "GRAPH_HOVER_PROBE_FAIL: " + ", ".join(bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    asyncio.run(main())
