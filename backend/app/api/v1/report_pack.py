"""学科包版 AI 闯关报告（与老的 /reports/* 并存）。

老接口只认数据库课那 15 个任务：任务名写死在 TASK_NAMES、评分表写死在 TASK_BASE_TIMES、
报告表 challenge_reports 也没有 course_id。换学科包就不成立。

这里按学科包重建：
  - 报告按 (user, course, task) 唯一，落在新表 task_reports
  - 生成时用学科包里的 关卡目标 / 任务名 / 知识点 做上下文
  - 前端可以「先取、没有就生成」，也可以 force=True 重新生成
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.models.learning import StageSubmission, TaskCompletion, TaskReport
from app.services.packs import PackError, PackNotFound, get_store

import logging

logger = logging.getLogger("report_pack")

router = APIRouter()


class ReportRequest(BaseModel):
    answered: int = 0
    total: int = 0
    score: int = 0
    stage_scores: Dict[str, int] = Field(default_factory=dict)


def _load_pack(course_id: str):
    try:
        return get_store().load(course_id)
    except PackNotFound:
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


def _task_meta(pack, task_id: str):
    """返回 (关卡, 任务)；找不到返回 (None, None)。"""
    for lv in getattr(pack, "levels", None) or []:
        for t in lv.tasks or []:
            if t.id == task_id:
                return lv, t
    return None, None


def _knowledge_of(pack, task_id: str) -> List[str]:
    kg = getattr(pack, "knowledge", None)
    if not kg:
        return []
    by_id = {n.id: n for n in (kg.nodes or [])}
    out: List[str] = []
    for nid in (kg.task_node_map or {}).get(task_id, []):
        node = by_id.get(nid)
        if node:
            out.append(node.name)
    return out


def _dump(row: TaskReport) -> Dict[str, Any]:
    return {
        "id": row.id,
        "course_id": row.course_id,
        "task_id": row.task_id,
        "score": row.score,
        "answered": row.answered,
        "total": row.total,
        "stage_scores": row.stage_scores or {},
        "report_text": row.report_text or "",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def _task_stats(db: AsyncSession, user_id: int, course_id: str, task_id: str) -> Dict[str, int]:
    """本次闯关的客观数据：用时 / 错误次数 / 已答题数 / 得分。

    - 用时：task_completions.time_spent（秒），提交时由前端累加。
    - 错误次数：每条作答记录的总尝试次数里，扣掉"最后做对的那一次"——
      试了 3 次最终做对 = 错 2 次；试了 3 次仍错 = 错 3 次。
    """
    comp = (await db.execute(
        select(TaskCompletion).where(
            TaskCompletion.user_id == user_id,
            TaskCompletion.course_id == course_id,
            TaskCompletion.task_id == task_id,
        )
    )).scalar_one_or_none()
    subs = (await db.execute(
        select(StageSubmission).where(
            StageSubmission.user_id == user_id,
            StageSubmission.course_id == course_id,
            StageSubmission.task_id == task_id,
        )
    )).scalars().all()
    wrong = sum(max(0, int(s.attempt_count or 1) - (1 if s.is_correct else 0)) for s in subs)
    # 各阶段平均分：报告里的"阶段得分"也以库内作答为准，不采信请求体
    by_stage: Dict[int, List[int]] = {}
    for s in subs:
        by_stage.setdefault(int(s.stage or 0), []).append(int(s.score or 0))
    stage_scores = {
        str(k): int(round(sum(v) / len(v))) for k, v in by_stage.items() if v
    }
    return {
        "duration_sec": int(comp.time_spent or 0) if comp else 0,
        "wrong_count": wrong,
        "answered": len({s.item_id for s in subs}),
        "score": int(comp.score or 0) if comp else 0,
        "attempts": int(comp.attempts or 1) if comp else 0,
        "completed": comp is not None,
        "stage_scores": stage_scores,
    }


def _fmt_duration(sec: int) -> str:
    sec = int(sec or 0)
    if sec <= 0:
        return "未记录"
    m, s2 = divmod(sec, 60)
    return f"{m} 分 {s2} 秒" if m else f"{s2} 秒"


def _composite(score: int, duration_sec: int, estimate_min: int, wrong: int) -> int:
    """综合评分（0-100）= 答题 60% + 用时 20% + 正确率 20%。

    - 答题：任务得分原样计入。
    - 用时：在预估时间内给满分，超时线性衰减，最低 60；没有计时数据按 70 计。
    - 正确率：每错一次扣 15 分，扣到 0 为止。
    """
    score_part = max(0, min(100, int(score or 0)))
    est = max(1, int(estimate_min or 15)) * 60
    if duration_sec <= 0:
        time_part = 70
    elif duration_sec <= est:
        time_part = 100
    else:
        time_part = max(60, 100 - int((duration_sec - est) / est * 40))
    err_part = max(0, 100 - int(wrong or 0) * 15)
    return int(round(score_part * 0.6 + time_part * 0.2 + err_part * 0.2))


def _level_meta(pack, lv_no: int):
    for lv in getattr(pack, "levels", None) or []:
        if int(getattr(lv, "lv", -1)) == int(lv_no):
            return lv
    return None


def _dump_full(row: TaskReport, stats: Dict[str, int], estimate_min: int = 15) -> Dict[str, Any]:
    """报告 + 本次闯关的客观指标（用时 / 错误次数 / 综合评分）。"""
    data = _dump(row)
    duration = int(stats.get("duration_sec") or 0)
    wrong = int(stats.get("wrong_count") or 0)
    data.update({
        "duration_sec": duration,
        "wrong_count": wrong,
        "composite": _composite(data["score"], duration, estimate_min, wrong),
        "estimate_min": int(estimate_min or 15),
    })
    return data


async def _find(db: AsyncSession, user_id: int, course_id: str, task_id: str) -> Optional[TaskReport]:
    result = await db.execute(
        select(TaskReport).where(
            TaskReport.user_id == user_id,
            TaskReport.course_id == course_id,
            TaskReport.task_id == task_id,
        )
    )
    return result.scalar_one_or_none()


def _build_prompt(pack, lv, task, knowledge: List[str], body: ReportRequest, stats: Optional[Dict[str, int]] = None) -> str:
    course = pack.course
    stage_desc = "；".join(
        f"阶段{int(k) + 1} 最高分 {v}" for k, v in sorted((body.stage_scores or {}).items(), key=lambda kv: int(kv[0]))
    )
    kp = "、".join(knowledge) if knowledge else "（学科包未挂知识点）"
    goal = getattr(lv, "goal", "") or ""
    return f"""你是「通用闯关学习智能体」的学习导师。请根据下面的数据，写一份简短的闯关报告（中文）。

