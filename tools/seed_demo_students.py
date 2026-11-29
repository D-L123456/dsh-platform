"""为每门课程批量生成演示学生（不同进度），并导出一份账号清单。

做法：
- **注册 / 选课走 API** —— 密码必须经 bcrypt，直写库会造出登不进去的账号。
- **作答与任务完成直写库** —— 要走判分接口的话，每道题都得构造合法答案，
  `sql_exec` / `code_run` 这类题型格式不对会直接 422，几百个学生根本跑不完。
  演示数据只需要"某人在某题上得了多少分"，直写即可，能力向量与学情都能正常算。

进度分 5 档：0% / 25% / 50% / 75% / 100%，每档人数均分。

用法::

    python tools/seed_demo_students.py                # 默认每课 60 人
    python tools/seed_demo_students.py 80             # 每课 80 人
    python tools/seed_demo_students.py 60 --clean     # 先清理旧的 demo_ 账号
"""
from __future__ import annotations

import asyncio
import random
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import asyncpg
import httpx
import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

API = "http://127.0.0.1:8000/api/v1"
DSN = "postgresql://postgres:postgres@localhost:5432/opengauss_training"
PASSWORD = "demo_123456"
OUT_XLSX = ROOT / "演示学生账号-2026-10-24.xlsx"

#: (课程 id, 课程名, 用户名短码)
COURSES = [
    ("asa", "数据结构", "asa"),
    ("database", "数据库原理与应用", "db"),
    ("discrete-math", "离散数学", "dm"),
    ("math-g1", "高一数学（必修一）", "mg1"),
    ("math", "小学数学", "mth"),
    ("shuxue", "高中数学", "shx"),
    ("suanfa", "算法设计与分析", "sf"),
]

TIERS = [0.0, 0.25, 0.5, 0.75, 1.0]

SURNAMES = "王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾萧田董潘袁蔡蒋余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤"
GIVEN = ["子涵", "浩然", "雨欣", "思远", "嘉怡", "晨曦", "若彤", "俊杰", "欣怡", "天佑",
         "梦琪", "宇航", "诗涵", "博文", "佳琪", "志强", "婉清", "皓轩", "雅静", "沐辰",
         "可欣", "锦程", "书瑶", "泽宇", "语桐", "文昊", "静怡", "梓萱", "一鸣", "悦然"]


def random_name() -> str:
    return random.choice(SURNAMES) + random.choice(GIVEN)


def load_course_structure(course_id: str):
    """返回 [(task_id, stage, [ (item_id, item_type) ... ])]，只取非草稿题。"""
    d = yaml.safe_load((ROOT / "packs" / f"{course_id}.yaml").read_text(encoding="utf-8"))
    stages = d.get("stages") or {}
    out = []
    for lv in d.get("levels") or []:
        for task in lv.get("tasks") or []:
            tid = task["id"]
            for st in stages.get(tid) or []:
                items = [(it["id"], it.get("type", "")) for it in (st.get("items") or [])
                         if not it.get("draft") and not it.get("deleted")]
                if items:
                    out.append((tid, int(st.get("stage", 0)), items))
    return out


async def register_and_enroll(client: httpx.AsyncClient, username: str, name: str, course_id: str,
                              sem: asyncio.Semaphore) -> tuple[int, bool]:
    async with sem:
        try:
            r = await client.post(f"{API}/auth/register",
                                  json={"username": username, "password": PASSWORD, "name": name})
            if r.status_code != 200 or not r.json().get("success"):
                return 0, False
            uid = int(r.json()["user_id"])
            token = r.json()["token"]
            h = {"Authorization": f"Bearer {token}"}
            r2 = await client.post(f"{API}/enrollments/{course_id}", json={"class_code": ""}, headers=h)
            return uid, r2.status_code == 200
        except Exception:
            return 0, False


