"""精英档案沉淀与提示词注入（受控 DGM 第二件：种群选择发生在提示词层）。

评审报告完成后按「哥德尔门」（未降级且评审分达标）把该场次沉淀为精英档案；
新会诊入场时把同 category 的档案摘录注入主理人提示词。
安全边界：沉淀与注入的是成功策略要点（不含学生个人数据），不自动改写角色人设；
注入段强制携带防编造约束，档案为空或查询异常一律静默跳过（零风险回退）。
"""

from __future__ import annotations

import logging
from typing import List

from sqlalchemy import select

from app.models.swarm import SwarmElite

logger = logging.getLogger(__name__)

#: 哥德尔门：评审分低于该值的场次不入档
ELITE_MIN_SCORE = 60
#: 同 category 档案库保留上限，超额删除分数最低的行
ELITE_KEEP = 20
#: 注入主理人提示词的档案条数（按 score 降序取 top-N）
ELITE_INJECT = 3
#: 单条 highlight 截断长度
HL_MAX = 80

_INJECT_RULE = (
    "以上摘录仅供参考策略与结构，禁止引用其中任何具体数据、分数或学生信息。"
)


def _highlights(rep: dict) -> List[str]:
    """strengths + actions 各前 2 条，逐条截断，不含学生个人数据。"""
    out: List[str] = []
    for key in ("strengths", "actions"):
        for item in (rep.get(key) or [])[:2]:
            text = str(item or "").strip()
            if text:
                out.append(text[:HL_MAX])
    return out


async def collect_elite(db, sid: str, category: str, course_id: str,
                        target: str, rep: dict) -> None:
    """哥德尔门（degraded == 0 且 score >= ELITE_MIN_SCORE）通过则 upsert 档案并修剪。

    同 sid 重评时覆盖旧行；入库后按 score 降序修剪同 category 档案库，
    只保留前 ELITE_KEEP 行，保持种群精锐。
    """
    score = int(rep.get("score") or 0)
    if rep.get("degraded") or score < ELITE_MIN_SCORE:
        return
    hl = _highlights(rep)
    row = (await db.execute(
        select(SwarmElite).where(SwarmElite.sid == sid)
    )).scalar_one_or_none()
    if row is None:
        db.add(SwarmElite(
            sid=str(sid)[:32], category=str(category)[:24],
            course_id=str(course_id)[:64], target=str(target or "")[:120],
            score=score, highlights=hl,
        ))
    else:
        row.category = str(category)[:24]
        row.course_id = str(course_id)[:64]
        row.target = str(target or "")[:120]
        row.score = score
        row.highlights = hl
    await db.flush()
    await _prune(db, category)
    await db.commit()


async def _prune(db, category: str) -> None:
    """档案库修剪：同 category 按 score 降序保留前 ELITE_KEEP 行，其余删除。"""
    rows = (await db.execute(
        select(SwarmElite)
        .where(SwarmElite.category == category)
        .order_by(SwarmElite.score.desc(), SwarmElite.id.desc())
    )).scalars().all()
    for row in rows[ELITE_KEEP:]:
        await db.delete(row)


async def elite_context(db, category: str, exclude_sid: str = "") -> str:
    """同 category 高分档案 top-N 的注入段；无档案返回空串（调用方静默跳过）。

    exclude_sid 用于排除自身场次，防止刚沉淀的档案又被注入本轮提示词。
    """
    query = select(SwarmElite).where(SwarmElite.category == category)
    if exclude_sid:
        query = query.where(SwarmElite.sid != exclude_sid)
    rows = (await db.execute(
        query.order_by(SwarmElite.score.desc(), SwarmElite.id.desc())
        .limit(ELITE_INJECT)
    )).scalars().all()
    if not rows:
        return ""
    lines = ["【历史高分会诊策略摘录】"]
    for i, row in enumerate(rows, 1):
        hl = "；".join(str(x) for x in (row.highlights or []) if str(x).strip())
        lines.append(f"{i}. 针对「{row.target or '通用目标'}」的高分会诊要点：{hl or '（无要点）'}")
    lines.append(_INJECT_RULE)
    return "\n".join(lines)