"""班级内容投放策略：同一份课程包，按班决定「上哪些、什么时候上、上到什么难度」。

为什么需要这一层
----------------
课程包（packs/<id>.yaml）是内容的**唯一真源**，一门课只有一个版本。但真实教学里
同一年级常有快慢班、不同进度、不同作业量。如果给每个班复制一份课程包，老师改一道题
就要改 N 份，且学生的历史作答、能力图谱全会对不上。

所以班级只存**覆盖规则**（class_content_policies），读取时套在课程包上：

    课程包 YAML（唯一真源） + 班级策略（差异） → 该班学生看到的内容

规则分三类，和教师端「动态调整内容」的三个分区一一对应：
  1. 开放内容     hidden_levels / hidden_tasks
  2. 节奏与解锁   open_at / due_at / sequential
  3. 差异化难度   stage_limit（做几个阶段）/ items_per_stage（每阶段几道题）

服务端在**两处**执行同一套规则：
  - `apply_to_manifest()`：学生拿到的清单已经过滤/裁剪（看不到 ≠ 能做）；
  - `assert_can_submit()`：即使拿着旧清单/直接调接口，也过不了时间窗、顺序解锁与难度限制。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Class, ClassMember
from app.models.course import ClassContentPolicy
from app.models.learning import CourseEnrollment, TaskCompletion
from app.services import learning as engine

#: 难度档位 → 每个任务保留几个阶段。课程包的 stage 从 0 开始（基础/进阶/挑战）。
STAGE_LABELS = {1: "基础（只做第一阶段）", 2: "标准（基础 + 进阶）", 3: "挑战（全部阶段）"}


def _iso(v: Optional[datetime]) -> Optional[str]:
    return v.isoformat() + "Z" if v else None


def parse_dt(value: Any) -> Optional[datetime]:
    """把前端传来的 ISO 时间统一成 **naive UTC**。

    库里所有时间都是 `datetime.utcnow()` 写的 naive UTC；如果这里存了带时区的
    本地时间，"开放时间"会整体偏移 8 小时 —— 老师设 08:00，学生 16:00 才看到。
    """
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"时间格式不对：{value}") from exc
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _fmt(dt: Optional[datetime]) -> str:
    if not dt:
        return ""
    return dt.strftime("%Y-%m-%d %H:%M")


def serialize(policy: Optional[ClassContentPolicy], cls: Optional[Class] = None) -> Dict[str, Any]:
    """统一的对外结构：没有策略时也返回一份"全放开"的默认值，前端不必判空。"""
    return {
        "class_id": policy.class_id if policy else (cls.id if cls else None),
        "class_name": cls.name if cls else "",
        "course_id": policy.course_id if policy else (cls.course_id if cls else None),
        "hidden_levels": list(policy.hidden_levels or []) if policy else [],
        "hidden_tasks": list(policy.hidden_tasks or []) if policy else [],
        "open_at": _iso(policy.open_at) if policy else None,
        "due_at": _iso(policy.due_at) if policy else None,
        "sequential": bool(policy.sequential) if policy else False,
        "stage_limit": policy.stage_limit if policy else None,
        "stage_limit_label": STAGE_LABELS.get(policy.stage_limit) if policy and policy.stage_limit else "",
        "items_per_stage": policy.items_per_stage if policy else None,
        "updated_at": _iso(policy.updated_at) if policy else None,
        "is_default": policy is None,
    }


async def get_policy(db: AsyncSession, class_id: int) -> Optional[ClassContentPolicy]:
    return (
        await db.execute(select(ClassContentPolicy).where(ClassContentPolicy.class_id == class_id))
    ).scalar_one_or_none()


async def policy_for_student(
    db: AsyncSession, user_id: int, course_id: str
) -> Tuple[Optional[Class], Optional[ClassContentPolicy]]:
    """学生在这门课里属于哪个班、这个班有什么策略。

    班级归属以选课记录上的 class_id 为准（入班时写入）；老数据没有这个字段时
    再退回 class_members 关联，避免升级后老班级的学生突然"没有班"、策略不生效。
    """
    enr = (
        await db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.user_id == user_id,
                CourseEnrollment.course_id == course_id,
                CourseEnrollment.active == True,  # noqa: E712 - SQLAlchemy 表达式
            )
        )
    ).scalars().first()
    class_id = enr.class_id if enr else None

    if not class_id:
        class_id = (
            await db.execute(
                select(ClassMember.class_id)
                .join(Class, Class.id == ClassMember.class_id)
                .where(ClassMember.user_id == user_id, Class.course_id == course_id)
                .limit(1)
            )
        ).scalar_one_or_none()

    if not class_id:
        return None, None
    cls = (await db.execute(select(Class).where(Class.id == class_id))).scalar_one_or_none()
    if not cls or (cls.course_id and cls.course_id != course_id):
        return None, None
    return cls, await get_policy(db, class_id)


def visible_outline(pack, policy: Optional[ClassContentPolicy]) -> List[Dict[str, Any]]:
    """按策略裁剪后的关卡/任务大纲（不含题目）。前端画勾选树、后端算顺序解锁都用它。"""
    hidden_lv = set(policy.hidden_levels or []) if policy else set()
    hidden_tk = set(policy.hidden_tasks or []) if policy else set()
    outline: List[Dict[str, Any]] = []
    for lv in pack.levels:
        if lv.lv in hidden_lv:
            continue
        tasks = [
            {"id": t.id, "name": t.name, "estimate_minutes": t.estimate_minutes}
            for t in lv.tasks
            if t.id not in hidden_tk
        ]
        if not tasks:
            continue
        outline.append({"lv": lv.lv, "title": lv.title, "tasks": tasks})
    return outline


def window_error(policy: Optional[ClassContentPolicy], now: Optional[datetime] = None) -> str:
    """时间窗校验。返回空串表示可以作答。"""
    if not policy:
        return ""
    now = now or datetime.utcnow()
    if policy.open_at and now < policy.open_at:
        return f"本班内容将于 {_fmt(policy.open_at)} 开放"
    if policy.due_at and now > policy.due_at:
        return f"本班本轮内容已于 {_fmt(policy.due_at)} 截止"
    return ""


def pack_for_policy(pack, policy: Optional[ClassContentPolicy]):
    """把策略套在课程包上，返回**这门班看到的课程包**。

    统一在 Pack 层裁剪，而不是只改清单 dict：进度、星级、题数、能力分母
    全都走 pack，任何一处漏裁都会出现"这班只有 10 个任务，进度却按 13 个算"。
    """
    if policy is None:
        return pack

    hidden_lv = set(policy.hidden_levels or [])
    hidden_tk = set(policy.hidden_tasks or [])
    stage_limit = policy.stage_limit or None
    per_stage = policy.items_per_stage or None

    levels = []
    for lv in pack.levels:
        if lv.lv in hidden_lv:
            continue
        tasks = [t for t in lv.tasks if t.id not in hidden_tk]
        if not tasks:
            continue
        levels.append(lv.model_copy(update={"tasks": tasks}))

    visible_tasks = {t.id for lv in levels for t in lv.tasks}
    stages = {}
    for tid, sts in pack.stages.items():
        if tid not in visible_tasks:
            continue
        kept = []
        for st in sts:
            if stage_limit and int(st.stage) >= stage_limit:
                continue
            copy = st.model_copy(deep=True)
            if per_stage:
                copy.items = copy.items[:per_stage]
            if not copy.items:
                continue
            kept.append(copy)
        if kept:
            stages[tid] = kept

    return pack.model_copy(update={"levels": levels, "stages": stages})


def policy_block(
    policy: Optional[ClassContentPolicy], cls: Optional[Class]
) -> Dict[str, Any]:
    """下发给学生的投放摘要（不含 hidden_* 明细）。"""
    if policy is None:
        return {
            "class_id": cls.id if cls else None,
            "class_name": cls.name if cls else "",
            "open_at": None, "due_at": None, "sequential": False,
            "stage_limit": None, "stage_limit_label": "", "items_per_stage": None,
            "locked": False, "lock_reason": "",
        }
    reason = window_error(policy)
    return {
        "class_id": policy.class_id,
        "class_name": cls.name if cls else "",
        "open_at": _iso(policy.open_at),
        "due_at": _iso(policy.due_at),
        "sequential": bool(policy.sequential),
        "stage_limit": policy.stage_limit,
        "stage_limit_label": STAGE_LABELS.get(policy.stage_limit, "") if policy.stage_limit else "",
        "items_per_stage": policy.items_per_stage,
        "locked": bool(reason),
        "lock_reason": reason,
    }


async def assert_can_submit(
    db: AsyncSession,
    user_id: int,
    course_id: str,
    pack,
    task_id: str,
    stage: int,
) -> Tuple[Optional[Class], Optional[ClassContentPolicy]]:
    """提交前的兜底：时间窗、任务是否开放、阶段上限、顺序解锁。

    前端会把锁显示成"未解锁"，但那只是提示；真正的判定在这里 ——
    否则学生从旧 tab、直接构造请求都能绕过。
    """
    cls, policy = await policy_for_student(db, user_id, course_id)
    if policy is None:
        return None, None

    err = window_error(policy)
    if err:
        raise HTTPException(status_code=403, detail=err)

    hidden_tk = set(policy.hidden_tasks or [])
    hidden_lv = set(policy.hidden_levels or [])
    level_of = {t.id: lv.lv for lv in pack.levels for t in lv.tasks}
    if task_id in hidden_tk or level_of.get(task_id) in hidden_lv:
        raise HTTPException(status_code=403, detail="本班不开放这个任务")

    if policy.stage_limit and stage >= policy.stage_limit:
        raise HTTPException(status_code=403, detail="这个阶段不在本班本轮范围内")

    if not policy.sequential:
        # 必须返回 (cls, policy) 元组：调用方 submission.submit_stage 用
        # `_, policy = await assert_can_submit(...)` 解包，裸 return None 会 TypeError。
        return cls, policy

    # 顺序解锁：本关之前**所有可见关卡**都"通过"（score >= PASS_SCORE）才放行
    # （隐藏关卡不挡路）。判定用通过口径而非完成口径：做完不算过（R2）。
    cur_lv = level_of.get(task_id)
    if cur_lv is None:
        return cls, policy
    prev_tasks = [
        t.id
        for lv in pack.levels
        if lv.lv < cur_lv and lv.lv not in hidden_lv
        for t in lv.tasks
        if t.id not in hidden_tk
    ]
    if not prev_tasks:
        return cls, policy
    rows = (
        await db.execute(
            select(TaskCompletion.task_id, TaskCompletion.score).where(
                TaskCompletion.user_id == user_id,
                TaskCompletion.course_id == course_id,
                TaskCompletion.task_id.in_(prev_tasks),
            )
        )
    ).all()
    passed = {tid for tid, score in rows if engine.is_task_passed(score)}
    missing = [tid for tid in prev_tasks if tid not in passed]
    if missing:
        raise HTTPException(
            status_code=403,
            detail=f"本班按顺序解锁：请先完成第 {cur_lv - 1} 关（还差 {len(missing)} 个任务）",
        )
    return cls, policy


def level_lock_map(
    pack, policy: Optional[ClassContentPolicy], completed: set, passed: set
) -> Dict[int, bool]:
    """给 /progress 用的关卡锁状态：{lv: locked}。

    全局默认顺序解锁（R2）：上一关还有任一任务未**通过**（score >= PASS_SCORE）
    时，下一关起全部锁定——"做完"不再解锁。教师显式 `sequential=False`
    是唯一逃生门（返回 {} 全解锁）；无 policy 视为默认顺序解锁语义。

    `completed` 仅为兼容签名保留，不参与锁定判定——锁定唯一依据 `passed`。
    """
    if policy is not None and not bool(policy.sequential):
        return {}
    hidden_lv = set(policy.hidden_levels or []) if policy else set()
    hidden_tk = set(policy.hidden_tasks or []) if policy else set()
    locks: Dict[int, bool] = {}
    pending = False
    for lv in sorted(pack.levels, key=lambda x: x.lv):
        if lv.lv in hidden_lv:
            continue
        tasks = [t.id for t in lv.tasks if t.id not in hidden_tk]
        if not tasks:
            # 整关都被本班关掉了：它既不该出现在清单里，也不该在锁表里占一个键
            continue
        locks[lv.lv] = pending
        if any(t not in passed for t in tasks):
            pending = True
    return locks
