"""选课（多学科）接口。

平台支持多门学科后，用户与课程是多对多：一个学生可以同时学「数据库」与「离散数学」，
一位老师也可以带多门课。本接口负责这份关系（course_enrollments 表）。

设计：
- 选课只写关系，不做权限墙 —— 学生端 /play/{course} 不要求先选课（老师分享链接即可试玩），
  但「我的课程」据此排序与展示进度。
- 课程元信息/统计始终来自学科包本身（packs/*.yaml），本接口不重复存一份，避免两处不一致。
"""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.models.base import Class
from app.models.course import Course
from app.models.learning import CourseEnrollment, TaskCompletion
from app.services.packs import PackNotFound, get_store

router = APIRouter()


class EnrollBody(BaseModel):
    """选课请求。

    `class_code` 选填：带了就加入该班级（必须属于这门课）；不带就是**自主学习**。
    """

    class_code: str = ""


def _summary(course_id: str) -> Dict[str, Any]:
    try:
        pack = get_store().load(course_id)
    except PackNotFound:
        raise HTTPException(status_code=404, detail="学科包不存在：" + course_id)
    return {
        "id": pack.course.id,
        "name": pack.course.name,
        "direction": pack.course.direction,
        "description": pack.course.description,
        "theme": pack.course.theme.model_dump(),
        "stats": pack.stats(),
    }


@router.get("/mine", summary="我的课程（含进度）")
async def my_courses(
    user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.execute(
            select(CourseEnrollment)
            .where(CourseEnrollment.user_id == user_id, CourseEnrollment.active.is_(True))
            .order_by(CourseEnrollment.enrolled_at)
        )
    ).scalars().all()

    out: List[Dict[str, Any]] = []
    for e in rows:
        try:
            item = _summary(e.course_id)
        except HTTPException:
            # 学科包被删了：如实报告，而不是让整个列表 500
            item = {"id": e.course_id, "name": e.course_id, "missing": True, "stats": {}}
        done = (
            await db.execute(
                select(func.count(TaskCompletion.task_id), func.avg(TaskCompletion.score)).where(
                    TaskCompletion.user_id == user_id, TaskCompletion.course_id == e.course_id
                )
            )
        ).one()
        total = int((item.get("stats") or {}).get("tasks") or 0)
        item.update(
            {
                "role": e.role,
                "enrolled_at": e.enrolled_at.isoformat() if e.enrolled_at else "",
                "tasks_completed": int(done[0] or 0),
                "avg_score": round(float(done[1] or 0), 1),
                "progress_percent": int(round(100 * int(done[0] or 0) / total)) if total else 0,
            }
        )
        out.append(item)
    return {"user_id": user_id, "count": len(out), "courses": out}


@router.post("/{course_id}", summary="选课（幂等）：自主学习 / 凭班级码加入班级")
async def enroll(
    course_id: str,
    body: EnrollBody = Body(default=EnrollBody()),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    """选课并（可选）入班。

    两种模式：
    - 不传 class_code → 自主学习，source=self
    - 传 class_code   → 校验班级存在且**属于这门课**，写入 class_id + source=class_code
    """
    meta = _summary(course_id)

    code = (body.class_code or "").strip().upper()
    cls = None
    if not code:
        # 自主学习：只允许选**已发布**的课。
        # 原来不校验状态，学生只要知道 course_id 就能把自己塞进别人还没发布的课，
        # 而 can_read_content 认"已选课"，等于绕过了发布这道闸门。
        # 已经选过的照旧放行（老师把课收回草稿时，不该把老学生一脚踢出去）。
        already = (
            await db.execute(
                select(CourseEnrollment.id).where(
                    CourseEnrollment.user_id == user_id,
                    CourseEnrollment.course_id == course_id,
                    CourseEnrollment.active.is_(True),
                )
            )
        ).first()
        if already is None:
            row = (
                await db.execute(select(Course.status).where(Course.id == course_id))
            ).first()
            status = (row[0] if row else None) or ""
            if status != "published":
                raise HTTPException(
                    status_code=403,
                    detail="这门课还没有发布，暂时不能选修。请向任课老师要班级码，或等老师发布后再选",
                )
    if code:
        cls = (
            await db.execute(select(Class).where(Class.code == code))
        ).scalar_one_or_none()
        if cls is None:
            raise HTTPException(status_code=404, detail="班级码无效，请检查后重新输入")
        if cls.course_id and cls.course_id != course_id:
            # 关键校验：班级码不能跨课程使用，否则会把学生塞进别的课的班
            raise HTTPException(
                status_code=422,
                detail=f"这个班级码属于另一门课程（{cls.course_id}），不能用于《{meta['name']}》",
            )
        if not cls.course_id:
            # 存量班级没绑定课程：顺势绑定，减少老师手工补录
            cls.course_id = course_id

    if cls:
        # 统一走 membership.join_class：同时写 class_members / users.class_name / 选课记录
        from app.models.base import User
        from app.services.membership import join_class

        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        await join_class(db, user, cls)
    else:
        row = (
            await db.execute(
                select(CourseEnrollment).where(
                    CourseEnrollment.user_id == user_id, CourseEnrollment.course_id == course_id
                )
            )
        ).scalar_one_or_none()
        if row is None:
            row = CourseEnrollment(user_id=user_id, course_id=course_id, source="self")
            db.add(row)
        else:
            row.active = True
            if not row.source:
                row.source = "self"
    await db.commit()

    return {
        "ok": True,
        "course_id": course_id,
        "enrolled": True,
        "course": meta["name"],
        "mode": "class" if cls else "self",
        "class": {"id": cls.id, "name": cls.name, "code": cls.code} if cls else None,
    }


@router.delete("/{course_id}", summary="退课（软删除，保留学习记录）")
async def unenroll(
    course_id: str,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.user_id == user_id, CourseEnrollment.course_id == course_id
            )
        )
    ).scalar_one_or_none()
    # DELETE 做成幂等：没选过或已退课都返回 200（前端点两次不会报错）
    was = bool(row and row.active)
    if row is not None:
        row.active = False
        # 退课必须同时退出这门课的班级：只把选课置 inactive 的话，
        # 老师的花名册里还留着这个人（显示 0%），而学生已经进不去课；
        # 学生重新输班级码时又会撞上"已加入该班级"。这里把班级成员关系、
        # 班级归属一起清掉，退课就是干净地退出，重新入班走同一条幂等路径。
        if row.class_id:
            from sqlalchemy import delete

            from app.models.base import ClassMember

            await db.execute(
                delete(ClassMember).where(
                    ClassMember.user_id == user_id,
                    ClassMember.class_id == row.class_id,
                )
            )
            row.class_id = None
        await db.commit()
    return {"ok": True, "course_id": course_id, "enrolled": False, "was_enrolled": was}


@router.get("/{course_id}", summary="查询选课状态")
async def status_of(
    course_id: str,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(CourseEnrollment).where(
                CourseEnrollment.user_id == user_id, CourseEnrollment.course_id == course_id
            )
        )
    ).scalar_one_or_none()
    return {"course_id": course_id, "enrolled": bool(row and row.active)}
