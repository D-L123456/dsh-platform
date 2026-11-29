"""课程中心接口：选课中心（catalog）+ 我的课程（me）。

为什么单独一层：`/courses/` 原来是"全站学科包列表"，学生和老师看到的完全一样。
改造后职责拆开：

- `GET /catalog/courses`  —— 选课中心：别人发布的课程摘要（不含题目内容）
- `GET /me/courses`       —— 我的课程：我创建的 + 我选的（带进度）
- `POST/DELETE /me/courses/{id}` —— 老师把课程加入/移出自己的列表
"""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import get_course, require_course_row
from app.core.database import get_db
from app.core.deps import CurrentUser, current_user
from app.models.learning import CourseEnrollment, TaskCompletion
from app.services.course_center import (
    catalog_courses,
    enrollments_of,
    visible_courses,
)

catalog_router = APIRouter()
me_router = APIRouter()


async def _progress_of(db: AsyncSession, user_id: int) -> Dict[str, Dict[str, Any]]:
    rows = (
        await db.execute(
            select(
                TaskCompletion.course_id,
                func.count(TaskCompletion.id),
                func.avg(TaskCompletion.score),
            )
            .where(TaskCompletion.user_id == user_id)
            .group_by(TaskCompletion.course_id)
        )
    ).all()
    return {
        r[0]: {"done": int(r[1] or 0), "avg_score": round(float(r[2] or 0), 1)}
        for r in rows
    }


# --------------------------------------------------------------------------
# 选课中心
# --------------------------------------------------------------------------

@catalog_router.get("/courses", summary="选课中心：别人发布的课程")
async def list_catalog(
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    return {"courses": await catalog_courses(db, me)}


# --------------------------------------------------------------------------
# 我的课程
# --------------------------------------------------------------------------

@me_router.get("/courses", summary="我的课程（老师：创建的+选的；学生：已选的）")
async def list_my_courses(
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    courses = await visible_courses(db, me)
    progress = await _progress_of(db, me.id)
    for c in courses:
        p = progress.get(c["id"]) or {}
        done = int(p.get("done") or 0)
        total = int((c.get("stats") or {}).get("tasks") or 0)
        c["tasks_completed"] = done
        c["avg_score"] = p.get("avg_score") or 0
        c["progress_percent"] = int(round(100 * done / total)) if total else 0
    return {"user_id": me.id, "role": me.role, "count": len(courses), "courses": courses}


@me_router.post("/courses/{course_id}", summary="把课程加入我的课程（老师选课）")
async def add_to_my_courses(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    course = await require_course_row(db, course_id)
    if not me.is_teacher:
        raise HTTPException(status_code=403, detail="学生请使用选课接口 /enrollments/{course_id}")
    if course.owner_id == me.id:
        raise HTTPException(status_code=409, detail="这是你自己创建的课程")
    if course.status != "published":
        raise HTTPException(status_code=409, detail="该课程尚未发布，暂不可选")

    row = (
        await db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.user_id == me.id,
                CourseEnrollment.course_id == course_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = CourseEnrollment(user_id=me.id, course_id=course_id, role="teacher", active=True)
        db.add(row)
    else:
        row.active = True
        row.role = "teacher"
    await db.commit()
    return {"ok": True, "course_id": course_id, "role": "teacher"}


@me_router.delete("/courses/{course_id}", summary="移出我的课程（软删除，保留学习记录）")
async def remove_from_my_courses(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    course = await get_course(db, course_id)
    if course is not None and course.owner_id == me.id:
        raise HTTPException(status_code=409, detail="自己创建的课程不能移出，如需下架请归档")
    row = (
        await db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.user_id == me.id,
                CourseEnrollment.course_id == course_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="你还没有加入这门课程")
    row.active = False
    await db.commit()
    return {"ok": True, "course_id": course_id}
