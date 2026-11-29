"""验证「错题 → 同类再练」链路：真点 UI，故意选错，看入口与弹窗。

用法: python tools/_check_practice.py
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/practice")
OUT.mkdir(parents=True, exist_ok=True)

import uuid

import httpx

from _auth_token import user_token

COURSE = "math-g1"
API = "http://127.0.0.1:8000/api/v1"


def fresh_student() -> tuple[int, str]:
    """注册一个全新学生并选课 —— 已答完的学生进来题是禁用态，测不了「做错」。"""
    u = f"pt_{uuid.uuid4().hex[:6]}"
    c = httpx.Client(timeout=60, trust_env=False)
    r = c.post(f"{API}/auth/register", json={"username": u, "password": "demo_123456", "name": "练习测试生"})
    j = r.json()
    if not j.get("success"):
        raise SystemExit(f"注册失败：{j}")
    uid, token = int(j["user_id"]), j["token"]
    r = c.post(f"{API}/enrollments/{COURSE}", json={"class_code": ""},
               headers={"Authorization": "Bearer " + token})
    print("新学生:", u, uid, "选课:", r.status_code)
    return uid, token


UID, TOKEN = fresh_student()

AUTH = f"""() => {{
    localStorage.clear();
    localStorage.setItem('token','{TOKEN}');
    localStorage.setItem('user_id','{UID}');
    localStorage.setItem('user_role','student');
    localStorage.setItem('dsh_course_id','{COURSE}');
    localStorage.setItem('dsh_theme','book');
}}"""


async def main() -> None:
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1500, "height": 1000}, reduced_motion="reduce")
        page = await ctx.new_page()
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(str(e)[:160]))
        page.on("console", lambda m: errs.append(f"console.error {m.text[:160]}")
                if m.type == "error" else None)

        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
        await page.evaluate(AUTH)
        await page.goto(WEB + f"/play/{COURSE}?task=1.1", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3500)

        # 关掉开场指引：页面上有三种 .pp-guide 弹窗（报告/通关/指引），按文案精确点
        for label in ("开始挑战", "继续闯关", "进入下一关", "知道了"):
            btn = page.get_by_role("button", name=label)
            if await btn.count():
                try:
                    await btn.first.click(timeout=2500)
                    await page.wait_for_timeout(600)
                except Exception:
                    pass
                break

        questions = page.locator(".stage-runner")
        print("题目数:", await questions.count())

        # 第 1 题选 A（正确答案是 B，故意选错）
        first = questions.first
        opts = first.locator(".qt-option")
        print("选项数:", await opts.count())
        await opts.nth(0).click()
        await page.wait_for_timeout(300)
        await first.locator(".qt-btn").first.click()
        await page.wait_for_timeout(2500)

        has_bar = await page.locator(".pp-practice").count()
        print("错题条出现:", has_bar)
        if has_bar:
            print("文案:", (await page.locator(".pp-practice-txt").inner_text()).replace("\n", " "))
            await page.screenshot(path=str(OUT / "1-wrong-bar.png"))
            await page.locator(".pp-practice-go").click()
            await page.wait_for_timeout(2500)
            print("弹窗打开:", await page.locator(".vp-card").count())
            print("弹窗题目:", (await page.locator(".vp-body").inner_text())[:80].replace("\n", " "))
            await page.screenshot(path=str(OUT / "2-practice-modal.png"))

            # 在弹窗里再答一次（随便选一个），看判分结果
            vopts = page.locator(".vp-body .qt-option")
            if await vopts.count():
                await vopts.nth(0).click()
                await page.wait_for_timeout(200)
                await page.locator(".vp-primary").click()
                await page.wait_for_timeout(2500)
                res = page.locator(".vp-result")
                print("练习判分:", (await res.inner_text()).replace("\n", " ") if await res.count() else "无")
                await page.screenshot(path=str(OUT / "3-practice-result.png"))

        print("JS 错误:", errs[:5])
        await b.close()
    print("out:", OUT)


asyncio.run(main())
