"""量学情看板各卡片的实际高度，定位留白（红框）。"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

WEB = "http://localhost:5174"
OUT = Path("D:/DSH/.shots/stats")
OUT.mkdir(parents=True, exist_ok=True)
COURSE = "discrete-math"

from _auth_token import teacher_token

TOKEN = teacher_token()

AUTH = f"""() => {{
    localStorage.clear();
    localStorage.setItem('token','{TOKEN}');
    localStorage.setItem('user_id','24');
    localStorage.setItem('user_role','teacher');
    localStorage.setItem('dsh_course_id','{COURSE}');
}}"""

MEASURE = """() => {
    const grid = document.querySelector('.db-grid');
    const g = grid.getBoundingClientRect();
    const cards = [...document.querySelectorAll('.db-card')].map(c => {
        const r = c.getBoundingClientRect();
        const t = c.querySelector('.db-card-title');
        return {
            title: t ? t.textContent.trim().slice(0, 8) : '?',
            top: Math.round(r.top - g.top),
            h: Math.round(r.height),
            alignSelf: getComputedStyle(c).alignSelf,
        };
    });
    const rows = [...new Set(cards.map(c => c.top))].sort((a, b) => a - b);
    return {
        gridH: Math.round(g.height), gridScrollH: grid.scrollHeight,
        inner: Math.round(g.height - 28), cards, rows,
        gaps: rows.map((t, i) => i ? t - (rows[i - 1] + Math.max(...cards.filter(c => c.top === rows[i - 1]).map(c => c.h))) : 0),
    };
}"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        for w, h, tag in [(1500, 920, "1500"), (1100, 620, "1100")]:
            ctx = await b.new_context(viewport={"width": w, "height": h}, reduced_motion="reduce")
            page = await ctx.new_page()
            await page.goto(WEB + "/", wait_until="domcontentloaded", timeout=45000)
            await page.evaluate(AUTH)
            await page.goto(WEB + f"/studio/{COURSE}/stats", wait_until="domcontentloaded", timeout=45000)
            await page.wait_for_timeout(3200)
            data = await page.evaluate(MEASURE)
            print(f"\n=== viewport {w}x{h} ===")
            print("gridH", data["gridH"], "scrollH", data["gridScrollH"])
            for c in data["cards"]:
                print(f"  top={c['top']:4d} h={c['h']:4d} self={c['alignSelf']:8s} {c['title']}")
            await page.screenshot(path=str(OUT / f"measure-{tag}.png"), full_page=True)
            await ctx.close()
        await b.close()


asyncio.run(main())
