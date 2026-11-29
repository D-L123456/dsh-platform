"""造一个真实感的模拟班级：陈教授 × 兽医寄生虫学（c-xjp59n）。

为什么要写脚本而不是点界面：一个班 50 人要有"进度不一 + 能力有差异 + 成长时间线"，
手点不可能。这里直接写三张表，但**数值口径完全复用后端实现**：
  - 阶段分 = 该阶段各题得分 / 该阶段发布题数（未作答按 0）→ 与 _stage_scores_from 一致
  - 任务分 = 各阶段分平均（缺段按 0）      → engine.task_score
  - 星级   = 按分数比例 × 关卡满星          → engine.stars_for_score
  - 逐题证据 = stage_submissions 行本身     → engine.item_evidence / compute_mastery
所以学生端进度、能力雷达、班级学情、花名册看到的都是真算出来的分，不是写死的假数字。

用法：
  python tools/seed_class.py                  # 首次创建
  python tools/seed_class.py --reset          # 删掉本班（含 50 个学生）重造
  python tools/seed_class.py --count 30       # 想少一点人
"""
from __future__ import annotations

import argparse
import asyncio
import random
import secrets
import string
import sys
from datetime import datetime, timedelta

sys.path.insert(0, "backend")

from sqlalchemy import delete, select, text  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.base import Class, ClassMember, User  # noqa: E402
from app.models.learning import CourseEnrollment, StageSubmission, TaskCompletion  # noqa: E402
from app.services import learning as engine  # noqa: E402
from app.services.packs import get_store  # noqa: E402

COURSE = "c-xjp59n"
CLASS_NAME = "2024级动物医学1班"
TEACHER_NAME = "陈教授"
PASSWORD = "123456"

# 真实感中文姓名（50 人，男女混合，无生僻字）
NAMES = [
    "王梓涵", "李思远", "张若曦", "刘博文", "陈雨桐", "杨嘉怡", "赵子墨", "黄诗涵", "周天宇", "吴静怡",
    "徐浩然", "孙悦然", "马晓彤", "朱一鸣", "胡书瑶", "郭俊熙", "何佳宁", "高子涵", "林泽宇", "罗欣怡",
    "郑文博", "梁思琪", "谢雨泽", "宋佳音", "唐子航", "许若彤", "韩明轩", "冯语彤", "邓皓宇", "曹欣然",
    "彭浩宇", "曾诗琪", "苏睿泽", "田雨欣", "董子健", "潘思彤", "蔡锦程", "蒋雨晴", "余佳豪", "杜雨薇",
    "魏子昂", "程若楠", "卢晨曦", "丁思远", "沈嘉琪", "任子轩", "姚思雨", "傅明哲", "范芸溪", "石一诺",
]

# 题型"不会也能蒙对"的概率：主观题给部分分，客观题错了就是 0
GUESS = {
    "choice": 0.25, "multi_choice": 0.12, "judge": 0.5,
    "fill_blank": 0.05, "line_match": 0.1, "short_answer": 0.02,
}
PARTIAL_ON_WRONG = {"short_answer": (20, 60), "multi_choice": (0, 30), "line_match": (0, 30)}


def rand_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(6))


