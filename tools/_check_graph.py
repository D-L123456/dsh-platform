"""验证建课工作台图谱：连线权重、缩放、平移、拖拽。

用法: python tools/_check_graph.py
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path("D:/DSH/.shots/graph")
OUT.mkdir(parents=True, exist_ok=True)
COURSE = "math-g1"

from _auth_token import teacher_token

TOKEN = teacher_token(24)
AUTH = f"""() => {{
    localStorage.clear();
    localStorage.setItem('token','{TOKEN}');
    localStorage.setItem('user_id','24');
    localStorage.setItem('user_role','teacher');
    localStorage.setItem('dsh_course_id','{COURSE}');
    localStorage.setItem('dsh_theme','book');
}}"""


async def main() -> None:
    ok: list[str] = []
    bad: list[str] = []

    def check(name: str, cond: bool, extra: str = "") -> None:
        (ok if cond else bad).append(name)
        print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 950}, reduced_motion="reduce")
        page = await ctx.new_page()
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(str(e)[:160]))
        page.on("console", lambda m: errs.append(m.text[:160]) if m.type == "error" else None)

        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
        await page.evaluate(AUTH)
        await page.goto(WEB + f"/studio/{COURSE}", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3000)

        nodes = await page.locator(".st-node").count()
        labels = await page.locator(".st-wlabel").count()
        print(f"节点 {nodes} 个，连线权重标签 {labels} 个")
        check("连线有权重标签", labels > 0, f"{labels} 个")
        first_label = (await page.locator(".st-wlabel").first.inner_text()).strip()
        check("权重默认均分（带 %）", first_label.endswith("%"), first_label)

        # 缩放：滚轮
        z0 = await page.locator(".st-zoom-val").inner_text()
        box = await page.locator(".st-canvas").bounding_box()
        await page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        await page.mouse.wheel(0, -400)
        await page.wait_for_timeout(400)
        z1 = await page.locator(".st-zoom-val").inner_text()
        check("滚轮可放大", z0 != z1, f"{z0} → {z1}")
        await page.mouse.wheel(0, 800)
        await page.wait_for_timeout(400)
        z2 = await page.locator(".st-zoom-val").inner_text()
        check("滚轮可缩小", z1 != z2, f"{z1} → {z2}")

        # 平移：拖空白
        inner0 = await page.locator(".st-inner").evaluate("el => getComputedStyle(el).transform")
        await page.mouse.move(box["x"] + 60, box["y"] + 60)
        await page.mouse.down()
        await page.mouse.move(box["x"] + 160, box["y"] + 120, steps=8)
        await page.mouse.up()
        await page.wait_for_timeout(300)
        inner1 = await page.locator(".st-inner").evaluate("el => getComputedStyle(el).transform")
        check("拖空白可平移画布", inner0 != inner1)

        # 适应窗口复位
        await page.locator(".st-zoom-txt", has_text="适应").click()
        await page.wait_for_timeout(400)

        # 拖节点
        node = page.locator(".st-node").first
        nb = await node.bounding_box()
        pos0 = await node.evaluate("el => el.style.left + ',' + el.style.top")
        await page.mouse.move(nb["x"] + nb["width"] / 2, nb["y"] + nb["height"] / 2)
        await page.mouse.down()
        await page.mouse.move(nb["x"] + nb["width"] / 2 + 120, nb["y"] + nb["height"] / 2 + 40, steps=10)
        await page.mouse.up()
        await page.wait_for_timeout(400)
        pos1 = await node.evaluate("el => el.style.left + ',' + el.style.top")
        check("节点可拖拽", pos0 != pos1, f"{pos0} → {pos1}")

        # 点权重标签 → 侧栏出现权重输入
        await page.locator(".st-wlabel").first.click()
        await page.wait_for_timeout(400)
        has_input = await page.locator(".st-weight-input").count()
        check("点权重标签可编辑", has_input == 1)
        total = (await page.locator(".st-weight-head b").first.inner_text()).strip()
        check("侧栏显示权重合计", total.endswith("%"), total)

        await page.screenshot(path=str(OUT / "studio-graph.png"))

        # 改一个权重 → 保存 → 校验落库
        await page.locator(".st-weight-input").first.fill("60")
        await page.locator(".st-weight-input").first.dispatch_event("change")
        await page.wait_for_timeout(300)
        await page.locator(".st-btn.st-primary").click()
        await page.wait_for_timeout(2500)

        c = httpx.Client(timeout=60, trust_env=False)
        pack = c.get(f"{API}/admin/{COURSE}/pack", headers={"Authorization": "Bearer " + TOKEN}).json()
        kk = (pack.get("knowledge") or {}).get("nodes") or []
        by_parent: dict[str, list] = {}
        for n in kk:
            if n.get("parent"):
                by_parent.setdefault(n["parent"], []).append(n)
        sums = {pid: round(sum(float(x.get("weight") or 0) for x in kids), 2) for pid, kids in by_parent.items()}
        check("每个能力下权重合计=100", all(abs(v - 100) < 0.6 for v in sums.values()), str(sums))

        print("JS 错误:", errs[:5])
        await b.close()

    print(f"\n通过 {len(ok)}/{len(ok) + len(bad)}")
    if bad:
        print("失败:", bad)


asyncio.run(main())
