"""作答提交与学习进度接口（题型无关）。

取代旧接口：
    POST /tasks/{id}/submit            { sql_code }          → 只能交 SQL
    POST /tasks/user/{uid}/stage-answers { sql_code }        → 只能存 SQL

现在：
    POST /submit/{course_id}/{task_id}/stage/{stage}
         body: { "answers": { "<item_id>": <任意题型作答> }, "elapsed_ms": 0 }
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.access import require_course_reader, require_course_teacher_view
from app.core.deps import CurrentUser, current_user, resolve_user_scope
from app.core.security import get_current_user_id, get_optional_user_id
from app.models.base import User
from app.models.learning import CourseEnrollment, StageSubmission, TaskCompletion
from app.services import learning as engine
from app.services.class_policy import (
    assert_can_submit,
    level_lock_map,
    pack_for_policy,
    policy_block,
    policy_for_student,
)
from app.services.llm import get_llm
from app.services.packs import PackError, PackNotFound, get_store
from app.services.question_types import EvalContext, registry
from app.services.runtime import get_runtime
from app.services import fitness, variants

router = APIRouter()


# --------------------------------------------------------------------------
# 请求体
# --------------------------------------------------------------------------

class StageSubmitRequest(BaseModel):
    answers: Dict[str, Any] = Field(
        default_factory=dict,
        description="item_id -> 该题型的作答内容；单题阶段可省略 item_id，直接用 answers['_'] 或 answers[stage]",
    )
    single: Any = Field(None, description="单题阶段的便捷写法：直接给作答内容")
    elapsed_ms: int = 0


class TaskCompleteRequest(BaseModel):
    time_spent: int = 0


# --------------------------------------------------------------------------
# 工具
# --------------------------------------------------------------------------

def _load_pack(course_id: str):
    try:
        return get_store().load(course_id)
    except PackNotFound:
        raise HTTPException(status_code=404, detail=f"学科包不存在：{course_id}")
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


#: 表示"本次请求未提交该题"——用于与"提交了空作答"区分开
NOT_SUBMITTED = object()

#: 阶段通用名（按 live 阶段顺序取）。守卫 403 文案固定用这套表述，
#: 不读 pack 里老师自定义的阶段 title —— 学生看到的提示必须与前端阶段 tab 一致。
STAGE_COMMON_NAMES = ("基础", "进阶", "挑战")


def _pick_answer(item_id: str, stage: int, body: StageSubmitRequest) -> Any:
    """取出某题的作答。

    回退顺序：精确 item_id → 通用键 "_" → 阶段号 → single 字段。
    **不再做"只有一个键就把它给所有题"的兜底**——那会把某一题的答案
    误当成其它题的作答，并且在重复提交时覆盖历史记录。
    """
    if item_id in body.answers:
        return body.answers[item_id]
    if "_" in body.answers:
        return body.answers["_"]
    if str(stage) in body.answers:
        return body.answers[str(stage)]
    if body.single is not None:
        return body.single
    return NOT_SUBMITTED


async def _task_state(db: AsyncSession, user_id: int, course_id: str, task_id: str):
    """读取该用户在该任务下的全部作答与完成记录。"""
    res = await db.execute(
        select(StageSubmission).where(
            StageSubmission.user_id == user_id,
            StageSubmission.course_id == course_id,
            StageSubmission.task_id == task_id,
        )
    )
    subs = list(res.scalars().all())
    res2 = await db.execute(
        select(TaskCompletion).where(
            TaskCompletion.user_id == user_id,
            TaskCompletion.course_id == course_id,
            TaskCompletion.task_id == task_id,
        )
    )
    return subs, res2.scalar_one_or_none()


def _stage_scores_from(
    subs: List[StageSubmission],
    item_counts: Dict[int, int],
    stage_of: Optional[Dict[str, int]] = None,
) -> Dict[int, int]:
    """把已存作答按阶段聚合成阶段得分。

    `stage_of` = {题目 id → 它**现在**所在的阶段}。传了它就按"当前题库"重算：
    - 已被删除 / 转草稿 / 移到别段的题，历史分不再计入（否则分母只数 live 题、
      分子却把死题的分数也加上去，2 题各 100 删掉 1 题后能算出 200 分）；
    - 同一道题在旧阶段的历史行不会被重复计一次。
    """
    by_stage: Dict[int, List[int]] = {}
    seen: set = set()
    for s in subs:
        stage = s.stage
        if stage_of is not None:
            stage = stage_of.get(s.item_id)
            if stage is None:
                continue
            key = (stage, s.item_id)
            if key in seen:
                continue
            seen.add(key)
        by_stage.setdefault(stage, []).append(int(s.score or 0))
    out: Dict[int, int] = {}
    for stage, scores in by_stage.items():
        n = item_counts.get(stage, len(scores)) or len(scores)
        # 未作答的题按 0 计入，防止只做一题就拿满分
        total = sum(scores) + 0 * max(0, n - len(scores))
        out[stage] = int(round(total / n)) if n else 0
    return out


async def _course_progress(
    db: AsyncSession, user_id: int, course_id: str, pack, *, with_evidence: bool = False
):
    """全课程进度：任务得分、能力向量、5C 匹配。

    先按学生所属班级裁剪课程包：这个班只上 10 个任务，进度就不该按 13 个算。
    `with_evidence=True` 时把逐题证据一并带回（内部用，5C 规划要拿它做同口径模拟），
    `/progress` 接口不会下发这个字段。
    """
    cls, policy = await policy_for_student(db, user_id, course_id)
    pack = pack_for_policy(pack, policy)
    # 与清单同一口径：没出题的任务不参与进度分母（否则永远差一个任务）
    pack = engine.pack_live(pack)
    res = await db.execute(
        select(TaskCompletion).where(
            TaskCompletion.user_id == user_id, TaskCompletion.course_id == course_id
        )
    )
    completions = {c.task_id: c for c in res.scalars().all()}
    task_scores = {tid: c.score for tid, c in completions.items()}

    # 能力引擎 v2（贝叶斯知识追踪）：逐题作答是证据，扣蒙对、算置信、衰减刷题。
    # 逐题记录缺失时 compute_mastery 自然退化为先验——新旧数据混存也安全。
    subs_all = (
        await db.execute(
            select(StageSubmission).where(
                StageSubmission.user_id == user_id,
                StageSubmission.course_id == course_id,
            )
        )
    ).scalars().all()
    evidence = engine.item_evidence(pack, subs_all)
    abilities = engine.compute_mastery(pack, evidence)
    # 三态：未测评维度 value=None / assessed=False，前端显示「未测评」而不是假分数。
    ability_states = engine.compute_mastery_states(pack, evidence)
    completed = set(completions)
    # "通过"（score >= PASS_SCORE）是解锁与闯关页显示的口径；completed_tasks 保持
    # "作答完成"口径不动 —— 排行榜 / 教师看板 / 能力分母不受影响。两者派生自同一
    # TaskCompletion 查询，同源同事务，无一致性窗口。
    passed = {tid for tid, c in completions.items() if engine.is_task_passed(c.score)}
    # 各任务逐阶段得分（口径与 submit_stage 的 _stage_scores_from 一致：未作答/答错按 0
    # 进分母、仅统计未 hidden 的题），闯关页据此隐藏被锁阶段。JSON 键统一为字符串。
    stage_scores_map = engine.stage_scores_by_task(pack, subs_all)
    data = {
        "completed_tasks": sorted(completed),
        "passed_tasks": sorted(passed),
        "task_scores": task_scores,
        "stage_scores": {
            tid: {str(no): sc for no, sc in m.items()} for tid, m in stage_scores_map.items()
        },
        "abilities": engine.ability_summary(pack, abilities),
        "ability_raw": abilities,
        "ability_states": ability_states,
        "progress": engine.level_progress(pack, completed),
        "stars": engine.total_stars(pack, completed, task_scores),
        "max_stars": engine.max_stars(pack),
        "reward_score": engine.total_reward_score(pack, completed, task_scores),
        "max_score": pack.max_score(),
    }
    locks = level_lock_map(pack, policy, completed, passed)
    if policy is not None:
        data["class_name"] = cls.name if cls else ""
        data["policy"] = policy_block(policy, cls)
    # 无条件下发（契约 C-PROGRESS-API@1）：教师 sequential=false 时为空表，前端缺失/空均视为全解锁
    data["level_locks"] = {str(k): v for k, v in locks.items()}
    # 仅内部调用（5C 规划）需要：逐题证据体量比进度本身大，不下发给 /progress
    if with_evidence:
        data["_evidence"] = evidence
    return data


# --------------------------------------------------------------------------
# 提交一个阶段
# --------------------------------------------------------------------------

@router.post("/{course_id}/{task_id}/stage/{stage}", summary="提交某个阶段的全部作答")
async def submit_stage(
    course_id: str,
    task_id: str,
    stage: int,
    body: StageSubmitRequest,
    current_user_id: int = Depends(get_current_user_id),
    me: CurrentUser = Depends(require_course_reader),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)

    # 班级投放策略兜底：时间窗 / 本班是否开放这个任务 / 阶段上限 / 顺序解锁。
    # 前端已经把这些显示成锁，这里再判一次 —— 否则旧 tab、手搓请求都能绕过去。
    _, policy = await assert_can_submit(db, current_user_id, course_id, pack, task_id, stage)

    # 判分与"任务通关"也必须按本班口径：这个班只做 2 个阶段，
    # 若仍按课程包的 3 个阶段算分母，学生做满也只有 67 分，永远通不了关。
    pack = pack_for_policy(pack, policy)
    stages = pack.stages.get(task_id) or []
    sd = next((s for s in stages if s.stage == stage), None)
    if sd is None:
        raise HTTPException(status_code=404, detail=f"任务 {task_id} 不存在阶段 {stage}")

    # 基础上下文（不含 item）——每题会派生一份带自己 item 的副本，
    # 避免跨题复用导致"用第一题的 payload 判所有题"。
    # runtime 让 sql_exec / code_run 能真正跑起来（未配置时插件自动降级）；
    # llm 让 short_answer 走 rubric 批改（LLM 不可用时 grade_rubric 内部会降级为关键词覆盖，
    # 绝不会因为"批改服务抖动"把学生的正确作答判成 0 分）。
    base_ctx = EvalContext(user_id=current_user_id, task_id=task_id, stage=stage,
                           course_id=course_id, pack=pack.model_dump(mode="json"),
                           db=db, runtime=get_runtime(), llm=get_llm())

    verdicts: List[Dict[str, Any]] = []
    # 变式题 id → (原题 id, 原题所在阶段)。学生这次答的是「备选」，成绩要记在原题名下，
    # 否则同一道题会多出一行、分母不变而分子变大，阶段分能算出 150 分。
    alias = variants.alias_map(pack)
    # 有备选的**原题**集合。答错后只允许换成备选再答，不许原地重交原题：
    # 解析已经给过了，改个选项再交就是穷举。前端有锁，但刷新页面/手搓请求能绕过，
    # 所以这里必须再拦一次（学生侧才拦，教师预览自测不拦）。
    origin_with_alt = {o for (o, _st) in alias.values()}
    existing_rows: Dict[str, Any] = {}
    if me.role == "student":
        _prior, _ = await _task_state(db, current_user_id, course_id, task_id)
        existing_rows = {s.item_id: s for s in _prior}
    #: 哪些原题有备选 —— 答错时告诉前端「下次进来这道题会换」，
    #: 前端据此关掉「原地重做」（否则学生不刷新、直接重交原题，防穷举就白做了）。
    has_alt = set(variants.variant_pool(pack))
    for item in sd.items:
        src = alias.get(item.id)
        if item.hidden and src is None:
            # 草稿/已删除的题不判分：学生清单里根本看不到它，拿到了 id 也不该能"提前刷分"。
            # 变式题自身也是 hidden —— 只有在 alias 里（即它确实是某道原题的备选）才放行。
            continue
        answer = _pick_answer(item.id, stage, body)
        if answer is NOT_SUBMITTED:
            # 本次未提交该题：保留历史记录，不重判、不覆盖
            continue

        # 防穷举兜底：这道原题上一轮已经答错、且它还有备选题 —— 拒绝原地重交。
        # 正常路径是前端把提交按钮换成「换个情境重做」，重拉清单后这里拿到的是变式题
        # （src 不为 None），不会被这条拦住。
        if (
            src is None
            and item.id in origin_with_alt
            and (prev := existing_rows.get(item.id)) is not None
            and not prev.is_correct
        ):
            raise HTTPException(
                status_code=409,
                detail="这道题已经记错并给出解析，不能原地重答；请点「重试本关」换同考点的变式题。",
            )

        item_dict = item.model_dump()
        item_ctx = replace(base_ctx, item=item_dict)
        verdict = await registry.evaluate(item_dict, answer, item_ctx)

        # 落库用**原题 id**（变式作答归到它名下）；判分用的是变式题的 payload，
        # 所以"换成另一道题"这件事对得分是真实生效的，不是换个皮。
        stored_id = src[0] if src else item.id
        detail = dict(verdict.detail or {})
        if src:
            detail["variant_item_id"] = item.id
            detail["variant_of"] = src[0]

        # 落库：原子 upsert。
        # 旧写法是"先 SELECT 再 INSERT/UPDATE"，同一学生并发重复提交时两个请求
        # 都会看到 None 而同时 INSERT，后到的那个撞 uq_submission_item → 500。
        # 改成 ON CONFLICT DO UPDATE 后是单条语句，天然幂等。
        now = datetime.utcnow()
        ins = pg_insert(StageSubmission).values(
            user_id=current_user_id, course_id=course_id, task_id=task_id,
            stage=stage, item_id=stored_id, item_type=item.type,
            attempt_count=1,
            answer_payload={"value": answer, **({"variant_item_id": item.id} if src else {})},
            score=verdict.score,
            is_correct=verdict.correct,
            feedback=verdict.feedback,
            detail=detail,
            elapsed_ms=body.elapsed_ms,
            updated_at=now,
        )
        ins = ins.on_conflict_do_update(
            constraint="uq_submission_item",
            set_={
                "attempt_count": StageSubmission.attempt_count + 1,
                "answer_payload": ins.excluded.answer_payload,
                "score": ins.excluded.score,
                "is_correct": ins.excluded.is_correct,
                "feedback": ins.excluded.feedback,
                "detail": ins.excluded.detail,
                "elapsed_ms": ins.excluded.elapsed_ms,
                "updated_at": ins.excluded.updated_at,
            },
        )
        await db.execute(ins)

        verdicts.append(
            {
                # 回给前端的 item_id 必须是**它这一轮实际渲染的题目 id**，
                # 否则前端 find(v => v.item_id === item.id) 匹配不上，
                # 「已作答」计数和阶段完成弹窗都会失效。
                "item_id": item.id,
                "stored_item_id": stored_id,
                "type": item.type,
                "correct": verdict.correct,
                "score": verdict.score,
                "feedback": verdict.feedback,
                "breakdown": verdict.breakdown,
                "detail": detail,
                # 这道题还有没有备选：答错时前端用它决定"能不能原地重做"。
                # 有备选 → 重做的是同一道题 = 照抄答案，必须换成刷新后拿变式。
                "has_variant": stored_id in has_alt,
            }
        )

    if not verdicts:
        raise HTTPException(status_code=422, detail="本次请求没有提交任何有效作答")

    await db.flush()
    # ⚠️ upsert 走的是 Core 语句，ORM 的 identity map 里还留着这道题的**旧对象**。
    # 不清掉的话紧接着的 _task_state() 会拿到改之前的 is_correct/score，
    # 于是"同一道题改了答案重交"时返回的阶段分和答对数永远是上一步的值
    # （实测：fill_blank 改对后 verdict.correct=True，stage_score 仍停在 80）。
    db.expire_all()

    stage_sc = engine.stage_score(verdicts)

    # 重算任务总分（基于全部阶段的已存作答）
    subs, completion = await _task_state(db, current_user_id, course_id, task_id)
    # 只把**已发布**的题算进阶段题数/完成判定，否则一个草稿题能让任务永远通不了关；
    # 整段都是草稿的阶段（老师刚批量出题、还没审）直接不算阶段 —— 否则学生交不出这一段的"作答过"，
    # 任务永远差一段，进度卡在 8/10 这种数字上。
    live_stages = [s for s in stages if any(not it.hidden for it in s.items)]
    item_counts = {s.stage: len([it for it in s.items if not it.hidden]) for s in live_stages}
    # 题目 id → 当前阶段（过滤掉 hidden 的题），让历史作答按"现在的题库"归段
    stage_of = {it.id: s.stage for s in live_stages for it in s.items if not it.hidden}
    stage_scores = _stage_scores_from(subs, item_counts, stage_of)

    # 阶段阶梯解锁守卫（全局默认，不依赖班级策略）：第一个 live 阶段永远开放，
    # 前一保留阶段 < PASS_SCORE 时后面的阶段拒绝作答。前端隐藏 tab 只是显示层，
    # 旧 tab / 手搓请求在这里被真正拦下。锁定判定只取决于目标阶段**之前**的阶段分，
    # 与本次提交无关，重复提交判定一致。学生侧才拦：教师预览自测没有作答记录，不拦。
    live_nos = [s.stage for s in live_stages]
    if me.role == "student" and stage in live_nos and live_nos.index(stage) > 0:
        # stage_locks 按"前一未锁保留阶段 <60 则其后全锁"逐级传递，未作答的阶段必须
        # 补 0 进表 —— 否则"基础没做过/没得分"会被漏判成"可直接进阶"。
        guard_scores = {s.stage: stage_scores.get(s.stage, 0) for s in live_stages}
        if stage in engine.stage_locks(pack, guard_scores):
            prev_pos = live_nos.index(stage) - 1
            prev_name = (
                STAGE_COMMON_NAMES[prev_pos]
                if prev_pos < len(STAGE_COMMON_NAMES)
                else f"第 {prev_pos + 1} 阶段"
            )
            # 本次 upsert 的 StageSubmission 一并回滚：被锁阶段的作答不产生任何写入
            await db.rollback()
            raise HTTPException(
                status_code=403,
                detail=f"上一阶段未达到 {engine.PASS_SCORE} 分，先通过「{prev_name}」再解锁后面的阶段",
            )
    # ⚠️ 前端是**逐题提交**（每次 body 只有一道题），verdicts 只含本次这一题。
    # 直接拿它当阶段分，会把"最后一题答对"显示成"本阶段 100 分"——
    # 前面做错的题被完全忽略，这就是"做错了还能 100 分"的原因。
    # 阶段分必须按该阶段**全部已存作答**重算（未作答/答错都按 0 进分母）。
    stage_sc = int(stage_scores.get(stage, stage_sc) or 0)
    # 弹窗要显示"答对 X / 共 Y 题"。错题数不能由前端会话里的 wrongItems 推
    # （它只记本次浏览器会话做错的题，历史错题不在其中，会算多）。
    # 以库里该阶段全部作答为准：没作答的题算未答对。
    stage_item_ids = {
        it.id for st in live_stages if st.stage == stage for it in st.items if not it.hidden
    }
    stage_correct = sum(
        1 for x in subs if x.item_id in stage_item_ids and bool(x.is_correct)
    )
    # 传真实阶段号：中间某段整段是草稿时阶段号会变成 0,2 这种不连续的，
    # 按"个数"取 range() 会把后一段的分直接丢掉。
    t_score = engine.task_score(stage_scores, [s.stage for s in live_stages])

    lv = pack.level_of(task_id)
    max_stars = lv.stars if lv else 1
    # 阶段"已完成"的判定：该阶段每一道题都**作答过**（而不是得分>0，
    # 否则学生答错就拿不到阶段完成、任务永远无法通关）
    attempted_stages = {s.stage for s in subs}
    answered_all = {
        st.stage: all(
            any(x.item_id == it.id for x in subs) for it in st.items if not it.hidden
        )
        for st in live_stages
    }
    all_stages_done = all(answered_all.values()) and len(attempted_stages & {s.stage for s in live_stages}) == len(live_stages)
    task_completed = False
    result_stars = int(completion.stars or 0) if completion else 0
    if all_stages_done:
        # "通过"是派生语义：全部阶段作答完且总分 ≥ PASS_SCORE 才算通过；
        # 未通过时完成记录照旧落库（真实分/星，max() 只增不减），任务保持
        # "未通过需重做"，学生可继续作答提分。
        task_completed = engine.is_task_passed(t_score)
        stars = engine.stars_for_score(t_score, max_stars)
        result_stars = max(result_stars, int(stars or 0))
        # 同 StageSubmission：完成记录也必须原子 upsert。
        # 同一阶段被并发提交到"全部作答完"时，两个请求都会看到 completion=None，
        # 后到的那个撞 uq_task_completion 直接 500。update 里的 max() 保持原有语义：
        # 分数/星级只增不减、attempts 累加、用时取最大值。
        ins = pg_insert(TaskCompletion).values(
            user_id=current_user_id, course_id=course_id, task_id=task_id,
            score=t_score, stars=stars, attempts=1,
            time_spent=int(body.elapsed_ms or 0) // 1000,
        )
        ins = ins.on_conflict_do_update(
            constraint="uq_task_completion",
            set_={
                "score": func.greatest(TaskCompletion.score, ins.excluded.score),
                "stars": func.greatest(TaskCompletion.stars, ins.excluded.stars),
                "attempts": TaskCompletion.attempts + 1,
                "time_spent": func.greatest(TaskCompletion.time_spent, ins.excluded.time_spent),
            },
        )
        await db.execute(ins)

    await db.commit()

    return {
        "task_id": task_id,
        "stage": stage,
        "verdicts": verdicts,
        "stage_score": stage_sc,
        "stage_correct": stage_correct,
        "stage_total": len(stage_item_ids),
        "task_score": t_score,
        "stage_scores": {str(k): v for k, v in stage_scores.items()},
        "task_completed": task_completed,
        "stars": result_stars,
        "max_stars": max_stars,
    }


# --------------------------------------------------------------------------
# 进度 / 能力 / 5C
# --------------------------------------------------------------------------

@router.get("/{course_id}/progress", summary="课程进度 + 能力向量")
async def get_progress(
    course_id: str,
    user_id: Optional[int] = Query(
        None, description="查看他人：仅教师/管理员，且学生须在本班；学生传他人一律 403"
    ),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    uid = await resolve_user_scope(user_id, me, db, course_id)
    return await _course_progress(db, uid, course_id, pack)


@router.get("/{course_id}/abilities", summary="能力雷达（仅维度与分值）")
async def get_abilities(
    course_id: str,
    user_id: Optional[int] = Query(None, description="查看他人：仅教师/管理员"),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    uid = await resolve_user_scope(user_id, me, db, course_id)
    data = await _course_progress(db, uid, course_id, pack)
    return {"dims": data["abilities"], "raw": data["ability_raw"]}


@router.get("/{course_id}/outcomes", summary="5C（课赛证研岗）匹配结果")
async def get_outcomes(
    course_id: str,
    user_id: Optional[int] = Query(None, description="查看他人：仅教师/管理员"),
    category: Optional[str] = Query(None, description="course|competition|certificate|research|position"),
    only_unlocked: bool = Query(False),
    limit: Optional[int] = Query(None),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    uid = await resolve_user_scope(user_id, me, db, course_id)
    data = await _course_progress(db, uid, course_id, pack, with_evidence=True)
    abilities = data["ability_raw"]
    # 5C 匹配也按本班口径算：本班没上的任务不该稀释门槛达成度
    _, policy = await policy_for_student(db, uid, course_id)
    pack = pack_for_policy(pack, policy)
    pack = engine.pack_live(pack)
    items = engine.rank_outcomes(
        pack,
        abilities,
        category,
        only_unlocked=only_unlocked,
        limit=limit,
        task_scores=data["task_scores"],
        # 补齐清单也用同一个掌握度引擎做模拟，避免"当前 55、补完 78"两套算法
        evidence=data.get("_evidence"),
    )
    categories = {
        cid: {
            **meta.model_dump(),
            "progress": engine.category_progress(pack, abilities, cid),
        }
        for cid, meta in pack.categories.items()
    }
    return {"abilities": abilities, "items": items, "categories": categories}


# --------------------------------------------------------------------------
# 错题再练：学生答错之后，拿同一考点的变式题再练一遍
#
# 设计要点：
#   - **只判分、不入账**：不写 stage_submissions、不动任务总分。
#     否则学生反复练同一道变式就能刷分，排行榜和 5C 达成度都会失真。
#   - 变式题（tags 含 variant）不进正常闯关序列（见 QuestionItem.hidden），
#     只有这里会把它们取出来。
# --------------------------------------------------------------------------

class PracticeEvalRequest(BaseModel):
    task_id: str
    stage: int
    item_id: str
    answer: Any = None
    elapsed_ms: int = 0


def _find_item(pack, item_id: str):
    """在整包里定位一道题 → (task_id, stage_def, item)。"""
    for tid, sts in (pack.stages or {}).items():
        for st in sts:
            for it in st.items:
                if it.id == item_id:
                    return tid, st, it
    return None, None, None


@router.get("/{course_id}/practice/pick", summary="错题再练：取一道同考点题（优先老师审过的变式）")
async def practice_pick(
    course_id: str,
    item_id: str = Query(..., description="学生刚做错的那道题的 id"),
    current_user_id: int = Depends(get_current_user_id),
    me: CurrentUser = Depends(require_course_reader),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    src_task, _src_stage, src = _find_item(pack, item_id)
    if src is None:
        raise HTTPException(status_code=404, detail=f"题目不存在：{item_id}")

    # 已经做对过的题不再推（练要练不会的）。
    # 变式题答对时成绩写在**原题**那一行、真实作答的题目 id 存在 detail.variant_item_id，
    # 两个都要算进 mastered，否则练过的变式会被反复推给同一个学生。
    rows = (
        await db.execute(
            select(StageSubmission.item_id, StageSubmission.detail).where(
                StageSubmission.user_id == current_user_id,
                StageSubmission.course_id == course_id,
                StageSubmission.is_correct.is_(True),
            )
        )
    ).all()
    mastered: set = set()
    for stored_id, detail in rows:
        mastered.add(stored_id)
        shown = (detail or {}).get("variant_item_id")
        if shown:
            mastered.add(shown)

    variants: List[tuple] = []
    siblings: List[tuple] = []
    for tid, sts in (pack.stages or {}).items():
        for st in sts:
            for it in st.items:
                # 变式题在这里要放行（它们对 hidden 是 True）；草稿/已删除才是真看不见
                if it.draft or it.deleted or it.id == item_id:
                    continue
                tags = it.tags or []
                if "variant" in tags and f"from:{item_id}" in tags:
                    variants.append((tid, st, it))
                elif tid == src_task and it.type == src.type:
                    siblings.append((tid, st, it))

    # 选择压力（适应度进化 R2）：同类题池按适应度降序选 —— healthy/untested 优先，
    # too_easy/too_hard 靠后；同分按 item_id 稳定排序。fitness 缺失（该题无作答记录）
    # 按 1.0 处理。fitness_map 查询异常时回退为空表，排序键退化为按 item_id 升序
    # （即旧的稳定排序行为），选题流程不会因统计查询抖动而失败。
    try:
        f_map: Dict[str, dict] = await fitness.fitness_map(db, course_id)
    except Exception:
        f_map = {}

    def _fitness_of(item_id: str) -> float:
        return float(f_map.get(item_id, {}).get("fitness", 1.0))

    for pool, kind in ((variants, "variant"), (siblings, "sibling")):
        if not pool:
            continue
        pool.sort(key=lambda x: (-_fitness_of(x[2].id), x[2].id))
        fresh = [x for x in pool if x[2].id not in mastered]
        tid, st, it = (fresh or pool)[0]
        return {
            "ok": True,
            "kind": kind,
            "task_id": tid,
            "stage": st.stage,
            "source_item_id": item_id,
            "item": it.model_dump(),
            "candidates": len(pool),
        }

    raise HTTPException(
        status_code=404,
        detail="这道题暂时没有同类题。可以让老师在题目编辑里点「变式」生成一道。",
    )


@router.post("/{course_id}/practice/eval", summary="错题再练：只判分不入账")
async def practice_eval(
    course_id: str,
    body: PracticeEvalRequest,
    current_user_id: int = Depends(get_current_user_id),
    me: CurrentUser = Depends(require_course_reader),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    _tid, _st, item = _find_item(pack, body.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"题目不存在：{body.item_id}")
    if item.draft or item.deleted:
        raise HTTPException(status_code=422, detail="这道题还没发布，不能练习")

    ctx = EvalContext(
        user_id=current_user_id, task_id=body.task_id, stage=body.stage,
        course_id=course_id, pack=pack.model_dump(mode="json"),
        db=db, runtime=get_runtime(), llm=get_llm(), item=item.model_dump(),
    )
    verdict = await registry.evaluate(item.model_dump(), body.answer, ctx)
    # 刻意不写库：练习不计分、不计入任务完成度
    return {
        "ok": True,
        "item_id": item.id,
        "correct": verdict.correct,
        "score": verdict.score,
        "feedback": verdict.feedback,
        "breakdown": verdict.breakdown,
        "detail": verdict.detail,
    }


@router.get("/{course_id}/fitness", summary="教师端：题目适应度统计（进化徽章数据源）")
async def get_fitness_stats(
    course_id: str,
    _: CurrentUser = Depends(require_course_teacher_view),
    db: AsyncSession = Depends(get_db),
):
    """题目适应度进化可视化（R3）：每题的作答次数/正确率/适应度/分带/建议。

    仅返回有作答记录的题（attempts ≥ 1，无记录的题前端按 untested 处理）；
    title/type/task_id/stage 从学科包补齐；按 fitness 升序（最需要关注的在前）。
    """
    pack = _load_pack(course_id)
    f_map = await fitness.fitness_map(db, course_id)
    items: List[Dict[str, Any]] = []
    for tid, sts in (pack.stages or {}).items():
        for st in sts:
            for it in st.items:
                row = f_map.get(it.id)
                if row is None:
                    continue
                items.append(
                    {
                        "item_id": it.id,
                        "task_id": tid,
                        "stage": st.stage,
                        "title": it.title,
                        "type": it.type,
                        **row,
                    }
                )
    # 同 fitness 时按 item_id 稳定排序，保证列表顺序可复现
    items.sort(key=lambda x: (x["fitness"], x["item_id"]))
    return {"min_attempts": fitness.MIN_ATTEMPTS, "items": items}


@router.get("/{course_id}/leaderboard", summary="课程排行榜（按学科包隔离）")
async def get_course_leaderboard(
    course_id: str,
    scope: str = Query("class", description="class=同班同学 | global=全站"),
    limit: int = Query(15, ge=1, le=100),
    user_id: Optional[int] = Query(None, description="已废弃：身份只来自 token，此参数被忽略"),
    current_user_id: int = Depends(get_optional_user_id),
    db: AsyncSession = Depends(get_db),
):
    """按学科包算的排行榜。

    旧接口 /leaderboard 把 15 个数据库任务的 id 写死在代码里，换学科包就不成立了；
    这里改成从 task_completions 按 course_id 聚合 —— 有多少个学科包就能有多少个榜。
    """
    pack = _load_pack(course_id)
    # "我是谁"只认 token。旧实现 `user_id or current_user_id` 意味着游客传一个
    # user_id 就能以该学生身份取 scope=class 的同班榜单（P0-2 的一个侧面）。
    uid = int(current_user_id or 0)
    total_tasks = len([t.id for lv in pack.levels for t in (lv.tasks or [])])

    rows = (
        await db.execute(
            select(
                TaskCompletion.user_id,
                TaskCompletion.task_id,
                TaskCompletion.score,
                TaskCompletion.stars,
            ).where(TaskCompletion.course_id == course_id)
        )
    ).all()
    # 带上每题得分：排行榜页要按学科包的关卡/任务画出逐题矩阵
    agg: Dict[int, Dict[str, Any]] = {}
    for row_uid, task_id, score, stars in rows:
        a = agg.setdefault(int(row_uid), {"completed": 0, "score": 0, "stars": 0, "task_scores": {}})
        a["completed"] += 1
        a["score"] += int(score or 0)
        a["stars"] += int(stars or 0)
        a["task_scores"][str(task_id)] = int(score or 0)

    students = (await db.execute(select(User).where(User.role == "student"))).scalars().all()
    if scope == "class" and uid:
        # 同班判定按**这门课**的选课记录算，而不是 User.class_name。
        # 学生可能在不同课程里进不同的班，用 class_name 会串班。
        my = (
            await db.execute(
                select(CourseEnrollment.class_id).where(
                    CourseEnrollment.user_id == uid,
                    CourseEnrollment.course_id == course_id,
                    CourseEnrollment.active.is_(True),
                )
            )
        ).first()
        my_class = int(my.class_id) if my and my.class_id else None
        if my_class:
            peer_ids = set(
                (await db.execute(
                    select(CourseEnrollment.user_id).where(
                        CourseEnrollment.course_id == course_id,
                        CourseEnrollment.class_id == my_class,
                        CourseEnrollment.active.is_(True),
                    )
                )).scalars().all()
            )
            peer_ids.add(uid)
            students = [s for s in students if s.id in peer_ids]
        else:
            me_row = next((s for s in students if s.id == uid), None)
            if me_row is not None and me_row.class_name:
                students = [s for s in students if s.class_name == me_row.class_name]

    ranked: List[Dict[str, Any]] = []
    for s in students:
        a = agg.get(s.id)
        # 有成绩的 + 我自己（哪怕还是 0 分）才上榜，避免全站一堆 0 分占满列表
        if not a and s.id != uid:
            continue
        a = a or {"completed": 0, "score": 0, "stars": 0, "task_scores": {}}
        ranked.append(
            {
                "user_id": s.id,
                "name": s.name or s.username or f"同学{s.id}",
                "class_name": s.class_name or "",
                "completed": a["completed"],
                "total": total_tasks,
                "stars": a["stars"],
                "score": a["score"],
                "task_scores": a.get("task_scores", {}),
                "is_me": s.id == uid,
            }
        )
    # 名次只认分数：原来先按「完成任务数」排，13/13 的人全挤在并列位，
    # 分数反而看不出差别。同分才退回完成数 / user_id 保证顺序稳定。
    ranked.sort(key=lambda r: (-r["score"], -r["completed"], r["user_id"]))
    for i, r in enumerate(ranked, 1):
        r["rank"] = i

    return {
        "scope": scope,
        "total_tasks": total_tasks,
        "total_students": len(ranked),
        "leaderboard": ranked[:limit],
        "me": next((r for r in ranked if r["is_me"]), None),
    }


@router.get("/{course_id}/{task_id}/state", summary="某任务的作答状态（用于断点续做）")
async def get_task_state(
    course_id: str,
    task_id: str,
    user_id: Optional[int] = Query(None, description="查看他人：仅教师/管理员"),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    pack = _load_pack(course_id)
    uid = await resolve_user_scope(user_id, me, db, course_id)
    subs, completion = await _task_state(db, uid, course_id, task_id)
    # 哪些原题还有备选：前端刷新后要靠它恢复「已记错 → 只能换题」的锁，
    # 否则一次 F5 锁就没了，学生回到原题原地重答（防穷举失效）。
    origin_with_alt = {o for (o, _st) in variants.alias_map(pack).values()}
    return {
        "task_id": task_id,
        "completed": completion is not None,
        "score": completion.score if completion else 0,
        "stars": completion.stars if completion else 0,
        "answers": [
            {
                "stage": s.stage,
                "item_id": s.item_id,
                # 这次作答**当时呈现给学生的**题目 id。平时等于 item_id；
                # 学生答的是变式题时是变式 id（库里仍归原题）。前端拿它判断
                # "这一轮看到的题答过没有"，不看它会导致重进页面后已作答状态丢失。
                "shown_item_id": (s.detail or {}).get("variant_item_id") or s.item_id,
                "type": s.item_type,
                "answer": (s.answer_payload or {}).get("value"),
                "score": s.score,
                "is_correct": s.is_correct,
                "attempts": s.attempt_count,
                "has_variant": s.item_id in origin_with_alt,
            }
            for s in subs
        ],
    }


@router.delete("/{course_id}/{task_id}/state", summary="重置某任务的作答（让学生重做）")
async def reset_task_state(
    course_id: str,
    task_id: str,
    user_id: Optional[int] = Query(None, description="替他人重置：仅教师/管理员"),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    # 这是本条最危险的接口：旧实现 `uid = user_id or current_user_id` 允许任何学生
    # 用 ?user_id=<他人> 把别人的作答和通关记录全删掉，且无审计。现在必须过归属校验。
    uid = await resolve_user_scope(user_id, me, db, course_id)
    res = await db.execute(
        select(StageSubmission).where(
            StageSubmission.user_id == uid,
            StageSubmission.course_id == course_id,
            StageSubmission.task_id == task_id,
        )
    )
    for s in res.scalars().all():
        await db.delete(s)
    res2 = await db.execute(
        select(TaskCompletion).where(
            TaskCompletion.user_id == uid,
            TaskCompletion.course_id == course_id,
            TaskCompletion.task_id == task_id,
        )
    )
    for c in res2.scalars().all():
        await db.delete(c)
    await db.commit()
    return {"ok": True}
