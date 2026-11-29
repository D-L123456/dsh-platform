"""班级成员关系（唯一写入入口）。

为什么单独抽出来：入班有两条路径 ——
1. `POST /classes/join`（学生直接输班级码）
2. `POST /enrollments/{course}` 带 class_code（选课弹窗里顺手进班）

两条路径各写各的，结果就是第 2 条只写了 `course_enrollments.class_id`、
没写 `class_members`，于是"本班授课老师"判定不出来（权限检查按 ClassMember 走）。
这里统一成一个幂等函数，两条路径都调它。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Class, ClassMember, User
from app.models.learning import CourseEnrollment


async def join_class(db: AsyncSession, user: User, cls: Class) -> bool:
    """把用户加入班级（幂等）。返回是否是本次新增。

    同时做两件同步：
    - `users.class_name`：老排行榜/学情按这个字段兜底
    - `course_enrollments`：入班即视为选修该班级绑定的课程
    """
    existing = (
        await db.execute(
            select(ClassMember).where(
                ClassMember.class_id == cls.id, ClassMember.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    created = existing is None
    if created:
        db.add(ClassMember(class_id=cls.id, user_id=user.id))

    user.class_name = cls.name

    if cls.course_id:
        enr = (
            await db.execute(
                select(CourseEnrollment).where(
                    CourseEnrollment.user_id == user.id,
                    CourseEnrollment.course_id == cls.course_id,
                )
            )
        ).scalar_one_or_none()
        if enr is None:
            db.add(CourseEnrollment(
                user_id=user.id, course_id=cls.course_id, role="student",
                active=True, source="class_code", class_id=cls.id,
            ))
        else:
            enr.active = True
            enr.class_id = cls.id
            enr.source = "class_code"

    return created
