"""动作肉鸽真实链路探针：在浏览器里跑完一局 + 断言「纯练习不入账」。

用法::

    python tools/rogue_action_probe.py [course_id]     # 默认 asa

游戏一局约 3 分钟真实时间；探针注入可加速的 rAF（每帧 16ms、setTimeout(0) 推进），
并自动处理升级 / 知识之门弹窗 + 用 WASD 持续走位，几十秒内跑完整局。
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

ROOT = Path("D:/DSH")
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "backend"))
from _auth_token import teacher_token  # noqa: E402

WEB = "http://localhost:5174"
API = "http://127.0.0.1:8000/api/v1"
CID = sys.argv[1] if len(sys.argv) > 1 else "asa"
OUT = ROOT / ".shots" / "rogue-action"
OUT.mkdir(parents=True, exist_ok=True)
TOKEN = teacher_token(24)
AUTH = f"""() => {{
  localStorage.clear();
  localStorage.setItem('token','{TOKEN}');
  localStorage.setItem('user_id','24');
  localStorage.setItem('user_role','teacher');
  localStorage.setItem('dsh_course_id','{CID}');
  for (const k of ['teacher','studio','capability','courses','play']) {{
    localStorage.setItem('dsh_guide_v2_teacher_'+k,'done');
    localStorage.setItem('dsh_guide_v2_student_'+k,'done');
  }}
}}"""

FAST_RAF = """
window.__ff = false;
window.__ft = performance.now();
const __raf = window.requestAnimationFrame.bind(window);
window.requestAnimationFrame = (cb) => {
  if (window.__ff) {
    window.__ft += 20;
    return setTimeout(() => cb(window.__ft), 0);
  }
  return __raf(cb);
};
window.__startFF = () => { window.__ft = performance.now(); window.__ff = true; };
window.__stopFF = () => { window.__ff = false; };
"""

AUTOPILOT = """
window.__autoPilot = setInterval(() => {
  const el = document.querySelector('.rogue-app');
  const ss = el && el.__vueParentComponent && el.__vueParentComponent.setupState;
  const g = ss && ss.game;
  const keys = ss && ss.keys;
  if (!g || !keys || g.phase !== 'playing') return;
  const p = g.player;
  let near = null, nd = 1e9;
  for (const e of g.enemies) {
    const d = Math.hypot(e.x - p.x, e.y - p.y);
    if (d < nd) { nd = d; near = e; }
  }
  keys.clear();
  if (!near) return;
  let ax = p.x - near.x, ay = p.y - near.y;
  const al = Math.hypot(ax, ay) || 1;
  ax /= al; ay /= al;
  let vx = ax - ay * 0.55, vy = ay + ax * 0.55;
  if (p.x < 100) vx += 1;
  if (p.x > 800) vx -= 1;
  if (p.y < 100) vy += 1;
  if (p.y > 460) vy -= 1;
  if (vx > 0.2) keys.add('d');
  if (vx < -0.2) keys.add('a');
  if (vy > 0.2) keys.add('s');
  if (vy < -0.2) keys.add('w');
}, 40);
"""


async def db_submission_count() -> int:
    import asyncpg
    from app.core.config import settings

    conn = await asyncpg.connect(
        settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    )
    try:
        return await conn.fetchval(
            "select count(*) from stage_submissions where course_id = $1", CID
        )
    finally:
        await conn.close()


def answer_map(manifest: dict):
    out = {}
    for _tid, stages in (manifest.get("stages") or {}).items():
        for st in stages:
            for it in st.get("items") or []:
                p = it.get("payload") or {}
                stem = str(p.get("stem") or "").strip()
                if not stem:
                    continue
                t = it.get("type")
                if t == "choice":
                    out[stem] = (t, p.get("answer"))
                elif t == "judge":
                    out[stem] = (t, bool(p.get("answer")))
                elif t == "multi_choice":
                    out[stem] = (t, p.get("answers") or [])
    return out


async def main() -> None:
    h = {"Authorization": f"Bearer {TOKEN}"}
    client = httpx.Client(timeout=30, headers=h)
    before_subs = await db_submission_count()
    ab_before = client.get(f"{API}/submit/{CID}/abilities").json().get("dims")
    manifest = client.get(f"{API}/courses/{CID}/manifest").json()
    amap = answer_map(manifest)
    checks: list[tuple[str, bool]] = []
    errs: list[str] = []

    def check(name, cond, extra=""):
        checks.append((name, bool(cond)))
        print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}", flush=True)

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        ctx = await b.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        await ctx.add_init_script(FAST_RAF)
        page = await ctx.new_page()
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        page.on("console", lambda m: errs.append(m.text[:200]) if m.type == "error" else None)

        await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
        await page.evaluate(AUTH)
        await page.goto(WEB + f"/rogue/{CID}", wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_timeout(2200)

        check("游戏页加载", await page.locator(".rg-stage canvas").count() > 0)
        check("标题页出现", await page.locator(".rg-title").count() > 0)
        await page.screenshot(path=str(OUT / "01-title.png"))
        await page.locator(".rg-title .rg-big").click()
        await page.wait_for_timeout(300)
        check("开始后 HUD 出现", await page.locator(".rg-hud").count() > 0)

        # 自动驾驶：读取组件内部状态，远离最近敌人并绕圈走位
        await page.evaluate(AUTOPILOT)
        await page.evaluate("window.__startFF()")

        levelups = quizzes = 0
        saw_combat = False
        for step_i in range(700):
            if await page.locator(".rg-result").count():
                break
            if await page.locator(".rg-upgrade").count():
                levelups += 1
                await page.locator(".rg-upgrade").first.click()
                await page.wait_for_timeout(30)
                continue
            if await page.locator(".rg-quiz .rq-opt").count():
                quizzes += 1
                stem = (await page.locator(".rq-stem").inner_text()).strip()
                t, ans = amap.get(stem, (None, None))
                opts = page.locator(".rg-quiz .rq-opt")
                if t == "choice" and isinstance(ans, int):
                    await opts.nth(ans).click()
                elif t == "judge":
                    await opts.nth(0 if ans else 1).click()
                elif t == "multi_choice" and isinstance(ans, list):
                    for i in ans:
                        await opts.nth(i).click()
                else:
                    await opts.first.click()
                await page.locator(".rg-quiz .rq-submit").click()
                await page.wait_for_timeout(60)
                continue
            if step_i == 30:
                await page.screenshot(path=str(OUT / "02-combat.png"))
            await page.wait_for_timeout(110)

        await page.evaluate("clearInterval(window.__autoPilot); window.__stopFF()")

        has_result = await page.locator(".rg-result").count() > 0
        check("跑到结算页", has_result, f"升级 {levelups} 次 / 知识之门 {quizzes} 次")
        check("升级三选一触达", levelups > 0, f"{levelups} 次")
        check("知识之门触达", quizzes > 0, f"{quizzes} 次")
        check("一局最多 4 次知识题", quizzes <= 4, f"{quizzes} 次")
        if has_result:
            check("结算有回闯关深链", await page.locator(".rg-result-acts .rg-primary").count() > 0)
            check("结算标注纯练习", "纯练习" in (await page.locator(".rg-result-note").inner_text()))
            await page.screenshot(path=str(OUT / "03-result.png"))
        check("无 JS 报错", not errs, str(errs[:3]))
        await b.close()
    client.close()

    after_subs = await db_submission_count()
    check("练习零入账（stage_submissions 未增加）", after_subs == before_subs,
          f"{before_subs} -> {after_subs}")
    ab_after = httpx.get(f"{API}/submit/{CID}/abilities", headers=h, timeout=30).json().get("dims")
    check("能力值只读（前后一致）", ab_before == ab_after)

    bad = [n for n, ok in checks if not ok]
    print("ROGUE_ACTION_PROBE_OK" if not bad else "ROGUE_ACTION_PROBE_FAIL: " + ", ".join(bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    asyncio.run(main())
