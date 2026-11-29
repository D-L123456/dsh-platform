"""统一的身份与权限依赖。

为什么单独一层：旧代码里「我是谁」有两个来源 —— JWT 里的 user_id，**以及请求
参数里的 user_id / teacher_id**。后者等于让任何人冒充任何人（审查报告 P0-2、P0-4）。

本模块的两条约定：
1. 身份只来自 token；请求参数里的 user_id 只能当"想看谁"，且必须经过
   `resolve_user_scope()` 的归属校验，不能直接拿去查库。
2. 角色以**数据库**为准，不用 token 里的 role。否则管理员把人降权/删号后，
   旧 token 在有效期内仍能继续用（P1-11）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token_full
from app.models.base import Class, ClassMember, User

#: 视同教师的管理角色
TEACHER_ROLES = ("teacher", "admin")

#: 用 auto_error=False：缺 token 时自己抛 401 而不是 FastAPI 默认的 403，
#: 否则"未登录"和"权限不足"在客户端没法区分。
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    """当前请求的身份。role 来自数据库，不是 token。"""

    id: int
    role: str
    name: str

    @property
    def is_teacher(self) -> bool:
        return self.role in TEACHER_ROLES


async def current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    """解析登录身份。未登录 → 401；用户已删除 → 401。"""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="需要登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id, _ignored_role, tv = decode_token_full(credentials.credentials)
    row = (
        await db.execute(
            select(User.id, User.role, User.name, User.token_version).where(User.id == user_id)
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # 会话版本不匹配 = 改过密码或被强制下线，旧 token 立即作废
    if int(row.token_version or 0) != int(tv or 0):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录已失效，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return CurrentUser(id=row.id, role=row.role or "student", name=row.name or "")


def require_roles(*roles: str):
    """控制器级角色门禁：`Depends(require_roles("teacher", "admin"))`。"""

    async def _dep(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="权限不足")
        return user

    return _dep


async def teacher_teaches(db: AsyncSession, teacher_id: int, student_id: int) -> bool:
    """teacher 是否带这个学生（该学生加入了 teacher 名下的任一班级）。"""
    if teacher_id == student_id:
        return True
    row = await db.execute(
        select(ClassMember.id)
        .join(Class, Class.id == ClassMember.class_id)
        .where(Class.teacher_id == teacher_id, ClassMember.user_id == student_id)
        .limit(1)
    )
    return row.first() is not None


async def resolve_user_scope(
    requested: Optional[int],
    user: CurrentUser,
    db: AsyncSession,
    course_id: str = "",
) -> int:
    """把「想看谁的数据」解析成一个确定的 user_id。

    - 不传 / 传自己 → 用自己
    - teacher → 需要在这门课上有权限（own / 授权 / 本班授课）
    - admin → 不限
    - 学生 → 403（不再静默降级成自己，否则前端传错参数会被掩盖成"数据丢了"）

    `course_id` 是必知的维度：旧实现只判断"学生在我的班里"，于是老师能看到
    该学生**所有课程**的数据（包括别人建的课）。现在必须指定课程。
    """
    if requested is None or int(requested) == user.id:
        return user.id
    if user.role == "admin":
        return int(requested)
    if user.role == "teacher":
        if not course_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="缺少 course_id，无法判断课程级的查看权限",
            )
        from app.core.access import can_view_student_data

        if await can_view_student_data(user, course_id, int(requested), db):
            return int(requested)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="你在这门课上没有查看该学生数据的权限",
        )
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权查看他人数据")
