"""为 db-demo 造 30 名学生：选课 + 差异化进度 + 作答记录。

三档分布：
- 优秀 8 人：完成 10~12 个任务，均分 85~98
- 中等 14 人：完成 5~8 个任务，均分 70~88
- 落后 8 人：完成 1~3 个任务，均分 55~75

幂等：按 username 判断，已存在则跳过创建，但会补齐进度记录。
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

CID = 'db-demo'
PASSWORD = 'demo_123456'
random.seed(20261026)

NAMES = [
    '陈嘉禾', '林书瑶', '赵子墨', '周雨桐', '吴思远', '郑亦航', '孙若彤', '黄启铭',
    '徐嘉懿', '胡诗涵', '马文轩', '朱可欣', '高子豪', '何婧怡', '罗天佑', '梁婉清',
    '宋知远', '唐雨萌', '许承宇', '冯楚瑶', '邓皓然', '曹语乔', '彭宇航', '曾若曦',
    '蒋泽民', '韩雪松', '沈嘉宁', '范书言', '董亦凡', '程思齐',
]


def load_pack():
    p = Path('D:/DSH/packs') / f'{CID}.yaml'
    return yaml.safe_load(p.read_text(encoding='utf-8'))


async def main():
    pack = load_pack()
    tasks = []
    for lv in pack['levels']:
        for t in lv['tasks']:
            tasks.append(t['id'])
    stages = pack['stages']

    # 三档分配
    plan = []
    for i, name in enumerate(NAMES):
        if i < 8:
            done = random.randint(10, 12)
            lo, hi = 85, 98
            tier = '优秀'
        elif i < 22:
            done = random.randint(5, 8)
            lo, hi = 70, 88
            tier = '中等'
        else:
            done = random.randint(1, 3)
            lo, hi = 55, 75
            tier = '落后'
        plan.append((name, done, lo, hi, tier))

    async with AsyncSessionLocal() as db:
        created = 0
        for idx, (name, done, lo, hi, tier) in enumerate(plan, start=1):
            username = f'db_demo_{idx:02d}'
            user = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
            if user is None:
                user = User(
                    username=username,
                    name=name,
                    password_hash=hash_password(PASSWORD),
                    class_name='数据库 2026 级 1 班',
                    direction='数据库开发',
                    role='student',
                )
                db.add(user)
                await db.flush()
                created += 1

            # 选课
            enr = (await db.execute(
                select(CourseEnrollment).where(
                    CourseEnrollment.user_id == user.id, CourseEnrollment.course_id == CID
                )
            )).scalar_one_or_none()
            if enr is None:
                db.add(CourseEnrollment(user_id=user.id, course_id=CID, role='student', active=True))

            # 已完成的任务：前 done 个（保持难度递进）
            done_tasks = tasks[:done]
            avg = random.randint(lo, hi)

            for tid in done_tasks:
                score = max(40, min(100, avg + random.randint(-8, 8)))
                tc = (await db.execute(
                    select(TaskCompletion).where(
                        TaskCompletion.user_id == user.id,
                        TaskCompletion.course_id == CID,
                        TaskCompletion.task_id == tid,
                    )
                )).scalar_one_or_none()
                if tc is None:
                    db.add(TaskCompletion(
                        user_id=user.id, course_id=CID, task_id=tid,
                        score=score,
                        stars=3 if score >= 85 else (2 if score >= 70 else 1),
                        attempts=random.randint(1, 3),
                        time_spent=random.randint(300, 1500),
                    ))
                else:
                    tc.score = score

                # 作答记录：正确率跟分数挂钩
                for st in stages.get(tid, []):
                    for item in st.get('items', []):
                        correct = random.random() < (score / 100) * 0.95
                        sub = (await db.execute(
                            select(StageSubmission).where(
                                StageSubmission.user_id == user.id,
                                StageSubmission.course_id == CID,
                                StageSubmission.task_id == tid,
                                StageSubmission.stage == st['stage'],
                                StageSubmission.item_id == item['id'],
                            )
                        )).scalar_one_or_none()
                        payload = {
                            'user_id': user.id, 'course_id': CID, 'task_id': tid,
                            'stage': st['stage'], 'item_id': item['id'],
                            'item_type': item.get('type', ''),
                            'score': 100 if correct else 0,
                            'is_correct': correct,
                            'attempt_count': 1,
                            'elapsed_ms': random.randint(8000, 60000),
                        }
                        if sub is None:
                            db.add(StageSubmission(**payload))
                        else:
                            for k, v in payload.items():
                                setattr(sub, k, v)

        await db.commit()

    print(f'学生 {len(NAMES)} 人（新建 {created}）· 课程 {CID}')
    from collections import Counter
    c = Counter(p[4] for p in plan)
    print('分布:', dict(c))
    print('登录：db_demo_01 ~ db_demo_30 /', PASSWORD)


asyncio.run(main())
