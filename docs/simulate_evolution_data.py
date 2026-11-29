# -*- coding: utf-8 -*-
"""自进化演示数据填充脚本：
1) 建 24 个模拟学生（sim-stu-*），对 database + c-xjp59n 两门课的全部实题
   按可控分布生成作答记录（too_easy/too_hard/healthy 三带），撑起题目适应度统计；
2) 填充 4 类精英档案（swarm_elites，sid=sim-elite-*），每类 15 条真实风格策略。
全部数据带 sim- 前缀标记；删除虚拟学生（CASCADE 作答）+ sim-elite-* 档案即完全清理。
幂等：重复运行先清后造。"""
import asyncio
import random
from datetime import datetime, timedelta

from sqlalchemy import select, delete
from app.core.database import AsyncSessionLocal
from app.models.base import User
from app.models.learning import StageSubmission
from app.models.swarm import SwarmElite
from app.services.packs import get_store

random.seed(42)
COURSES = ["database", "c-xjp59n"]
SIM_USERS = 24
ELITE_PER_CAT = 15


def roll_band():
    r = random.random()
    if r < 0.20:
        return "too_easy", random.uniform(0.92, 1.0)
    if r < 0.35:
        return "too_hard", random.uniform(0.10, 0.28)
    return "healthy", random.uniform(0.35, 0.88)


ELITE = {
    "position": [
        ("数据库开发工程师", ["先联网核对目标岗位的硬性技能清单，再逐条对标学生能力分", "行动清单按「差距→对应关卡」映射，不写空泛建议"]),
        ("DBA 运维工程师", ["岗位情报检索限定近两年招聘口径，标注来源链接", "把备份恢复、权限管理拆成可执行的任务包建议"]),
        ("数据库安全工程师", ["安全岗位先对齐等保与审计要求，再谈技术栈", "给出可核对的证书与实战双路径"]),
    ],
    "contest": [
        ("数据库设计大赛", ["赛题训练先真题后模拟，每题标注考点与来源", "用评审量规逐项打分，弱项给针对性练习"]),
        ("大数据技术大赛", ["从赛事官方大纲反推任务包结构", "把性能优化考点拆成闯关阶段"]),
    ],
    "certificate": [
        ("数据库初级认证", ["以考纲章节为骨架排任务包，逐章对标通过率", "高频考点优先，带历年真题来源"]),
        ("云数据库工程师认证", ["理论题与实操题混合排布，模拟真实考试", "按认证等级分层推荐任务"]),
    ],
    "research": [
        ("数据库迁移工具研究", ["文献探查从综述入手，逐篇带来源链接", "研究路径按「综述→对比实验→选题」三步给"]),
        ("向量检索优化研究", ["强调研究方法入门而非直接给结论", "每条建议标注可查证的公开来源"]),
    ],
}


async def ensure_students(db):
    ids = []
    for i in range(1, SIM_USERS + 1):
        uname = f"sim-stu-{i}"
        row = (await db.execute(select(User).where(User.username == uname))).scalar_one_or_none()
        if row is None:
            row = User(username=uname, name=f"模拟学生{i:02d}", role="student")
            db.add(row)
            await db.flush()
        ids.append(row.id)
    await db.commit()
    return ids


async def fill_submissions(db, course_id):
    pack = get_store().load(course_id)
    stats = {"too_easy": 0, "too_hard": 0, "healthy": 0, "untested": 0, "rows": 0}
    now = datetime.utcnow()
    for task_id, stages in pack.stages.items():
        for st in stages:
            for it in st.items:
                if it.hidden:
                    continue
                # 幂等：已有真实作答的题跳过，不覆盖
                exists = (await db.execute(
                    select(StageSubmission.id).where(
                        StageSubmission.course_id == course_id,
                        StageSubmission.task_id == task_id,
                        StageSubmission.stage == st.stage,
                        StageSubmission.item_id == it.id,
                    ).limit(1)
                )).scalar_one_or_none()
                if exists is not None:
                    stats["untested"] += 0
                    continue
                band, acc = roll_band()
                attempts = random.randint(5, SIM_USERS)
                # 按目标正确率选答对的学生（hash 打散更自然）
                k = max(0, min(attempts, round(attempts * acc)))
                students = random.sample(range(SIM_USERS), attempts)
                correct_set = set(students[:k])
                for n, sid_idx in enumerate(students):
                    correct = sid_idx in correct_set
                    db.add(StageSubmission(
                        user_id=ids_[sid_idx], course_id=course_id, task_id=task_id,
                        stage=st.stage, item_id=it.id, item_type=it.type or "",
                        answer_payload={}, score=100 if correct else 0,
                        is_correct=correct, feedback="", detail={},
                        attempt_count=1,
                        elapsed_ms=random.randint(20_000, 180_000),
                        created_at=now - timedelta(days=random.randint(0, 13), hours=random.randint(0, 23)),
                    ))
                stats["rows"] += attempts
                stats[band] = stats.get(band, 0) + 1
    await db.commit()
    return stats


async def fill_elite(db):
    await db.execute(delete(SwarmElite).where(SwarmElite.sid.like("sim-elite-%")))
    n = 0
    for cat, items in ELITE.items():
        for i in range(ELITE_PER_CAT):
            base = items[i % len(items)]
            target, hl = base[0] + ("" if i < len(items) else f"·方向{i + 1}"), base[1]
            pool = list(hl) + ["先给可核对的来源，再给结论", "把目标拆成带门槛的阶段性任务", "建议基于平台真实学情，不编造行业数据"]
            random.shuffle(pool)
            db.add(SwarmElite(
                sid=f"sim-elite-{cat}-{i + 1}", course_id="database", category=cat,
                target=target[:120], score=random.randint(62, 95),
                highlights=[s[:80] for s in pool[:3]],
            ))
            n += 1
    await db.commit()
    return n


async def main():
    async with AsyncSessionLocal() as db:
        global ids_
        ids_ = await ensure_students(db)
        print(f"模拟学生：{len(ids_)} 人 (sim-stu-1..{SIM_USERS})")
        for c in COURSES:
            s = await fill_submissions(db, c)
            print(f"{c}: too_easy={s['too_easy']} too_hard={s['too_hard']} healthy={s['healthy']} 作答行={s['rows']}")
        n = await fill_elite(db)
        print(f"精英档案：{n} 条（4 类目标 × 15）")
    print("完成。清理方式：DELETE users WHERE username LIKE 'sim-stu-%'（CASCADE 连带作答）；DELETE swarm_elites WHERE sid LIKE 'sim-elite-%'")

asyncio.run(main())