async def main() -> int:
    per_course = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 60
    clean = "--clean" in sys.argv

    conn = await asyncpg.connect(DSN)
    if clean:
        n = await conn.fetchval("select count(*) from users where username like 'demo\\_%'")
        if n:
            await conn.execute("delete from users where username like 'demo\\_%'")
            print(f"已清理旧的 demo_ 账号 {n} 个（级联删除其选课与作答）")

    plan = []          # 待生成的学生
    structures = {}    # course_id -> 结构
    print("课程任务结构：")
    for cid, cname, short in COURSES:
        st = load_course_structure(cid)
        structures[cid] = st
        tasks = len({t for t, _s, _i in st})
        print(f"  {cname:<18} 任务 {tasks:>2} · 阶段 {len(st):>2} · "
              f"题目 {sum(len(i) for _t, _s, i in st):>3}")
        tier_counts = [per_course // len(TIERS)] * len(TIERS)
        for i in range(per_course - sum(tier_counts)):
            tier_counts[i] += 1
        seq = 0
        for tier, cnt in zip(TIERS, tier_counts):
            for _ in range(cnt):
                seq += 1
                plan.append({
                    "course_id": cid, "course_name": cname,
                    "username": f"demo_{short}_{seq:03d}",
                    "name": random_name(), "tier": tier,
                })

    print(f"\n计划生成 {len(plan)} 名学生（每课 {per_course} 人，5 档进度）")

    # ---------- 1) 注册 + 选课 ----------
    sem = asyncio.Semaphore(20)
    ok = 0
    async with httpx.AsyncClient(timeout=90, trust_env=False) as c:
        async def one(s):
            nonlocal ok
            uid, enrolled = await register_and_enroll(c, s["username"], s["name"], s["course_id"], sem)
            s["user_id"] = uid
            s["enrolled"] = enrolled
            if uid and enrolled:
                ok += 1

        t0 = asyncio.get_event_loop().time()
        await asyncio.gather(*[one(s) for s in plan])
        print(f"注册并选课成功 {ok}/{len(plan)}，耗时 {asyncio.get_event_loop().time()-t0:.1f}s")

    plan = [s for s in plan if s.get("user_id") and s.get("enrolled")]

    # ---------- 2) 直写作答与任务完成 ----------
    subs_rows, comp_rows = [], []
    now = datetime.utcnow()
    for s in plan:
        st = structures[s["course_id"]]
        task_ids = []
        for t, _st, _it in st:
            if t not in task_ids:
                task_ids.append(t)
        done_n = round(len(task_ids) * s["tier"])
        done_tasks = set(task_ids[:done_n])
        acc = random.uniform(0.62, 1.0)          # 该生的基础正确率
        s["accuracy"] = acc

        task_scores = {}
        for tid, stage_no, items in st:
            if tid not in done_tasks:
                continue
            for item_id, item_type in items:
                good = random.random() < acc
                score = 100 if good else random.choice([0, 0, 20, 40])
                subs_rows.append((
                    s["user_id"], s["course_id"], tid, stage_no, item_id, item_type,
                    '{"value": "<demo>"}', score, good,
                    "演示数据", None, 1, random.randint(8000, 120000),
                    now - timedelta(days=random.randint(0, 29), minutes=random.randint(0, 1440)),
                ))
                task_scores.setdefault(tid, []).append(score)

        s["done_tasks"] = len(done_tasks)
        for tid, scores in task_scores.items():
            avg = round(sum(scores) / len(scores))
            comp_rows.append((s["user_id"], s["course_id"], tid, avg,
                              max(1, round(avg / 25)), 1, random.randint(120, 1800),
                              now - timedelta(days=random.randint(0, 28))))

    print(f"写入作答记录 {len(subs_rows)} 行、任务完成 {len(comp_rows)} 行…")
    async with conn.transaction():
        if subs_rows:
            await conn.executemany(
                """insert into stage_submissions
                   (user_id, course_id, task_id, stage, item_id, item_type, answer_payload,
                    score, is_correct, feedback, detail, attempt_count, elapsed_ms, created_at)
                   values ($1,$2,$3,$4,$5,$6,$7::json,$8,$9,$10,$11,$12,$13,$14)
                   on conflict (user_id, course_id, task_id, stage, item_id) do update
                     set score = excluded.score, is_correct = excluded.is_correct""",
                subs_rows)
        if comp_rows:
            await conn.executemany(
                """insert into task_completions
                   (user_id, course_id, task_id, score, stars, attempts, time_spent, completed_at)
                   values ($1,$2,$3,$4,$5,$6,$7,$8)
                   on conflict (user_id, course_id, task_id) do update
                     set score = excluded.score, stars = excluded.stars""",
                comp_rows)

    # ---------- 3) 汇总 ----------
    for s in plan:
        st = structures[s["course_id"]]
        s["total_tasks"] = len({t for t, _a, _b in st})
        s["progress_pct"] = round(s["done_tasks"] / s["total_tasks"] * 100, 1) if s["total_tasks"] else 0

    # ---------- 4) 导出 Excel ----------
    wb = Workbook()
    thin = Side(style="thin", color="D8E3E8")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill("solid", fgColor="0E7490")
    head_font = Font(color="FFFFFF", bold=True, size=11)

    ws = wb.active
    ws.title = "全部学生"
    headers = ["序号", "课程", "用户名", "密码", "姓名", "进度", "已完成任务", "任务总数", "正确率"]
    ws.append(headers)
    for i, s in enumerate(sorted(plan, key=lambda x: (x["course_id"], x["username"])), 1):
        ws.append([i, s["course_name"], s["username"], PASSWORD, s["name"],
                   f"{s['progress_pct']}%", s["done_tasks"], s["total_tasks"],
                   f"{s['accuracy']*100:.0f}%"])

    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = head_fill
        cell.font = head_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    widths = [6, 20, 18, 14, 10, 9, 11, 10, 9]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for cell in row:
            cell.border = border
            if cell.column in (1, 6, 7, 8, 9):
                cell.alignment = Alignment(horizontal="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"

    # 按课程汇总
    ws2 = wb.create_sheet("按课程汇总")
    ws2.append(["课程", "学生数", "平均进度", "满进度人数", "平均正确率"])
    for cid, cname, _short in COURSES:
        grp = [s for s in plan if s["course_id"] == cid]
        if not grp:
            continue
        ws2.append([
            cname, len(grp),
            f"{sum(s['progress_pct'] for s in grp)/len(grp):.1f}%",
            sum(1 for s in grp if s["progress_pct"] >= 99),
            f"{sum(s['accuracy'] for s in grp)/len(grp)*100:.0f}%",
        ])
    for c in range(1, 6):
        cell = ws2.cell(row=1, column=c)
        cell.fill = head_fill
        cell.font = head_font
        cell.alignment = Alignment(horizontal="center")
    for i, w in enumerate([22, 10, 12, 13, 12], 1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    # 说明页
    ws3 = wb.create_sheet("使用说明")
    notes = [
        ["演示学生账号清单", ""],
        ["", ""],
        ["生成时间", datetime.now().strftime("%Y-%m-%d %H:%M")],
        ["学生总数", len(plan)],
        ["课程数", len(COURSES)],
        ["", ""],
        ["统一密码", PASSWORD],
        ["用户名规则", "demo_<课程短码>_<序号>，例如 demo_asa_001"],
        ["", ""],
        ["进度档位", "每门课的学生按 0% / 25% / 50% / 75% / 100% 五档均匀分布"],
        ["作答数据", "按各生基础正确率（62%~100%）随机生成对错，任务完成分取该任务各题均分"],
        ["", ""],
        ["登录方式", "打开门户首页 → 学生端 → 输入上表的用户名与统一密码"],
        ["注意", "这些是演示数据，作答内容为占位符；如需真实作答请用课堂账号"],
    ]
    for r in notes:
        ws3.append(r)
    ws3["A1"].font = Font(bold=True, size=14, color="0E7490")
    ws3.column_dimensions["A"].width = 16
    ws3.column_dimensions["B"].width = 72

    wb.save(OUT_XLSX)
    print(f"\n已导出：{OUT_XLSX}")
    print(f"  学生 {len(plan)} 人 · 作答 {len(subs_rows)} 条 · 任务完成 {len(comp_rows)} 条")

    await conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
