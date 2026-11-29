# -*- coding: utf-8 -*-
"""P0：班级维度补齐（不改表结构）。
- GET /classes/ 返回 course_id / course_name
- 新增 GET /classes/{class_id} 班级详情
- /admin/{cid}/stats/overview 支持 class_id 过滤 + 班级归属/权限校验
"""
import io


def patch(path, pairs):
    s = io.open(path, encoding='utf-8').read()
    for old, new, tag in pairs:
        assert s.count(old) == 1, f'{tag}: count={s.count(old)}'
        s = s.replace(old, new, 1)
        print('ok', tag)
    io.open(path, 'w', encoding='utf-8').write(s)


CLASSES = r'D:\DSH\backend\app\api\v1\classes.py'
patch(CLASSES, [
    ("""def generate_class_code() -> str:
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choices(chars, k=6))
""",
     """def generate_class_code() -> str:
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choices(chars, k=6))


def _course_name(course_id: Optional[str]) -> str:
    \"\"\"课程名只从学科包读，不在班级表里冗余存一份。\"\"\"
    if not course_id:
        return "未绑定课程"
    try:
        from app.services.packs import get_store
        return get_store().load(course_id).course.name
    except Exception:
        return course_id
""", 'helper _course_name'),

    ("""            classes.append({
                "id": cls.id,
                "name": cls.name,
                "code": cls.code,
                "member_count": member_count,
                "role": "teacher",
                "created_at": cls.created_at.isoformat(),
            })""",
     """            classes.append({
                "id": cls.id,
                "name": cls.name,
                "code": cls.code,
                "course_id": cls.course_id,
                "course_name": _course_name(cls.course_id),
                "member_count": member_count,
                "role": "teacher",
                "created_at": cls.created_at.isoformat(),
            })""", 'teacher list fields'),

    ("""            classes.append({
                "id": cls.id,
                "name": cls.name,
                "code": cls.code,
                "member_count": member_count,
                "role": "student",
                "joined_at": joined_at.isoformat() if joined_at else None,
                "created_at": cls.created_at.isoformat(),
            })""",
     """            classes.append({
                "id": cls.id,
                "name": cls.name,
                "code": cls.code,
                "course_id": cls.course_id,
                "course_name": _course_name(cls.course_id),
                "member_count": member_count,
                "role": "student",
                "joined_at": joined_at.isoformat() if joined_at else None,
                "created_at": cls.created_at.isoformat(),
            })""", 'student list fields'),

    ("""    return {"classes": classes}


@router.post("/join")""",
     """    return {"classes": classes}


@router.get("/{class_id}", summary="班级详情（老师管理班级时用）")
async def get_class_detail(
    class_id: int,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    cls = (await db.execute(select(Class).where(Class.id == class_id))).scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")
    if not me.is_teacher or cls.teacher_id != me.id:
        raise HTTPException(status_code=403, detail="仅本班教师可管理班级")

    member_rows = (await db.execute(
        select(ClassMember.user_id, ClassMember.joined_at, User.id, User.name, User.username)
        .join(User, User.id == ClassMember.user_id)
        .where(ClassMember.class_id == class_id)
        .order_by(ClassMember.joined_at)
    )).all()
    members = [
        {"user_id": uid, "name": name, "username": username,
         "joined_at": joined.isoformat() if joined else None}
        for uid, joined, _u, name, username in member_rows
    ]
    return {
        "id": cls.id,
        "name": cls.name,
        "code": cls.code,
        "course_id": cls.course_id,
        "course_name": _course_name(cls.course_id),
        "teacher_id": cls.teacher_id,
        "member_count": len(members),
        "created_at": cls.created_at.isoformat() if cls.created_at else None,
        "members": members,
    }


@router.post("/join")""", 'class detail endpoint'),
])