def task_dim(pack, task) -> str:
    """任务主要考察的能力维度：取它挂的第一个知识节点的根（ch-* → basis/…）。"""
    parent_of = {n.id: (n.parent or "") for n in pack.knowledge.nodes}
    for nid in getattr(task, "knowledge_nodes", []) or []:
        cur, seen = nid, set()
        while parent_of.get(cur) and cur not in seen:
            seen.add(cur)
            cur = parent_of[cur]
        if cur:
            return cur
    return ""


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--course", default=COURSE)
    ap.add_argument("--class-name", default=CLASS_NAME)
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--seed", type=int, default=20261110)
    args = ap.parse_args()

    random.seed(args.seed)
    pack = get_store().load(args.course)

    # 任务顺序（按关卡 → 任务）
    tasks = [t for lv in pack.levels for t in lv.tasks]
    stage_map = {}   # task_id -> [(stage_no, [items])]
    for t in tasks:
        rows = []
        for st in (pack.stages or {}).get(t.id, []) or []:
            live = [it for it in st.items if not it.hidden]
            if live:
                rows.append((st.stage, live))
        stage_map[t.id] = rows

    dims = [d.id for d in (pack.ability_dims or [])]
    if not dims:
        dims = [n.id for n in pack.knowledge.nodes if not n.parent][:6]

    async with AsyncSessionLocal() as db:
        teacher = (await db.execute(
            select(User).where(User.name == TEACHER_NAME, User.role == "teacher")
        )).scalars().first()
        if not teacher:
            teacher = User(username="chenprof", name=TEACHER_NAME, role="teacher",
                           password_hash=hash_password(PASSWORD), direction="兽医寄生虫学")
            db.add(teacher)
            await db.flush()

        cls = (await db.execute(
            select(Class).where(Class.teacher_id == teacher.id,
                                Class.course_id == args.course,
                                Class.name == args.class_name)
        )).scalars().first()

        if cls and not args.reset:
            print(f"班级已存在：id={cls.id} {cls.name}（如需重造加 --reset）")
            return 0

        if cls:
            stu_ids = [m.user_id for m in (await db.execute(
                select(ClassMember).where(ClassMember.class_id == cls.id)
            )).scalars().all()]
            if stu_ids:
                await db.execute(delete(StageSubmission).where(
                    StageSubmission.user_id.in_(stu_ids), StageSubmission.course_id == args.course))
                await db.execute(delete(TaskCompletion).where(
                    TaskCompletion.user_id.in_(stu_ids), TaskCompletion.course_id == args.course))
                await db.execute(delete(CourseEnrollment).where(
                    CourseEnrollment.user_id.in_(stu_ids), CourseEnrollment.course_id == args.course))
                await db.execute(delete(ClassMember).where(ClassMember.class_id == cls.id))
                # 只删本班成员（按 id 精确删），不要用 username 前缀匹配，避免误伤别的演示数据
                await db.execute(delete(User).where(User.id.in_(stu_ids), User.role == "student"))
            await db.execute(delete(Class).where(Class.id == cls.id))
            await db.commit()
            print(f"已清理旧班级 id={cls.id}")
            cls = None

        if not cls:
            code = rand_code()
            while (await db.execute(select(Class.id).where(Class.code == code))).scalar_one_or_none():
                code = rand_code()
            cls = Class(name=args.class_name, code=code, teacher_id=teacher.id, course_id=args.course)
            db.add(cls)
            await db.flush()

        # 课程归属老师（他是 owner，但补一条 teacher 选课，确保「我的课程」里一定有）
        own = (await db.execute(select(CourseEnrollment).where(
            CourseEnrollment.user_id == teacher.id, CourseEnrollment.course_id == args.course))).scalars().first()
        if not own:
            db.add(CourseEnrollment(user_id=teacher.id, course_id=args.course, role="teacher",
                                    active=True, source="teacher_add", class_id=cls.id))

        # ---------------- 50 个学生 ----------------
        students: list[tuple[User, float, dict]] = []
        now = datetime.utcnow()
        for i, name in enumerate(NAMES[:args.count]):
            username = f"2024{3001 + i}"          # 学号：20243001 起
            stu = (await db.execute(select(User).where(User.username == username))).scalars().first()
            if not stu:
                stu = User(username=username, name=name, role="student",
                           password_hash=hash_password(PASSWORD),
                           class_name=args.class_name, direction="动物医学")
                db.add(stu)
                await db.flush()
            else:
                stu.name, stu.class_name = name, args.class_name
            db.add(ClassMember(class_id=cls.id, user_id=stu.id))
            db.add(CourseEnrollment(user_id=stu.id, course_id=args.course, role="student",
                                    active=True, source="class_code", class_id=cls.id))
            # 个人水平：0.40 ~ 0.95，偏科（各维度 ±0.10）
            base = round(random.uniform(0.40, 0.95), 3)
            bias = {d: round(random.gauss(0, 0.10), 3) for d in dims}
            students.append((stu, base, bias))

        await db.flush()

        # 进度分档：4 人未开始 / 10 人起步 / 16 人中段 / 14 人后段 / 6 人全通
        plans: list[tuple[User, float, dict, int, bool]] = []
        for idx, (stu, base, bias) in enumerate(students):
            if idx < 4:
                done, allow_partial = 0, False     # 完全没开始：一道题都不答
            elif idx < 14:
                done, allow_partial = random.randint(1, 3), True
            elif idx < 30:
                done, allow_partial = random.randint(4, 6), True
            elif idx < 44:
                done, allow_partial = random.randint(7, 9), True
            else:
                done, allow_partial = len(tasks), False
            done = min(done, len(tasks))
            # 水平跟进度正相关（练得多分数也高），保留个体差异
            p = min(0.97, max(0.30, base * 0.55 + 0.28 + (done / max(1, len(tasks))) * 0.22))
            plans.append((stu, round(p, 3), bias, done, allow_partial))

        sub_rows: list[StageSubmission] = []
        comp_rows: list[TaskCompletion] = []
        per_student_done: dict[int, int] = {}

        for stu, p, bias, done, allow_partial in plans:
            start = now - timedelta(days=random.randint(20, 38), hours=random.randint(0, 9))
            cursor = start
            finished = 0
            for ti, task in enumerate(tasks):
                rows = stage_map.get(task.id) or []
                if not rows:
                    continue
                dim = task_dim(pack, task)
                p_task = min(0.98, max(0.05, p + bias.get(dim, 0) + random.gauss(0, 0.06)))
                cursor = cursor + timedelta(days=random.randint(1, 3), hours=random.randint(1, 8))

                full = ti < done                      # 已完成的任务：全部阶段全部题
                partial = allow_partial and ti == done and done < len(tasks)   # 正在做的任务：只到 stage 0 的一部分
                if not full and not partial:
                    continue

                task_rows: list[StageSubmission] = []
                last_ts = cursor
                for si, (stage_no, items) in enumerate(rows):
                    if partial and si > 0:
                        break
                    take = items
                    if partial:
                        take = items[: max(1, int(len(items) * random.uniform(0.5, 0.9)))]
                    for it in take:
                        g = GUESS.get(it.type, 0.1)
                        p_item = min(0.98, max(0.02, p_task * (1 - g) + g))
                        correct = random.random() < p_item
                        if correct:
                            score = 100
                        else:
                            lo, hi = PARTIAL_ON_WRONG.get(it.type, (0, 0))
                            score = random.randint(lo, hi) if hi else 0
                        attempts = 1
                        r = random.random()
                        if r > 0.97:
                            attempts = 3
                        elif r > 0.85:
                            attempts = 2
                        ts = last_ts
                        task_rows.append(StageSubmission(
                            user_id=stu.id, course_id=args.course, task_id=task.id,
                            stage=stage_no, item_id=it.id, item_type=it.type or "",
                            answer_payload={}, score=score, is_correct=correct, feedback="",
                            detail={}, attempt_count=attempts,
                            elapsed_ms=random.randint(25_000, 160_000),
                            created_at=ts, updated_at=ts,
                        ))
                if not task_rows:
                    continue
                last_ts = task_rows[-1].updated_at
                sub_rows.extend(task_rows)

                # 只有"整任务每段的题都答过"才算完成（与后端 all_stages_done 同口径）
                answered = {(r.stage, r.item_id) for r in task_rows}
                need = {(st, it.id) for st, items in rows for it in items}
                if full and need <= answered:
                    finished += 1
                    stage_scores = {}
                    for st, items in rows:
                        got = [r.score for r in task_rows if r.stage == st]
                        stage_scores[st] = int(round(sum(got) / max(1, len(items))))
                    t_score = engine.task_score(stage_scores, [st for st, _ in rows])
                    lv = pack.level_of(task.id)
                    max_stars = lv.stars if lv else 1
                    comp_rows.append(TaskCompletion(
                        user_id=stu.id, course_id=args.course, task_id=task.id,
                        score=t_score, stars=engine.stars_for_score(t_score, max_stars),
                        attempts=random.randint(1, 2),
                        time_spent=random.randint(900, 2400),
                        completed_at=last_ts,
                    ))
            per_student_done[stu.id] = finished

        for i in range(0, len(sub_rows), 500):
            db.add_all(sub_rows[i:i + 500])
            await db.flush()
        db.add_all(comp_rows)
        await db.commit()

        # ---------------- 汇总 ----------------
        dist = {}
        for _, _, _, done, _allow in plans:
            key = "未开始" if done == 0 else "1-3 任务" if done <= 3 else "4-6 任务" if done <= 6 else "7-9 任务" if done < len(tasks) else "全部完成"
            dist[key] = dist.get(key, 0) + 1
        print(f"班级：{cls.name}（id={cls.id}，班级码 {cls.code}）")
        print(f"老师：{teacher.name}（id={teacher.id}，登录名 {teacher.username}）")
        print(f"学生：{len(plans)} 人 · 作答 {len(sub_rows)} 行 · 完成记录 {len(comp_rows)} 行")
        print("进度分布：" + " / ".join(f"{k} {v} 人" for k, v in dist.items()))
        print("示例账号：20243001 / 123456（学号即账号）")
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
