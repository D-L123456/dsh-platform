"""课程归属登记与启动期结构对齐。

两件事：
1. `ensure_course_columns()` —— 给存量表补新列（`create_all` 不会 ALTER 已有表）。
2. `sync_courses()` —— 把 `packs/*.yaml` 同步进 `courses` 表。

为什么需要同步：课程内容一直在文件里，历史上没有"归属"这回事。上线本功能后，
每个包都必须有一条 courses 记录（带 owner），否则它就没人能编辑、也没人能看到。
归属优先级：环境变量 `COURSE_DEFAULT_OWNER` 指定的用户名 → 最早的 admin → 最早的 teacher。
"""
from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import User
from app.models.course import Course
from app.services.packs import PackError, get_store

logger = logging.getLogger(__name__)

#: 存量表需要补的列（幂等）
_COLUMN_DDL = (
    "ALTER TABLE classes ADD COLUMN IF NOT EXISTS course_id VARCHAR(64)",
    "ALTER TABLE course_enrollments ADD COLUMN IF NOT EXISTS source VARCHAR(16) DEFAULT 'self'",
    "ALTER TABLE course_enrollments ADD COLUMN IF NOT EXISTS class_id INTEGER",
)


async def ensure_course_columns(engine) -> None:
    """给存量表补列。失败只告警，不阻断启动。"""
    for ddl in _COLUMN_DDL:
        try:
            async with engine.begin() as conn:
                await conn.execute(text(ddl))
        except Exception as exc:  # noqa: BLE001
            logger.warning("补列失败（可忽略）：%s → %s", ddl, exc)


async def _fallback_owner(db: AsyncSession) -> Optional[int]:
    """没人指定时的兜底归属人。"""
    uname = (os.getenv("COURSE_DEFAULT_OWNER") or "").strip()
    if uname:
        row = (await db.execute(select(User.id).where(User.username == uname))).first()
        if row:
            return int(row.id)
        logger.warning("COURSE_DEFAULT_OWNER=%s 不存在，改用兜底规则", uname)
    for role in ("admin", "teacher"):
        row = (
            await db.execute(
                select(User.id).where(User.role == role).order_by(User.id).limit(1)
            )
        ).first()
        if row:
            return int(row.id)
    return None


async def sync_courses(db: AsyncSession, owner_hint: Optional[int] = None) -> Dict[str, Any]:
    """把学科包同步进 courses 表。

    - 缺记录 → 用兜底 owner 新建
    - 已有记录 → 只同步名称/方向（内容是 YAML 的真相，这里不覆盖 owner）
    - 返回报告：created / updated / orphan（没有 owner 可用，跳过的）
    """
    store = get_store()
    try:
        summaries = store.list_summaries()
    except Exception as exc:  # noqa: BLE001
        logger.warning("读取学科包失败，跳过课程归属同步：%s", exc)
        return {"created": [], "updated": [], "orphan": [], "error": str(exc)}

    owner_id = owner_hint if owner_hint is not None else await _fallback_owner(db)
    created, updated, orphan = [], [], []

    for s in summaries:
        cid = s.get("id")
        if not cid:
            continue
        name = s.get("name") or cid
        direction = s.get("direction") or ""
        course = (
            await db.execute(select(Course).where(Course.id == cid))
        ).scalar_one_or_none()

        if course is None:
            if owner_id is None:
                orphan.append(cid)
                continue
            db.add(Course(
                id=cid,
                owner_id=owner_id,
                name=name,
                direction=direction,
                status="published",
                source_path=f"packs/{cid}.yaml",
            ))
            created.append(cid)
        else:
            changed = False
            if course.name != name:
                course.name, changed = name, True
            if direction and course.direction != direction:
                course.direction, changed = direction, True
            if changed:
                updated.append(cid)

    await db.commit()
    if created or orphan:
        logger.info("课程归属同步：新建 %s 个 %s；无归属跳过 %s",
                    len(created), created, orphan)
    return {"created": created, "updated": updated, "orphan": orphan, "owner_id": owner_id}
