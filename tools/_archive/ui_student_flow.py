"""学生视角完整交互：已通关第 1 关 → 进入第 2 关答题 → 提交看判分 → 排行榜。

每步截图；另外做几条客观布局检查（横向溢出 / 文本截断 / 控制台错误）。
"""
import asyncio
import sys
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://127.0.0.1:5174"
COURSE = "math-g1"
OUT = Path("D:/DSH/docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)

CHECK_W, CHECK_H = 1440, 900


def correct(item):
    p, t = item.payload, item.type
    if t == "choice":
        return p["answer"]
    if t == "multi_choice":
        return p["answers"]
    if t == "judge":
        return p["answer"]
    if t == "fill_blank":
        return [b["accept"][0] for b in p["blanks"]]
    if t == "order":
        return p["items"]
    if t == "line_match":
        return {"mapping": {str(i): pr["right"] for i, pr in enumerate(p["pairs"])}}
    if t == "short_answer":
        return p.get("reference") or "（略）"
    return None


async def prepare_student():
    """新学生 + 通过 API 通关第 1 关（让界面有真实进度）。"""
    sys.path.insert(0, "D:/DSH/backend")
    from app.services.packs import get_store
    pack = get_store().load(COURSE, use_cache=False)

    u = f"ui_{uuid.uuid4().hex[:6]}"
    async with httpx.AsyncClient(timeout=60) as c:
        await c.post(f"{API}/auth/register",
                     json={"username": u, "password": "ui_123456", "name": "界面学生"})
        j = (await c.post(f"{API}/auth/login",
                          json={"username": u, "password": "ui_123456"})).json()
        H = {"Authorization": f"Bearer {j.get('token','')}"}
        for tid in [t.id for t in pack.levels[0].tasks]:
            for st in pack.stages[tid]:
                ans = {it.id: correct(it) for it in st.items}
                await c.post(f"{API}/submit/{COURSE}/{tid}/stage/{st.stage}",
                             headers=H, json={"answers": ans, "elapsed_ms": 30000})
    return str(j.get("user_id")), j.get("token", "")


async def layout_report(page, tag):
    """客观布局检查：横向溢出 + 被裁切的文本元素。"""
    m = await page.evaluate("""() => {
        const de = document.documentElement;
        const vw = window.innerWidth;
        const overflowX = de.scrollWidth - vw;
        const clipped = [];
        for (const el of document.querySelectorAll('*')) {
            if (el.children.length) continue;
            const r = el.getBoundingClientRect();
            if (r.width === 0 || r.height === 0) continue;
            if (el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflow !== 'visible') {
                clipped.push((el.className || el.tagName) + ' :: ' + (el.textContent || '').trim().slice(0, 24));
            }
        }
        return {vw, docW: de.scrollWidth, overflowX, clipped: clipped.slice(0, 8)};
    }""")
    print(f"   [布局] {tag}: 视口 {m['vw']} / 文档宽 {m['docW']} / 横向溢出 {m['overflowX']}px")
    if m["clipped"]:
        print(f"   [布局] 有 {len(m['clipped'])} 处文本被裁切:")
        for c in m["clipped"]:
            print("        -", c)
    return m


async def main():
    uid, token = await prepare_student()
    print(f"学生 uid={uid}（已通过 API 通关第 1 关）")
    errors, failed = [], []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": CHECK_W, "height": CHECK_H})
        page = await ctx.new_page()
        page.on("console", lambda m: errors.append(f"[{m.type}] {m.text[:160]}")
                if m.type == "error" else None)
        page.on("requestfailed", lambda r: failed.append(f"{r.method} {r.url[:100]}"))
        page.on("response", lambda r: failed.append(f"HTTP {r.status} {r.url[:100]}")
                if r.status >= 400 else None)
        await ctx.add_init_script(
            f"localStorage.setItem('token','{token}');"
            f"localStorage.setItem('user_id','{uid}');")

        async def shot(name):
            await page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
            print(f"   📸 {name}")

        print("\n== 1) 选课中心 ==")
        await page.goto(WEB + "/courses", wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(1200)
        await shot("20-courses")
        await layout_report(page, "/courses")

        print("\n== 2) 关卡页（第 1 关已通关） ==")
        await page.goto(WEB + "/play/" + COURSE, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(1500)
        btn = page.get_by_role("button", name="开始挑战")
        if await btn.count():
            await btn.first.click()
            await page.wait_for_timeout(600)
        await shot("21-levels")
        await layout_report(page, "/play")
        top = (await page.inner_text("body"))[:120].replace("\n", " | ")
        print("   顶部信息:", top)

        print("\n== 3) 进入第 2 关任务 2.1 ==")
        task = page.locator("button", has_text="2.1").first
        await task.click()
        await page.wait_for_timeout(1800)
        await shot("22-task")
        title = await page.locator(".qt-title").first.inner_text()
        stem = await page.locator(".qt-stem").first.inner_text()
        print(f"   题卡标题: {title}")
        print(f"   题干    : {stem[:60]}")
        print(f"   标题与题干是否重复: {'是 ❌' if title.strip() == stem.strip() else '否 ✅'}")
        await layout_report(page, "/play 题卡")

        print("\n== 4) 选一个选项 ==")
        opt = page.locator("button.qt-option").first
        await opt.click()
        await page.wait_for_timeout(500)
        cls = await opt.get_attribute("class")
        print(f"   点击后选项 class: {cls}")
        selected = "selected" in (cls or "") or "active" in (cls or "")
        print(f"   选中态是否可见: {'是 ✅' if selected else '未识别（可能是样式名不同）'}")
        await shot("23-option-selected")

        print("\n== 5) 提交本题 ==")
        sub = page.locator("button", has_text="提交本题").first
        disabled = await sub.is_disabled()
        print(f"   提交按钮 disabled={disabled}")
        if not disabled:
            await sub.click()
            await page.wait_for_timeout(3000)
            await shot("24-verdict")
            body = await page.inner_text("body")
            hit = [ln for ln in body.split("\n") if any(k in ln for k in ("得分", "正确", "答对", "答错", "分"))]
            print("   判分反馈:", " / ".join(hit[:5])[:200])
        else:
            print("   ⚠️ 选项点击后按钮仍禁用")

        print("\n== 6) 排行榜 ==")
        await page.goto(WEB + "/leaderboard", wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(2000)
        await shot("25-leaderboard")
        await layout_report(page, "/leaderboard")

        await browser.close()

    print("\n== 控制台错误 ==")
    for e in dict.fromkeys(errors):
        print("  ", e)
    print("== 失败请求 ==")
    for f in dict.fromkeys(failed):
        print("  ", f)
    if not errors and not failed:
        print("  （无）")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