ADMIN = r'D:\DSH\backend\app\api\v1\admin.py'
patch(ADMIN, [
    ("""@router.get("/{course_id}/stats/overview", summary="学情看板聚合数据")
async def stats_overview(course_id: str, _: CurrentUser = Depends(require_course_teacher_view)):""",
     """@router.get("/{course_id}/stats/overview", summary="学情看板聚合数据（可按班级过滤）")
async def stats_overview(
    course_id: str,
    class_id: Optional[int] = Query(None, description="只看该班成员；不传=整门课汇总"),
    me: CurrentUser = Depends(require_course_teacher_view),
):""", 'stats_overview signature'),

    ("""    async with AsyncSessionLocal() as db:
        comp_rows = (await db.execute(
            select(TaskCompletion.user_id, TaskCompletion.task_id, TaskCompletion.score)
            .where(TaskCompletion.course_id == course_id)
        )).all()
        sub_rows = (await db.execute(
            select(StageSubmission.user_id, StageSubmission.item_id,
                   StageSubmission.is_correct, StageSubmission.score)
            .where(StageSubmission.course_id == course_id)
        )).all()
        user_rows = (await db.execute(select(User.id, User.name, User.username))).all()
        # 只统计"这门课真正有选课或有作答"的人，否则会把全站用户都算成学生
        enrolled = set((await db.execute(
            select(CourseEnrollment.user_id).where(CourseEnrollment.course_id == course_id)
        )).scalars().all())""",
     """    class_member_ids: Optional[set] = None
    class_name: Optional[str] = None
    async with AsyncSessionLocal() as db:
        if class_id is not None:
            # 班级必须属于这门课；只带班、不编内容的老师只能看自己带的班，
            # 否则借一个 class_id 就能翻别班学情（越权面）。
            from app.core.access import can_edit_content
            from app.models.base import Class, ClassMember

            cls = (await db.execute(
                select(Class).where(Class.id == class_id, Class.course_id == course_id)
            )).scalar_one_or_none()
            if cls is None:
                raise HTTPException(status_code=404, detail="班级不存在或不属于这门课")
            if cls.teacher_id != me.id and not (
                me.role == "admin" or await can_edit_content(me, course_id, db)
            ):
                raise HTTPException(status_code=403, detail="只能查看自己带的班级学情")
            class_member_ids = set((await db.execute(
                select(ClassMember.user_id).where(ClassMember.class_id == class_id)
            )).scalars().all())
            class_name = cls.name

        comp_q = select(TaskCompletion.user_id, TaskCompletion.task_id, TaskCompletion.score) \\
            .where(TaskCompletion.course_id == course_id)
        sub_q = select(StageSubmission.user_id, StageSubmission.item_id,
                       StageSubmission.is_correct, StageSubmission.score) \\
            .where(StageSubmission.course_id == course_id)
        enr_q = select(CourseEnrollment.user_id).where(CourseEnrollment.course_id == course_id)
        if class_member_ids is not None:
            comp_q = comp_q.where(TaskCompletion.user_id.in_(class_member_ids))
            sub_q = sub_q.where(StageSubmission.user_id.in_(class_member_ids))
            enr_q = enr_q.where(CourseEnrollment.user_id.in_(class_member_ids))
        comp_rows = (await db.execute(comp_q)).all()
        sub_rows = (await db.execute(sub_q)).all()
        user_rows = (await db.execute(select(User.id, User.name, User.username))).all()
        # 只统计"这门课真正有选课或有作答"的人，否则会把全站用户都算成学生
        enrolled = set((await db.execute(enr_q)).scalars().all())""", 'stats class filter'),

    ("""        "course": pack.course.name,
        "course_id": course_id,
        "tasks_total": len(task_ids),""",
     """        "course": pack.course.name,
        "course_id": course_id,
        "class_id": class_id,
        "class_name": class_name,
        "scope": "class" if class_id is not None else "course",
        "tasks_total": len(task_ids),""", 'stats response fields'),
])

print('BACKEND PATCHES DONE')
