"""给指定课程造真实感学生（可重复执行，幂等）。

用法：
    python tools/make_course_students.py <course_id> [人数]

按三档分布：优秀 27% / 中等 46% / 落后 27%，姓名从内置池随机取（不重名）。
"""
import asyncio
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path('D:/DSH/backend')))

import yaml
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.base import User
from app.models.learning import CourseEnrollment, StageSubmission, TaskCompletion

PASSWORD = 'demo_123456'

SURNAME = '赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜'
GIVEN = [
    '嘉禾', '书瑶', '子墨', '雨桐', '思远', '亦航', '若彤', '启铭', '嘉懿', '诗涵',
    '文轩', '可欣', '子豪', '婧怡', '天佑', '婉清', '知远', '雨萌', '承宇', '楚瑶',
    '皓然', '语乔', '宇航', '若曦', '泽民', '雪松', '嘉宁', '书言', '亦凡', '思齐',
    '明轩', '静怡', '梓涵', '博文', '欣怡', '睿泽', '佳琪', '언', '辰逸', '雨欣',
    '志强', '雅静', '沐辰', '安然', '思源', '一诺', '清和', '怀瑾', '景行', '书宁',
]
GIVEN = [g for g in GIVEN if all('\u4e00' <= c <= '\u9fff' for c in g)]


def gen_names(n: int) -> list[str]:
    pool = []
    seen = set()
    rnd = random.Random(20261026 + n)
    while len(pool) < n:
        nm = rnd.choice(SURNAME) + rnd.choice(GIVEN)
        if nm not in seen:
            seen.add(nm)
            pool.append(nm)
    return pool


async def main():
    cid = sys.argv[1] if len(sys.argv) > 1 else 'math-g1'
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    pack_path = Path('D:/DSH/packs') / f'{cid}.yaml'
    pack = yaml.safe_load(pack_path.read_text(encoding='utf-8'))
    tasks = [t['id'] for lv in pack['levels'] for t in lv['tasks']]
    stages = pack['stages']

    rnd = random.Random(20261026)
    names = gen_names(count)
    plan = []
    for i, name in enumerate(names):
        ratio = i / max(1, count)
        if ratio < 0.27:
            done = rnd.randint(max(1, len(tasks) - 3), len(tasks))
            lo, hi = 85, 98
        elif ratio < 0.73:
            done = rnd.randint(max(1, int(len(tasks) * 0.4)), max(2, int(len(tasks) * 0.75)))
            lo, hi = 70, 88
        else:
            done = rnd.randint(1, max(1, int(len(tasks) * 0.25)))
            lo, hi = 55, 75
        plan.append((name, done, lo, hi))

    async with AsyncSessionLocal() as db:
        created = 0
        for idx, (name, done, lo, hi) in enumerate(plan, start=1):
            username = f'{cid.replace("-", "_")}_s{idx:02d}'
            user = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
            if user is None:
                user = User(
                    username=username, name=name,
                    password_hash=hash_password(PASSWORD),
                    class_name='2026 级 1 班', direction='', role='student',
                )
                db.add(user)
                await db.flush()
                created += 1

            enr = (await db.execute(
                select(CourseEnrollment).where(
                    CourseEnrollment.user_id == user.id, CourseEnrollment.course_id == cid
                )
            )).scalar_one_or_none()
            if enr is None:
                db.add(CourseEnrollment(user_id=user.id, course_id=cid, role='student', active=True))

            avg = rnd.randint(lo, hi)
            for tid in tasks[:done]:
                score = max(40, min(100, avg + rnd.randint(-8, 8)))
                tc = (await db.execute(
                    select(TaskCompletion).where(
                        TaskCompletion.user_id == user.id,
                        TaskCompletion.course_id == cid,
                        TaskCompletion.task_id == tid,
                    )
                )).scalar_one_or_none()
                if tc is None:
                    db.add(TaskCompletion(
                        user_id=user.id, course_id=cid, task_id=tid, score=score,
                        stars=3 if score >= 85 else (2 if score >= 70 else 1),
                        attempts=rnd.randint(1, 3), time_spent=rnd.randint(300, 1500),
                    ))
                for st in stages.get(tid, []):
                    for item in st.get('items', []):
                        correct = rnd.random() < (score / 100) * 0.95
                        sub = (await db.execute(
                            select(StageSubmission).where(
                                StageSubmission.user_id == user.id,
                                StageSubmission.course_id == cid,
                                StageSubmission.task_id == tid,
                                StageSubmission.stage == st['stage'],
                                StageSubmission.item_id == item['id'],
                            )
                        )).scalar_one_or_none()
                        payload = {
                            'user_id': user.id, 'course_id': cid, 'task_id': tid,
                            'stage': st['stage'], 'item_id': item['id'],
                            'item_type': item.get('type', ''),
                            'score': 100 if correct else 0, 'is_correct': correct,
                            'attempt_count': 1, 'elapsed_ms': rnd.randint(8000, 60000),
                        }
                        if sub is None:
                            db.add(StageSubmission(**payload))
                        else:
                            for k, v in payload.items():
                                setattr(sub, k, v)
        await db.commit()

    print(f'{cid}: 学生 {count} 人（新建 {created}），密码 {PASSWORD}')
    print(f'账号示例: {cid.replace("-", "_")}_s01 ~ {cid.replace("-", "_")}_s{count:02d}')


asyncio.run(main())
