from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import User, UserTask, Task, ChallengeReport

LEVEL_WEIGHTS = {
    1: 1.0,
    2: 1.5,
    3: 2.0,
    4: 2.5,
    5: 3.0,
}

DEFAULT_LEVEL_WEIGHT = 2.0

DEFAULT_TASK_SCORE = 100


def calc_ability(task_scores: dict, task_level: dict) -> int:
    total_weight = 0.0
    earned_weight = 0.0
    for task_id, level in task_level.items():
        weight = LEVEL_WEIGHTS.get(level, DEFAULT_LEVEL_WEIGHT)
        total_weight += weight
        earned_weight += weight * (min(task_scores.get(task_id, 0), 100) / 100.0)
    if total_weight <= 0:
        return 0
    return round(earned_weight / total_weight * 100)


async def update_user_progress(db: AsyncSession, user_id: int) -> int:
    tasks_result = await db.execute(select(Task.id, Task.level))
    task_level: dict = {row[0]: row[1] for row in tasks_result.fetchall()}

    correct_result = await db.execute(
        select(UserTask.task_id).where(UserTask.user_id == user_id, UserTask.is_correct == True)
    )
    completed = {row[0] for row in correct_result.fetchall()}

    task_scores: dict = {}
    if completed:
        reports_result = await db.execute(
            select(ChallengeReport.task_id, ChallengeReport.score)
            .where(ChallengeReport.user_id == user_id, ChallengeReport.task_id.in_(completed))
        )
        best: dict = {}
        for task_id, score in reports_result.fetchall():
            if task_id not in best or score > best[task_id]:
                best[task_id] = score
        for task_id in task_level:
            if task_id in completed:
                task_scores[task_id] = best.get(task_id, DEFAULT_TASK_SCORE)

    progress = calc_ability(task_scores, task_level)

    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if user:
        user.progress = progress
    return progress