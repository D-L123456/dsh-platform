from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import List, Optional
from pydantic import BaseModel
from app.core.database import get_db
from app.core.deps import CurrentUser, current_user
from app.models.base import User, UserTask, Task
from app.schemas.user import UserResponse, UserUpdate, UserStats
from datetime import date

router = APIRouter()


def _assert_self_or_admin(me: CurrentUser, user_id: int) -> None:
    """自助接口只允许操作本人账号；admin 可代管。

    这些接口原先无任何鉴权，任意人可读/改/重置他人账号（IDOR）。前端全部以
    登录者自身 id 调用，教师查看学生走 admin 学情接口而非这里，故收紧到本人+admin
    不影响既有流程。
    """
    if me.id != user_id and me.role != "admin":
        raise HTTPException(status_code=403, detail="无权访问他人账号")


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(user_id: int, me: CurrentUser = Depends(current_user), db: AsyncSession = Depends(get_db)):
    _assert_self_or_admin(me, user_id)
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(user_id: int, user_update: UserUpdate, me: CurrentUser = Depends(current_user), db: AsyncSession = Depends(get_db)):
    _assert_self_or_admin(me, user_id)
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    update_data = user_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

    await db.commit()
    await db.refresh(user)
    return user


@router.post("/{user_id}/reset")
async def reset_progress(user_id: int, me: CurrentUser = Depends(current_user), db: AsyncSession = Depends(get_db)):
    _assert_self_or_admin(me, user_id)
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    await db.execute(select(UserTask).where(UserTask.user_id == user_id).delete())

    user.progress = 0
    user.stars = 0
    user.total_study_time = 0
    user.consecutive_days = 0
    user.last_study_date = None

    await db.commit()
    return {"message": "进度已重置"}


@router.get("/{user_id}/stats", response_model=UserStats)
async def get_user_stats(user_id: int, me: CurrentUser = Depends(current_user), db: AsyncSession = Depends(get_db)):
    _assert_self_or_admin(me, user_id)
    completed_tasks = await db.execute(
        select(func.count(UserTask.id)).where(UserTask.user_id == user_id)
    )
    completed_count = completed_tasks.scalar() or 0

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    return UserStats(
        total_study_time=user.total_study_time if user else 0,
        consecutive_days=user.consecutive_days if user else 0,
        completed_tasks=completed_count,
        achievements_count=0
    )


class UserPrefs(BaseModel):
    sql_exec_count: Optional[int] = None
    growth_data: Optional[str] = None
    ai_recommend_cache: Optional[str] = None
    ai_name: Optional[str] = None
    ai_avatar: Optional[str] = None
    guide_done: Optional[bool] = None


@router.get("/{user_id}/prefs")
async def get_user_prefs(user_id: int, me: CurrentUser = Depends(current_user), db: AsyncSession = Depends(get_db)):
    _assert_self_or_admin(me, user_id)
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return {
        "sql_exec_count": user.sql_exec_count or 0,
        "growth_data": user.growth_data or "[]",
        "ai_recommend_cache": user.ai_recommend_cache or "",
        "ai_name": user.ai_name or "AI 学习助手",
        "ai_avatar": user.ai_avatar or "/ai-avatar.png",
        "guide_done": user.guide_done or False,
    }


@router.put("/{user_id}/prefs")
async def update_user_prefs(user_id: int, prefs: UserPrefs, me: CurrentUser = Depends(current_user), db: AsyncSession = Depends(get_db)):
    _assert_self_or_admin(me, user_id)
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    update_data = prefs.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return {"message": "偏好已更新"}