学科：{course.name}（{course.direction or '未设置'}）
关卡：L{getattr(lv, 'lv', '')} {getattr(lv, 'title', '')}{('：' + goal) if goal else ''}
任务：{task.id} {task.name}
知识点：{kp}
作答：已答 {body.answered}/{body.total} 题
任务得分：{body.score}/100
阶段得分：{stage_desc or '暂无'}

报告要求：
1. 语气亲切鼓励，像导师对学生说话
2. 先用一句话肯定表现
3. 指出 1-2 个具体薄弱点（结合上面的知识点说，不要泛泛而谈）
4. 给 2 条下一步可以马上做的具体动作
5. 只围绕这门学科，不要提数据库/SQL（除非学科本身就是它）
6. 总字数 120-200 字，用「①②③」分点，不要用 markdown 标题"""


async def _ask_llm(prompt: str) -> str:
    # 统一走公共 LLM 客户端：主模型（qwen3-32b）下线时自动兜底到校内网关，
    # 并由客户端处理网关默认 SSE / 推理模型空 content。旧实现直连
    # settings.LLM_API_URL，主模型一下线整条报告链路就 503，享受不到兜底。
    from app.services.llm import LLMUnavailable, get_llm

    try:
        text = await get_llm().chat(
            [{"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=900,
        )
        return (text or "").strip()
    except LLMUnavailable as exc:
        logger.warning("report llm failed: %s", exc)
        return ""


@router.get("/course/{course_id}", summary="我这门课的全部闯关报告")
async def list_course_reports(
    course_id: str,
    limit: int = Query(50, ge=1, le=200),
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    _load_pack(course_id)
    rows = (
        await db.execute(
            select(TaskReport)
            .where(TaskReport.user_id == current_user_id, TaskReport.course_id == course_id)
            .order_by(TaskReport.updated_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return {"reports": [_dump(r) for r in rows]}


@router.get("/course/{course_id}/{task_id}", summary="某个任务的闯关报告（没有则 404）")
async def get_course_report(
    course_id: str,
    task_id: str,
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    row = await _find(db, current_user_id, course_id, task_id)
    if not row:
        raise HTTPException(status_code=404, detail="还没有生成过这个任务的报告")
    pack = _load_pack(course_id)
    _lv, task = _task_meta(pack, task_id)
    stats = await _task_stats(db, current_user_id, course_id, task_id)
    return _dump_full(row, stats, getattr(task, "estimate_minutes", 15) or 15)


@router.post("/course/{course_id}/{task_id}", summary="生成 / 重新生成某个任务的闯关报告")
async def generate_course_report(
    course_id: str,
    task_id: str,
    body: ReportRequest,
    force: bool = Query(False, description="true = 忽略已有报告重新生成"),
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    lv, task = _task_meta(pack, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"学科包里没有这个任务：{task_id}")

    existing = await _find(db, current_user_id, course_id, task_id)
    if existing and not force:
        stats = await _task_stats(db, current_user_id, course_id, task_id)
        return _dump_full(existing, stats, int(getattr(task, "estimate_minutes", 15) or 15))

    stats = await _task_stats(db, current_user_id, course_id, task_id)
    estimate = int(getattr(task, "estimate_minutes", 15) or 15)

    # 报告里的分数 / 答题数 / 阶段分一律以服务端统计为准。
    # 旧实现直接采信请求体，学生把 score 传成 999 就能让报告和存库都变成 999
    # （老师看到的是虚报成绩），提示词里也会跟着写成"得分 999"。
    live_total = sum(
        len([it for it in st.items if not it.hidden])
        for st in (pack.stages.get(task_id) or [])
    )
    verified = ReportRequest(
        answered=int(stats.get("answered") or 0),
        total=live_total or int(body.total or 0),
        score=int(stats.get("score") or 0),
        stage_scores=stats.get("stage_scores") or {},
    )

    text = await _ask_llm(_build_prompt(pack, lv, task, _knowledge_of(pack, task_id), verified, stats))
    if not text:
        raise HTTPException(status_code=503, detail="AI 服务暂时不可用，稍后再试")

    if existing:
        existing.score = verified.score
        existing.answered = verified.answered
        existing.total = verified.total
        existing.stage_scores = verified.stage_scores
        existing.report_text = text
        existing.updated_at = datetime.utcnow()
        row = existing
    else:
        row = TaskReport(
            user_id=current_user_id,
            course_id=course_id,
            task_id=task_id,
            score=verified.score,
            answered=verified.answered,
            total=verified.total,
            stage_scores=verified.stage_scores,
            report_text=text,
        )
        db.add(row)

    await db.commit()
    await db.refresh(row)
    return _dump_full(row, stats, estimate)


# --------------------------------------------------------------------------
# 整关报告：本关所有子任务都完成后，汇总各任务报告再生成一份
# --------------------------------------------------------------------------

async def _level_aggregate(db, user_id: int, course_id: str, lv) -> Dict[str, Any]:
    tasks: List[Dict[str, Any]] = []
    total_duration = 0
    total_wrong = 0
    comps: List[int] = []
    answered = 0
    for t in (getattr(lv, "tasks", None) or []):
        st = await _task_stats(db, user_id, course_id, t.id)
        estimate = int(getattr(t, "estimate_minutes", 15) or 15)
        comp = _composite(st["score"], st["duration_sec"], estimate, st["wrong_count"])
        tasks.append({
            "task_id": t.id,
            "name": t.name or t.id,
            "score": st["score"],
            "composite": comp,
            "duration_sec": st["duration_sec"],
            "wrong_count": st["wrong_count"],
            "answered": st["answered"],
            "done": bool(st["completed"]),
            "estimate_min": estimate,
        })
        total_duration += st["duration_sec"]
        total_wrong += st["wrong_count"]
        answered += st["answered"]
        if st["completed"]:
            comps.append(comp)
    overall = int(round(sum(comps) / len(comps))) if comps else 0
    return {
        "lv": int(getattr(lv, "lv", 0)),
        "title": getattr(lv, "title", "") or "",
        "tasks": tasks,
        "duration_sec": total_duration,
        "wrong_count": total_wrong,
        "answered": answered,
        "total": len(tasks),
        "score": overall,
        "composite": overall,
        "done_count": len(comps),
        "all_done": len(tasks) > 0 and len(comps) == len(tasks),
    }


def _build_level_prompt(pack, lv, agg: Dict[str, Any]) -> str:
    lines = "\n".join(
        f"- {t['task_id']} {t['name']}：得分 {t['score']}，综合 {t['composite']}，用时 {_fmt_duration(t['duration_sec'])}，错误 {t['wrong_count']} 次"
        for t in agg["tasks"]
    )
    return f"""你是「通用闯关学习智能体」的学习导师。学生在关卡「L{agg['lv']} {agg['title']}」下的所有子任务都已完成，请写一份**整关总结报告**（中文）。

