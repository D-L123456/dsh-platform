"""重置测试用户：删除所有学生，插入100个顺序通关、进度不一的学生"""
import asyncio
import random
import hashlib
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import select, delete, text
from app.core.database import AsyncSessionLocal, engine
from app.models.base import User, UserTask, Task, ChallengeReport, ClassMember, Class, UserStageAnswer, UserAchievement
from app.services.ability import update_user_progress
from app.api.v1.report import compute_score, TASK_BASE_TIMES

random.seed(20260830)

SURNAMES = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳酆鲍史唐")
GIVEN_M = ["伟", "强", "磊", "军", "洋", "勇", "杰", "涛", "明", "超", "鑫", "斌", "波", "宇", "鹏", "辰", "飞", "豪", "昊", "嘉"]
GIVEN_F = ["芳", "娜", "敏", "静", "丽", "艳", "娟", "婷", "雪", "梅", "玲", "桂", "霞", "燕", "颖", "倩", "琳", "洁", "蕊", "悦"]

def md5(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()

def rand_name() -> str:
    s = random.choice(SURNAMES)
    if random.random() < 0.5:
        s += random.choice(GIVEN_M) + random.choice(GIVEN_M)
    else:
        s += random.choice(GIVEN_F) + random.choice(GIVEN_F)
    return s

# 通关深度分布：少量0、少量全通、中间多，形成梯度
DEPTH_WEIGHTS = [3, 5, 8, 10, 12, 12, 11, 9, 7, 5, 4, 3, 3, 3, 4, 6]  # 0~15


async def main():
    async with AsyncSessionLocal() as db:
        # 1. 查全部任务顺序
        result = await db.execute(select(Task.id, Task.level).order_by(Task.id))
        task_order = [row[0] for row in result.fetchall()]
        print(f"任务顺序({len(task_order)}): {task_order}")
        assert len(task_order) == 15

        # 2. 删除所有学生（级联删 user_tasks/reports/class_members 等）
        result = await db.execute(select(User.id).where(User.role == 'student'))
        old_ids = [r[0] for r in result.fetchall()]
        print(f"删除 {len(old_ids)} 个旧学生...")
        await db.execute(delete(UserAchievement).where(UserAchievement.user_id.in_(old_ids)))
        await db.execute(delete(ChallengeReport).where(ChallengeReport.user_id.in_(old_ids)))
        await db.execute(delete(UserStageAnswer).where(UserStageAnswer.user_id.in_(old_ids)))
        await db.execute(delete(UserTask).where(UserTask.user_id.in_(old_ids)))
        await db.execute(delete(ClassMember).where(ClassMember.user_id.in_(old_ids)))
        await db.execute(delete(User).where(User.role == 'student'))
        await db.flush()

        # 3. 查班级 OHRKOS
        result = await db.execute(select(Class.id).where(Class.code == 'OHRKOS'))
        class_row = result.first()
        class_id = class_row[0] if class_row else None
        print(f"班级 OHRKOS id = {class_id}")

        # 4. 插入100个学生
        print("插入100个新学生...")
        depth_dist = []
        for i in range(100):
            username = f"stu_{i+1:03d}"
            name = rand_name()
            depth = random.choices(range(16), weights=DEPTH_WEIGHTS, k=1)[0]
            depth_dist.append(depth)

            user = User(
                username=username,
                name=name,
                password_hash=md5("123456"),
                role='student',
                direction='数据库开发',
                stars=random.randint(0, depth * 150),
                sql_exec_count=random.randint(depth * 2, depth * 6 + 5),
                consecutive_days=random.randint(0, 30),
                total_study_time=depth * random.randint(1200, 2400),
            )
            db.add(user)
            await db.flush()
            uid = user.id

            if class_id:
                db.add(ClassMember(class_id=class_id, user_id=uid))

            # 顺序通关前 depth 个任务
            for j in range(depth):
                tid = task_order[j]
                db.add(UserTask(user_id=uid, task_id=tid, sql_code='SELECT 1', is_correct=True))
                # 生成挑战报告（得分按公式）
                base_t = TASK_BASE_TIMES.get(tid, 600)
                time_cost = int(base_t * random.uniform(0.3, 1.8))
                mistakes = random.choices([0, 1, 2, 3, 5], weights=[50, 25, 15, 7, 3], k=1)[0]
                score = compute_score(tid, time_cost, mistakes)
                stage_times = {str(k): int(time_cost / 3 * random.uniform(0.7, 1.3)) for k in range(3)}
                db.add(ChallengeReport(
                    user_id=uid, task_id=tid, time_cost=time_cost,
                    stage_times=stage_times, mistakes=mistakes,
                    stage_mistakes={str(k): random.randint(0, mistakes) for k in range(3)},
                    score=score, report_text='',
                ))

            # 计算能力值
            await update_user_progress(db, uid)

        await db.commit()

        # 统计
        print("\n通关深度分布:")
        for d in range(16):
            cnt = depth_dist.count(d)
            if cnt: print(f"  完成{d:2d}个任务: {cnt}人")
        print(f"\nDone! 100个学生已插入，密码统一为 123456")


asyncio.run(main())