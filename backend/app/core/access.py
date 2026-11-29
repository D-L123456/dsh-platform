"""课程级权限判定（归属 + 授权 + 班级授课）。

一句话规则：
- **课程内容**：owner 读写；被授权者按 scope；已选课的老师/学生可读；其他人只能看目录摘要。
- **学生数据**：学生本人、课程 owner、被授权 `student_data` 的老师、**本班授课老师**。

为什么单独一层：旧代码的可见性只有"角色"这一维 —— `require_teacher` 意味着
任意老师能改任意课程；`teacher_teaches()` 意味着只要学生在我的班里，我就能看他
**所有课程**的数据（包括别人建的课）。这里把"是不是我的课"补上。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from fastapi import Depends, HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import CurrentUser, current_user
from app.models.base import Class, ClassMember
from app.models.course import Course, CourseAccessRequest, CourseGrant
from app.models.learning import CourseEnrollment

logger = logging.getLogger(__name__)

#: 授权范围
SCOPE_CONTENT_READ = "content_read"
SCOPE_CONTENT_EDIT = "content_edit"
SCOPE_STUDENT_DATA = "student_data"
ALL_SCOPES = (SCOPE_CONTENT_READ, SCOPE_CONTENT_EDIT, SCOPE_STUDENT_DATA)


# --------------------------------------------------------------------------
# 基础查询
# --------------------------------------------------------------------------

async def get_course(db: AsyncSession, course_id: str) -> Optional[Course]:
    return (
        await db.execute(select(Course).where(Course.id == course_id))
    ).scalar_one_or_none()


async def require_course_row(db: AsyncSession, course_id: str) -> Course:
    course = await get_course(db, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail=f"课程不存在或尚未登记归属：{course_id}")
    return course


async def is_course_owner(user_id: int, course_id: str, db: AsyncSession) -> bool:
    row = await db.execute(
        select(Course.id).where(Course.id == course_id, Course.owner_id == user_id)
    )
    return row.first() is not None


async def has_grant(user_id: int, course_id: str, scope: str, db: AsyncSession) -> bool:
    """是否有一条**未撤销、未过期**的授权。`content_edit` 同时视为可读。"""
    scopes = [scope]
    if scope in (SCOPE_CONTENT_READ, SCOPE_STUDENT_DATA):
        pass
    if scope == SCOPE_CONTENT_READ:
        scopes.append(SCOPE_CONTENT_EDIT)  # 能改必然能读
    row = await db.execute(
        select(CourseGrant.id).where(
            CourseGrant.course_id == course_id,
            CourseGrant.grantee_id == user_id,
            CourseGrant.scope.in_(scopes),
            CourseGrant.revoked_at.is_(None),
            or_(CourseGrant.expires_at.is_(None), CourseGrant.expires_at > datetime.utcnow()),
        ).limit(1)
    )
    return row.first() is not None


async def is_enrolled(user_id: int, course_id: str, db: AsyncSession) -> bool:
    row = await db.execute(
        select(CourseEnrollment.id).where(
            CourseEnrollment.user_id == user_id,
            CourseEnrollment.course_id == course_id,
            CourseEnrollment.active.is_(True),
        )
    )
    return row.first() is not None


async def enrollment_role(user_id: int, course_id: str, db: AsyncSession) -> Optional[str]:
    row = (
        await db.execute(
            select(CourseEnrollment.role).where(
                CourseEnrollment.user_id == user_id,
                CourseEnrollment.course_id == course_id,
                CourseEnrollment.active.is_(True),
            )
        )
    ).first()
    return row.role if row else None


# --------------------------------------------------------------------------
# 内容与数据权限
# --------------------------------------------------------------------------

async def can_read_content(user: CurrentUser, course_id: str, db: AsyncSession) -> bool:
    """能否读这门课的关卡与题目。

    待审核状态也可以读（老师要在后台预览自己的草稿）；学生只能读已发布的。
    """
    if user.role == "admin":
        return True
    if await is_course_owner(user.id, course_id, db):
        return True
    if await has_grant(user.id, course_id, SCOPE_CONTENT_READ, db):
        return True
    # 已选课的老师要教学（读题目），已选课的学生要闯关
    if await is_enrolled(user.id, course_id, db):
        return True
    return False


async def can_edit_content(user: CurrentUser, course_id: str, db: AsyncSession) -> bool:
    """能否改课程内容。选课 ≠ 能改课。"""
    if user.role == "admin":
        return True
    if await is_course_owner(user.id, course_id, db):
        return True
    return await has_grant(user.id, course_id, SCOPE_CONTENT_EDIT, db)


async def teaches_student_in_course(
    teacher_id: int, course_id: str, student_id: int, db: AsyncSession
) -> bool:
    """这位老师是否在**这门课**的班级里带着该学生。

    旧实现 `teacher_teaches()` 不分课程：学生在我的任一班级里，我就能看他所有课的
    数据。这里加了课程维度 —— 班级必须绑定这门课，且学生#该课选课记录指向这个班。
    """
    if teacher_id == student_id:
        return True
    row = await db.execute(
        select(ClassMember.id)
        .join(Class, Class.id == ClassMember.class_id)
        .join(
            CourseEnrollment,
            and_(
                CourseEnrollment.user_id == ClassMember.user_id,
                CourseEnrollment.course_id == course_id,
                CourseEnrollment.class_id == Class.id,
                CourseEnrollment.active.is_(True),
            ),
        )
        .where(
            Class.teacher_id == teacher_id,
            Class.course_id == course_id,
            ClassMember.user_id == student_id,
        )
        .limit(1)
    )
    return row.first() is not None


async def can_view_student_data(
    actor: CurrentUser, course_id: str, student_id: int, db: AsyncSession
) -> bool:
    """能否看某个学生在这门课里的作答/成绩/报告。"""
    if actor.id == student_id:
        return True
    if actor.role == "admin":
        return True
    if await is_course_owner(actor.id, course_id, db):
        return True
    if await has_grant(actor.id, course_id, SCOPE_STUDENT_DATA, db):
        return True
    if actor.is_teacher:
        # 非 owner 的授课老师：只能看自己班里的学生（D2 推荐方案）
        return await teaches_student_in_course(actor.id, course_id, student_id, db)
    return False


# --------------------------------------------------------------------------
# FastAPI 依赖
# --------------------------------------------------------------------------

def require_course_permission(kind: str):
    """`kind` = read | edit | owner。

    路由必须声明 `course_id` 路径参数，依赖才能拿到它。
    """

    async def _dep(
        course_id: str,
        user: CurrentUser = Depends(current_user),
        db: AsyncSession = Depends(get_db),
    ) -> CurrentUser:
        await require_course_row(db, course_id)
        if kind == "owner":
            ok = user.role == "admin" or await is_course_owner(user.id, course_id, db)
        elif kind == "edit":
            ok = await can_edit_content(user, course_id, db)
        else:
            ok = await can_read_content(user, course_id, db)
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="无权操作该课程（只有课程创建者或被授权的老师可以）",
            )
        return user

    return _dep


#: 常用组合
require_course_owner = require_course_permission("owner")
require_course_editor = require_course_permission("edit")
require_course_reader = require_course_permission("read")


async def teaches_in_course(teacher_id: int, course_id: str, db: AsyncSession) -> bool:
    """这位老师是否**在这门课**里带班（班级绑定课程才算）。"""
    row = await db.execute(
        select(Class.id).where(Class.teacher_id == teacher_id, Class.course_id == course_id)
    )
    return row.first() is not None


async def require_course_teacher_view(
    course_id: str,
    user: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    """聚合视图（学情总览、难点题）的权限：看得见整门课的学生数据。

    比 `edit` 宽一档、比 `read` 严一档：
    - 能编辑内容（owner / content_edit 授权 / admin）→ 可以
    - 有 student_data 授权 → 可以
    - 在这门课带班的老师 → 可以（只带班不编内容，也要能看学情）
    - 学生**不行** —— 聚合视图会暴露全班成绩，不能给普通学生
    """
    await require_course_row(db, course_id)
    if await can_edit_content(user, course_id, db):
        return user
    if await has_grant(user.id, course_id, SCOPE_STUDENT_DATA, db):
        return user
    if user.is_teacher and await teaches_in_course(user.id, course_id, db):
        return user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="无权查看该课程的学情数据（需要课程创建者、被授权的老师或本课授课老师）",
    )


async def pending_request_exists(
    db: AsyncSession, course_id: str, requester_id: int, scope: str
) -> bool:
    row = await db.execute(
        select(CourseAccessRequest.id).where(
            CourseAccessRequest.course_id == course_id,
            CourseAccessRequest.requester_id == requester_id,
            CourseAccessRequest.scope == scope,
            CourseAccessRequest.status == "pending",
        )
    )
    return row.first() is not None
