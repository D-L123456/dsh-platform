"""课程中心：我的课程 / 选课中心的数据组装。

职责边界：
- 这里只做**可见性过滤 + 摘要拼装**，不碰课程内容（内容归 PackStore）。
- 可见性规则集中 `app/core/access.py`，本模块只调用。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import SCOPE_CONTENT_EDIT, SCOPE_CONTENT_READ, has_grant
from app.core.deps import CurrentUser
from app.models.base import User
from app.models.course import Course
from app.models.learning import CourseEnrollment
from app.services.packs import get_store


def _summaries() -> Dict[str, Dict[str, Any]]:
    """一次性读出全部学科包摘要，按 id 建索引。

    学科包数量是个位数，逐个 load 也能跑，但一次性读过可以让下面的过滤循环
    不再重复解析 YAML。
    """
    try:
        rows = get_store().list_summaries()
    except Exception:  # noqa: BLE001 - 包目录异常不应让整个接口 500
        return {}
    return {r["id"]: r for r in rows if r.get("id") and not r.get("error")}


async def _enrolled_counts(db: AsyncSession) -> Dict[str, int]:
    """每门课的选课人数（active）——一次 group by 聚合，避免在循环里逐课查库。

    课程卡片上的「学生 N」就取这个值；原来前端读 `students_count`，
    后端压根没返回过这个字段，所以永远显示「—」。
    """
    rows = (
        await db.execute(
            select(CourseEnrollment.course_id, func.count())
            .where(CourseEnrollment.active.is_(True))
            .group_by(CourseEnrollment.course_id)
        )
    ).all()
    return {cid: int(n) for cid, n in rows}


async def enrollments_of(db: AsyncSession, user_id: int) -> Dict[str, str]:
    """user_id → {course_id: role}（仅 active）。"""
    rows = (
        await db.execute(
            select(CourseEnrollment.course_id, CourseEnrollment.role).where(
                CourseEnrollment.user_id == user_id,
                CourseEnrollment.active.is_(True),
            )
        )
    ).all()
    return {r.course_id: (r.role or "student") for r in rows}


async def owned_ids(db: AsyncSession, user_id: int) -> List[str]:
    rows = (
        await db.execute(
            select(Course.id).where(Course.owner_id == user_id).order_by(Course.created_at)
        )
    ).all()
    return [r.id for r in rows]


async def _owner_names(db: AsyncSession) -> Dict[str, str]:
    rows = (
        await db.execute(select(Course.id, User.name).join(User, User.id == Course.owner_id))
    ).all()
    return {r.id: (r.name or "") for r in rows}


async def _status_map(db: AsyncSession) -> Dict[str, str]:
    """课程发布状态：教师端课程列表要显示「草稿 / 已发布 / 已下架」。

    发布状态只影响选课中心的可见性与自由选课，班级码入班不受影响。
    """
    rows = (await db.execute(select(Course.id, Course.status))).all()
    return {r.id: (r.status or "published") for r in rows}


async def visible_courses(db: AsyncSession, user: CurrentUser) -> List[Dict[str, Any]]:
    """我能看到的课程：admin 全部；其他人 = 我创建的 + 我选的 + 被授权的。"""
    enrolled = await enrollments_of(db, user.id)
    owned = await owned_ids(db, user.id)
    owner_names = await _owner_names(db)
    statuses = await _status_map(db)
    summaries = _summaries()
    counts = await _enrolled_counts(db)

    if user.role == "admin":
        ids = list(summaries.keys())
    else:
        ids = list(owned)
        # 我选的课（学生选课 / 老师选课）一定要出现在"我的课程"里
        for cid in enrolled:
            if cid not in ids:
                ids.append(cid)
        for cid in summaries.keys():
            if cid in ids or cid in enrolled:
                continue
            # 被授权但没选课的课程也要出现在"我的课程"，否则授权了却找不到入口
            if (await has_grant(user.id, cid, SCOPE_CONTENT_EDIT, db)
                    or await has_grant(user.id, cid, SCOPE_CONTENT_READ, db)):
                ids.append(cid)

    out: List[Dict[str, Any]] = []
    for cid in ids:
        s = summaries.get(cid)
        if s is None:      # 包文件被删了，如实跳过
            continue
        s = dict(s)
        s["owned"] = cid in owned or user.role == "admin"
        s["enrolled"] = cid in enrolled
        s["enrolled_role"] = enrolled.get(cid)
        s["teacher_name"] = owner_names.get(cid, "")
        # 包文件在但 courses 表没登记时按已发布兜底（历史包走 registry 登记即 published）
        s["status"] = statuses.get(cid, "published")
        # stats 里补上学生数（前端卡片「学生 N」用）
        stats = dict(s.get("stats") or {})
        stats["students"] = counts.get(cid, 0)
        s["stats"] = stats
        out.append(s)
    return out


async def catalog_courses(db: AsyncSession, user: CurrentUser) -> List[Dict[str, Any]]:
    """选课中心：只列 published，且排除"我自己创建的"。"""
    enrolled = await enrollments_of(db, user.id)
    owned = set(await owned_ids(db, user.id))
    owner_names = await _owner_names(db)
    summaries = _summaries()

    rows = (
        await db.execute(
            select(Course.id).where(Course.status == "published").order_by(Course.created_at)
        )
    ).scalars().all()

    out: List[Dict[str, Any]] = []
    for cid in rows:
        if cid in owned:
            continue          # 自己的课不放在选课中心，避免自我选课
        s = summaries.get(cid)
        if s is None:
            continue
        s = dict(s)
        s["owned"] = False
        s["enrolled"] = cid in enrolled
        s["enrolled_role"] = enrolled.get(cid)
        s["teacher_name"] = owner_names.get(cid, "")
        out.append(s)
    return out
