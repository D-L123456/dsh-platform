"""鉴权解析逻辑测试（不依赖数据库，用打桩替代归属查询）。

对应审查报告 P0-2 / P0-4：验证 `resolve_user_scope` 的四种身份分支，
这是"能不能看别人数据"的唯一判据，必须锁死。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402

from app.core import deps  # noqa: E402
from app.core.deps import CurrentUser, resolve_user_scope  # noqa: E402

FAILS = []
STUDENT_ID = 101
TEACHER_ID = 201
ADMIN_ID = 301
MY_STUDENT = 101          # 该学生在这个老师班上
OTHER_STUDENT = 102       # 不在这个老师班上


def check(name, cond, extra=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILS.append(name)


async def fake_teacher_teaches(db, teacher_id, student_id):
    """打桩：老师 201 只带 101 这一个学生。"""
    return teacher_id == TEACHER_ID and student_id == MY_STUDENT


async def fake_can_view_student_data(actor, course_id, student_id, db):
    """打桩：课程级可见性 —— 老师只在这门课上是 MY_STUDENT 的授课老师。

    真实实现在 `app.core.access.can_view_student_data`（会查 ClassMember +
    CourseEnrollment），这里替换掉以免依赖数据库。
    """
    return actor.id == TEACHER_ID and student_id == MY_STUDENT


async def expect_403(name, coro):
    try:
        await coro
    except HTTPException as exc:
        check(name, exc.status_code == 403, f"-> {exc.status_code}")
        return
    check(name, False, "-> *** 没有被拒绝 ***")


async def expect_400(name, coro):
    try:
        await coro
    except HTTPException as exc:
        check(name, exc.status_code == 400, f"-> {exc.status_code}")
        return
    check(name, False, "-> *** 没有被拒绝 ***")


async def main() -> int:
    deps.teacher_teaches = fake_teacher_teaches
    # 课程级可见性改成"必须带 course_id"，这里替换掉真实实现（它要查库）
    import app.core.access as access

    access.can_view_student_data = fake_can_view_student_data
    student = CurrentUser(STUDENT_ID, "student", "学生")
    teacher = CurrentUser(TEACHER_ID, "teacher", "老师")
    admin = CurrentUser(ADMIN_ID, "admin", "管理员")
    COURSE = "c-test"

    print("=== 学生 ===")
    check("不传 user_id → 自己",
          await resolve_user_scope(None, student, None) == STUDENT_ID)
    check("传自己 → 自己",
          await resolve_user_scope(STUDENT_ID, student, None) == STUDENT_ID)
    await expect_403("传他人 → 403", resolve_user_scope(TEACHER_ID, student, None))

    print("=== 教师 ===")
    check("不传 → 自己", await resolve_user_scope(None, teacher, None) == TEACHER_ID)
    check("传本班学生（带课程）→ 允许",
          await resolve_user_scope(MY_STUDENT, teacher, None, COURSE) == MY_STUDENT)
    await expect_403("传非本班学生 → 403",
                     resolve_user_scope(OTHER_STUDENT, teacher, None, COURSE))
    await expect_400("老师查他人但缺 course_id → 400（不许静默放行）",
                     resolve_user_scope(MY_STUDENT, teacher, None))
    check("传自己 → 自己", await resolve_user_scope(TEACHER_ID, teacher, None) == TEACHER_ID)

    print("=== 管理员 ===")
    check("传任意用户 → 允许",
          await resolve_user_scope(OTHER_STUDENT, admin, None) == OTHER_STUDENT)

    print(f"\n失败 {len(FAILS)} 项")
    if FAILS:
        print("失败明细：" + "、".join(FAILS))
        return 1
    return 0


def test_resolve_user_scope():
    """供 pytest 收集。"""
    import asyncio

    assert asyncio.run(main()) == 0


if __name__ == "__main__":
    import asyncio

    sys.exit(asyncio.run(main()))
