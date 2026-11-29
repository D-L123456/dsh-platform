"""验证：阶段里还有题没答时，不能出现「继续下一关」。

复现原问题：学生只答了一道小题、提交后，结算面板下方直接给了「继续下一关」，
导致整关形同虚设。

用法：python tools/verify_stage_gate.py
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

API = "http://127.0.0.1:8000/api/v1"
WEB = "http://localhost:5174"
COURSE = "math-g1"
OUT = Path("D:/DSH/.shots/run")
OUT.mkdir(parents=True, exist_ok=True)

FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}".rstrip())
    if not cond:
        FAILS.append(name)


async def signup():
    u = f"gate_{uuid.uuid4().hex[:6]}"
    pwd = "gate_123456"
    async with httpx.AsyncClient(timeout=40, trust_env=False) as c:
        await c.post(f"{API}/auth/register", json={"username": u, "password": pwd, "name": "关卡闸门测试"})
        j = (await c.post(f"{API}/auth/login", json={"username": u, "password": pwd})).json()
        h = {"Authorization": f"Bearer {j['token']}"}
        await c.post(f"{API}/enrollments/{COURSE}", json={"class_code": ""}, headers=h)
    return u, pwd


async def main() -> int:
    user, pwd = await signup()
    print(f"测试账号：{user}")

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        page = await (await b.new_context(viewport={"width": 1440, "height": 920})).new_page()

        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2000)
        await page.locator(".portal-side.student").hover()
        await page.wait_for_timeout(600)
        inputs = page.locator(".portal-side.student .login-input")
        await inputs.nth(0).fill(user)
        await inputs.nth(1).fill(pwd)
        await page.locator(".portal-side.student .login-btn").click()
        await page.wait_for_timeout(2600)

        await page.goto(f"{WEB}/play/{COURSE}", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(3000)
        for sel in (".pp-guide-go", ".pp-guide .pp-btn", ".pp-guide-close"):
            try:
                el = page.locator(sel)
                if await el.count():
                    await el.first.click(timeout=1500)
                    await page.wait_for_timeout(600)
                    break
            except Exception:
                continue

        total_items = await page.locator(".qt-option").count()
        print(f"页面上可见选项数：{total_items}")
        if total_items == 0:
            print("  [FAIL] 没有渲染出题目，无法验证")
            await b.close()
            return 1

        # 只答第一道题的第一个选项
        await page.locator(".qt-option").first.click()
        await page.wait_for_timeout(400)
        submit = page.locator(".qt-btn", has_text="提交本题")
        print(f"提交按钮数量：{await submit.count()}")
        await submit.first.click()
        await page.wait_for_timeout(2500)
        await page.screenshot(path=str(OUT / "40-after-one-submit.png"))

        # ---- 断言 ----
        next_btn = page.locator("button.pp-cta", has_text="继续下一关")
        next_visible = await next_btn.count() > 0 and await next_btn.first.is_visible()
        check("未通关时没有「继续下一关」", not next_visible,
              "" if not next_visible else "仍然出现了跳关按钮")

        result_title = ""
        if await page.locator(".pp-result-title").count():
            result_title = (await page.locator(".pp-result-title").first.inner_text()).strip()
        check("标题不是「本阶段已提交」", "本阶段已提交" not in result_title, f"实际：{result_title}")

        body = await page.inner_text("body")
        check("提示还剩多少题", "待作答" in body or "继续答题" in body)

        # 点"继续答题"应收起结算面板
        cont = page.locator("button.pp-cta", has_text="继续答题")
        if await cont.count():
            await cont.first.click()
            await page.wait_for_timeout(800)
            check("「继续答题」能收起结算面板", await page.locator(".pp-result").count() == 0)

        await page.screenshot(path=str(OUT / "41-after-continue.png"))
        await b.close()

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
