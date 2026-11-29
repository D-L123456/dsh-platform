"""题目适应度计算（受控 DGM 第一落地件）。

基于真实作答记录（stage_submissions 按 item_id 聚合）为每道题分带：
- 作答次数 < MIN_ATTEMPTS → untested（fitness=1.0，不干预）
- 正确率 > EASY_ACC → too_easy（fitness=FITNESS_EASY，无区分度，建议降权淡出）
- 正确率 < HARD_ACC → too_hard（fitness=FITNESS_HARD，建议生成更简单的变式）
- 其余 → healthy（fitness=1.0）

纯计算模块：只做 SQL 聚合与分带，不写库、不触发变异 —— 变异仍由教师
人工触发既有变式按钮（design.md §2.1 Out of scope）。
"""

from __future__ import annotations

from typing import Dict

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning import StageSubmission

#: 分带阈值与适应度取值（design.md §2.1），全部模块级常量便于调参
MIN_ATTEMPTS = 5
FITNESS_EASY = 0.5
FITNESS_HARD = 0.6
EASY_ACC = 0.9
HARD_ACC = 0.3


def band_of(attempts: int, acc: float) -> tuple[str, float, str]:
    """按作答次数与正确率分带 → (band, fitness, suggestion)。"""
    if attempts < MIN_ATTEMPTS:
        return ("untested", 1.0, "")
    if acc > EASY_ACC:
        return ("too_easy", FITNESS_EASY, "demote")
    if acc < HARD_ACC:
        return ("too_hard", FITNESS_HARD, "easier_variant")
    return ("healthy", 1.0, "")


async def fitness_map(db: AsyncSession, course_id: str) -> Dict[str, dict]:
    """按课程聚合每题的作答次数与正确率 → 分带结果表。

    返回 ``{item_id: {attempts, correct, acc, fitness, band, suggestion}}``；
    无作答记录的题不在返回字典中，消费方按 untested（fitness=1.0）处理。
    """
    # PostgreSQL 没有 sum(boolean)，把 is_correct 等价转成 0/1 再求和
    correct_sum = func.sum(case((StageSubmission.is_correct.is_(True), 1), else_=0))
    rows = (
        await db.execute(
            select(
                StageSubmission.item_id,
                func.count(),
                correct_sum,
            )
            .where(StageSubmission.course_id == course_id)
            .group_by(StageSubmission.item_id)
        )
    ).all()
    out: Dict[str, dict] = {}
    for item_id, attempts, correct in rows:
        n, c = int(attempts or 0), int(correct or 0)
        acc = c / n if n else 0.0
        band, fit, suggestion = band_of(n, acc)
        out[item_id] = {
            "attempts": n,
            "correct": c,
            "acc": acc,
            "fitness": fit,
            "band": band,
            "suggestion": suggestion,
        }
    return out