学科：{pack.course.name}（{pack.course.direction or '未设置'}）
关卡目标：{getattr(lv, 'goal', '') or '（未设置）'}
本关任务完成情况：
{lines}

整体：综合评分 {agg['composite']}/100，累计用时 {_fmt_duration(agg['duration_sec'])}，累计错误 {agg['wrong_count']} 次

报告要求：
1. 语气亲切鼓励，像导师对整个关卡做小结
2. 先肯定整体表现，再指出这一关**最薄弱的 1 个任务**（要点名是哪个任务）
3. 给 2 条下一步具体建议（下一关要提前准备什么）
4. 只围绕这门学科，不要提数据库/SQL（除非学科本身就是它）
5. 总字数 150-230 字，用「①②③」分点，不要用 markdown 标题"""


@router.get("/course/{course_id}/level/{lv_no}", summary="整关报告（没有则 404）")
async def get_level_report(
    course_id: str,
    lv_no: int,
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    lv = _level_meta(pack, lv_no)
    if lv is None:
        raise HTTPException(status_code=404, detail=f"学科包里没有这一关：L{lv_no}")
    row = await _find(db, current_user_id, course_id, f"level-{lv_no}")
    if not row:
        raise HTTPException(status_code=404, detail="还没有生成过这一关的整关报告")
    agg = await _level_aggregate(db, current_user_id, course_id, lv)
    return {**_dump(row), **agg, "task_id": f"level-{lv_no}", "kind": "level"}


@router.post("/course/{course_id}/level/{lv_no}", summary="生成 / 重新生成整关报告")
async def generate_level_report(
    course_id: str,
    lv_no: int,
    force: bool = Query(False, description="true = 忽略已有报告重新生成"),
    current_user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    lv = _level_meta(pack, lv_no)
    if lv is None:
        raise HTTPException(status_code=404, detail=f"学科包里没有这一关：L{lv_no}")

    agg = await _level_aggregate(db, current_user_id, course_id, lv)
    if not agg["all_done"]:
        raise HTTPException(
            status_code=409,
            detail=f"本关还有 {agg['total'] - agg['done_count']} 个子任务没完成，全部完成后才能生成整关报告",
        )

    task_key = f"level-{lv_no}"
    existing = await _find(db, current_user_id, course_id, task_key)
    if existing and not force:
        return {**_dump(existing), **agg, "task_id": task_key, "kind": "level"}

    text = await _ask_llm(_build_level_prompt(pack, lv, agg))
    if not text:
        raise HTTPException(status_code=503, detail="AI 服务暂时不可用，稍后再试")

    if existing:
        existing.score = agg["composite"]
        existing.answered = agg["answered"]
        existing.total = agg["total"]
        existing.report_text = text
        existing.updated_at = datetime.utcnow()
        row = existing
    else:
        row = TaskReport(
            user_id=current_user_id, course_id=course_id, task_id=task_key,
            score=agg["composite"], answered=agg["answered"], total=agg["total"],
            stage_scores={}, report_text=text,
        )
        db.add(row)
    await db.commit()
    await db.refresh(row)
    return {**_dump(row), **agg, "task_id": task_key, "kind": "level"}
