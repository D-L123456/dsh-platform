import string
import random
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func, distinct, Integer, text
from typing import List, Optional, AsyncGenerator
from pydantic import BaseModel
from app.core.database import get_db
from app.models.base import User, Class, ClassMember, UserTask, UserStageAnswer, UserAchievement, Task
import httpx
import json

router = APIRouter()


def generate_class_code() -> str:
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choices(chars, k=6))


class ClassCreate(BaseModel):
    name: str
    teacher_id: int


class ClassJoin(BaseModel):
    code: str
    user_id: int


class ClassMemberRemove(BaseModel):
    user_id: int


@router.post("/")
async def create_class(data: ClassCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == data.teacher_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.role != "teacher":
        raise HTTPException(status_code=403, detail="仅教师可创建班级")

    for _ in range(10):
        code = generate_class_code()
        existing = await db.execute(select(Class).where(Class.code == code))
        if not existing.scalar_one_or_none():
            break
    else:
        raise HTTPException(status_code=500, detail="无法生成唯一班级码")

    cls = Class(name=data.name, code=code, teacher_id=data.teacher_id)
    db.add(cls)
    await db.commit()
    await db.refresh(cls)
    return {"id": cls.id, "name": cls.name, "code": cls.code, "created_at": cls.created_at.isoformat()}


@router.get("/")
async def get_my_classes(user_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    classes = []
    if user.role == "teacher":
        result = await db.execute(select(Class).where(Class.teacher_id == user_id))
        for cls in result.scalars().all():
            count_result = await db.execute(
                select(func.count(ClassMember.id)).where(ClassMember.class_id == cls.id)
            )
            member_count = count_result.scalar() or 0
            classes.append({
                "id": cls.id,
                "name": cls.name,
                "code": cls.code,
                "member_count": member_count,
                "role": "teacher",
                "created_at": cls.created_at.isoformat(),
            })
    else:
        result = await db.execute(
            select(Class, ClassMember.joined_at)
            .join(ClassMember, ClassMember.class_id == Class.id)
            .where(ClassMember.user_id == user_id)
        )
        for cls, joined_at in result.fetchall():
            count_result = await db.execute(
                select(func.count(ClassMember.id)).where(ClassMember.class_id == cls.id)
            )
            member_count = count_result.scalar() or 0
            classes.append({
                "id": cls.id,
                "name": cls.name,
                "code": cls.code,
                "member_count": member_count,
                "role": "student",
                "joined_at": joined_at.isoformat() if joined_at else None,
                "created_at": cls.created_at.isoformat(),
            })

    return {"classes": classes}


@router.post("/join")
async def join_class(data: ClassJoin, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.id == data.user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    result = await db.execute(select(Class).where(Class.code == data.code.upper()))
    cls = result.scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="班级码无效")

    existing = await db.execute(
        select(ClassMember).where(ClassMember.class_id == cls.id, ClassMember.user_id == data.user_id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="已加入该班级")

    member = ClassMember(class_id=cls.id, user_id=data.user_id)
    db.add(member)
    # 同步 User.class_name：排行榜 scope=class 按这个字段过滤同班同学。
    # 学生同时加入多个班时取最近加入的班（闯关学习场景一名学生通常只属于一个班）。
    user.class_name = cls.name
    await db.commit()

    return {"id": cls.id, "name": cls.name, "code": cls.code}


@router.get("/{class_id}/members")
async def get_class_members(class_id: int, user_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Class).where(Class.id == class_id))
    cls = result.scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")

    result = await db.execute(select(User).where(User.id == user_id))
    current_user = result.scalar_one_or_none()
    if not current_user:
        raise HTTPException(status_code=404, detail="用户不存在")

    if current_user.role != "teacher" or cls.teacher_id != user_id:
        is_member = await db.execute(
            select(ClassMember).where(ClassMember.class_id == class_id, ClassMember.user_id == user_id)
        )
        if not is_member.scalar_one_or_none():
            raise HTTPException(status_code=403, detail="无权查看")

    result = await db.execute(
        select(ClassMember, User)
        .join(User, User.id == ClassMember.user_id)
        .where(ClassMember.class_id == class_id)
        .order_by(ClassMember.joined_at)
    )

    members = []
    for member, u in result.fetchall():
        tasks_result = await db.execute(
            select(func.count(UserTask.id)).where(UserTask.user_id == u.id, UserTask.is_correct == True)
        )
        completed_tasks = tasks_result.scalar() or 0

        stars_result = await db.execute(
            select(func.coalesce(func.sum(UserTask.is_correct.cast(Integer)), 0))
            .where(UserTask.user_id == u.id)
        )

        members.append({
            "user_id": u.id,
            "username": u.username,
            "name": u.name,
            "progress": u.progress,
            "stars": u.stars,
            "completed_tasks": completed_tasks,
            "sql_exec_count": u.sql_exec_count,
            "consecutive_days": u.consecutive_days,
            "joined_at": member.joined_at.isoformat() if member.joined_at else None,
        })

    return {"members": members, "class_name": cls.name, "class_code": cls.code}


@router.get("/{class_id}/stats")
async def get_class_stats(class_id: int, user_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Class).where(Class.id == class_id))
    cls = result.scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")

    result = await db.execute(select(User).where(User.id == user_id))
    current_user = result.scalar_one_or_none()
    if not current_user or current_user.role != "teacher" or cls.teacher_id != user_id:
        raise HTTPException(status_code=403, detail="仅教师可查看统计")

    member_count_result = await db.execute(
        select(func.count(ClassMember.id)).where(ClassMember.class_id == class_id)
    )
    total_members = member_count_result.scalar() or 0

    member_ids_result = await db.execute(
        select(ClassMember.user_id).where(ClassMember.class_id == class_id)
    )
    member_ids = [row[0] for row in member_ids_result.fetchall()]

    if not member_ids:
        return {
            "class_name": cls.name,
            "total_members": 0,
            "avg_progress": 0,
            "avg_stars": 0,
            "avg_sql_exec": 0,
            "avg_consecutive_days": 0,
            "total_completed_tasks": 0,
            "task_completion_rate": {},
            "progress_distribution": {"0-20": 0, "21-40": 0, "41-60": 0, "61-80": 0, "81-100": 0},
        }

    avg_progress = await db.execute(
        select(func.coalesce(func.avg(User.progress), 0)).where(User.id.in_(member_ids))
    )
    avg_stars = await db.execute(
        select(func.coalesce(func.avg(User.stars), 0)).where(User.id.in_(member_ids))
    )
    avg_sql = await db.execute(
        select(func.coalesce(func.avg(User.sql_exec_count), 0)).where(User.id.in_(member_ids))
    )
    avg_days = await db.execute(
        select(func.coalesce(func.avg(User.consecutive_days), 0)).where(User.id.in_(member_ids))
    )
    total_tasks = await db.execute(
        select(func.count(UserTask.id)).where(UserTask.user_id.in_(member_ids), UserTask.is_correct == True)
    )

    all_tasks_result = await db.execute(select(UserTask.task_id, func.count(UserTask.id)).where(
        UserTask.user_id.in_(member_ids), UserTask.is_correct == True
    ).group_by(UserTask.task_id))
    task_completion = {row[0]: row[1] for row in all_tasks_result.fetchall()}

    progress_result = await db.execute(select(User.progress).where(User.id.in_(member_ids)))
    dist = {"0-20": 0, "21-40": 0, "41-60": 0, "61-80": 0, "81-100": 0}
    for (p,) in progress_result.fetchall():
        p = p or 0
        if p <= 20:
            dist["0-20"] += 1
        elif p <= 40:
            dist["21-40"] += 1
        elif p <= 60:
            dist["41-60"] += 1
        elif p <= 80:
            dist["61-80"] += 1
        else:
            dist["81-100"] += 1

    return {
        "class_name": cls.name,
        "total_members": total_members,
        "avg_progress": round(avg_progress.scalar() or 0, 1),
        "avg_stars": round(avg_stars.scalar() or 0, 1),
        "avg_sql_exec": round(avg_sql.scalar() or 0, 1),
        "avg_consecutive_days": round(avg_days.scalar() or 0, 1),
        "total_completed_tasks": total_tasks.scalar() or 0,
        "task_completion_rate": task_completion,
        "progress_distribution": dist,
    }


@router.delete("/{class_id}/members/{member_user_id}")
async def remove_member(class_id: int, member_user_id: int, user_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Class).where(Class.id == class_id))
    cls = result.scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")

    result = await db.execute(select(User).where(User.id == user_id))
    current_user = result.scalar_one_or_none()
    if not current_user or current_user.role != "teacher" or cls.teacher_id != user_id:
        raise HTTPException(status_code=403, detail="仅教师可移除成员")

    if member_user_id == user_id:
        raise HTTPException(status_code=400, detail="不能移除自己")

    await db.execute(
        delete(ClassMember).where(ClassMember.class_id == class_id, ClassMember.user_id == member_user_id)
    )
    await db.commit()
    return {"message": "已移除"}


from app.core.config import settings as _settings

LLM_API_URL = _settings.LLM_API_URL
LLM_API_KEY = _settings.LLM_API_KEY
LLM_MODEL = _settings.LLM_MODEL


class ClassChatRequest(BaseModel):
    user_id: int
    question: str


async def build_class_context(class_id: int, db: AsyncSession) -> str:
    result = await db.execute(select(Class).where(Class.id == class_id))
    cls = result.scalar_one_or_none()
    if not cls:
        return "班级信息未找到。"

    member_ids_result = await db.execute(
        select(ClassMember.user_id).where(ClassMember.class_id == class_id)
    )
    member_ids = [row[0] for row in member_ids_result.fetchall()]
    total_members = len(member_ids)

    if not member_ids:
        return f"班级「{cls.name}」暂无成员。"

    users_result = await db.execute(select(User).where(User.id.in_(member_ids)))
    users = users_result.scalars().all()

    all_tasks_result = await db.execute(select(Task))
    all_tasks = all_tasks_result.scalars().all()
    total_tasks = len(all_tasks)

    completed_result = await db.execute(
        select(UserTask.user_id, UserTask.task_id).where(
            UserTask.user_id.in_(member_ids), UserTask.is_correct == True
        )
    )
    completed_rows = completed_result.fetchall()

    user_completed = {}
    for uid, tid in completed_rows:
        user_completed.setdefault(uid, []).append(tid)

    task_completed_count = {}
    for _, tid in completed_rows:
        task_completed_count[tid] = task_completed_count.get(tid, 0) + 1

    avg_progress = sum(u.progress or 0 for u in users) / total_members
    avg_stars = sum(u.stars or 0 for u in users) / total_members
    avg_sql = sum(u.sql_exec_count or 0 for u in users) / total_members
    avg_days = sum(u.consecutive_days or 0 for u in users) / total_members

    member_details = []
    for u in users:
        done = len(user_completed.get(u.id, []))
        member_details.append(
            f"  {u.name}(ID:{u.id}): 进度{u.progress or 0}%, 星星{u.stars or 0}, 完成{done}/{total_tasks}任务, SQL执行{u.sql_exec_count or 0}次, 连续学习{u.consecutive_days or 0}天"
        )

    task_ranking = sorted(task_completed_count.items(), key=lambda x: -x[1])
    task_info = []
    task_map = {t.id: t for t in all_tasks}
    for tid, cnt in task_ranking[:10]:
        t = task_map.get(tid)
        name = t.name if t else tid
        task_info.append(f"  {tid}「{name}」: {cnt}/{total_members}人完成")

    incomplete_tasks = [t for t in all_tasks if t.id not in task_completed_count]
    incomplete_info = []
    for t in incomplete_tasks[:5]:
        incomplete_info.append(f"  {t.id}「{t.name}」: 0人完成")

    context = f"""【班级基本信息】
班级名称: {cls.name}
班级码: {cls.code}
总人数: {total_members}

【班级汇总数据】
平均进度: {avg_progress:.1f}%
平均星星: {avg_stars:.1f}
平均SQL执行次数: {avg_sql:.1f}
平均连续学习天数: {avg_days:.1f}

【各成员详情】
{chr(10).join(member_details)}

【任务完成排行（Top10）】
{chr(10).join(task_info) if task_info else '  暂无完成记录'}

【无人完成的任务（Top5）】
{chr(10).join(incomplete_info) if incomplete_info else '  所有任务都有人完成'}"""

    return context


CLASS_AI_SYSTEM_PROMPT = """你是「数据库闯关智能体」的班级数据AI助手。教师正在查看班级数据并向你提问。

## 项目背景
这是一个基于openGauss（兼容PostgreSQL协议）的银行系统数据库实训平台，学生在闯关中学习数据库设计与开发。
闯关体系：5个实验进阶，14个任务，每个任务3阶段递进。

## 你的职责
1. 基于班级数据，分析整体学习进度和薄弱环节
2. 识别学习困难的学生，给出针对性帮扶建议
3. 分析任务完成情况，找出卡点最多的任务
4. 给出教学调整建议（如哪些内容需要重点讲解）
5. 回答教师关于班级数据的问题
6. 对比不同学生的学习状态，发现异常

## 回答要求
- 回答简洁、有数据支撑，使用中文
- 给出具体可操作的教学建议
- 适当使用emoji让回答更友好
- 数据引用要准确

【班级数据】
{class_context}"""


async def call_llm_stream(system_prompt: str, question: str) -> AsyncGenerator[str, None]:
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": question},
    ]

    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                async with client.stream(
                    "POST",
                    LLM_API_URL,
                    json={
                        "model": LLM_MODEL,
                        "messages": messages,
                        "temperature": 0.7,
                        "max_tokens": 2048,
                        "stream": True,
                    },
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {LLM_API_KEY}",
                    },
                ) as resp:
                    resp.raise_for_status()
                    thinking_skip = False
                    thinking_buf = ""
                    async for line in resp.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            return
                        try:
                            data = json.loads(data_str)
                            delta = data["choices"][0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                thinking_buf += content
                                if not thinking_skip and "Thinking Process:" in thinking_buf:
                                    thinking_skip = True
                                if thinking_skip:
                                    double_nl = thinking_buf.find("\n\n")
                                    if double_nl != -1 and double_nl < len(thinking_buf) - 2:
                                        after = thinking_buf[double_nl + 2:]
                                        thinking_skip = False
                                        thinking_buf = ""
                                        if after.strip():
                                            yield after
                                    continue
                                if content.strip():
                                    yield content
                        except (json.JSONDecodeError, KeyError, IndexError):
                            continue
                return
        except Exception:
            if attempt == 2:
                yield "抱歉，AI服务暂时不可用，请稍后再试。"
                return
            import asyncio
            await asyncio.sleep(3)

    yield "抱歉，AI服务暂时不可用，请稍后再试。"


@router.post("/{class_id}/ai-chat")
async def class_ai_chat(class_id: int, data: ClassChatRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Class).where(Class.id == class_id))
    cls = result.scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="班级不存在")

    result = await db.execute(select(User).where(User.id == data.user_id))
    current_user = result.scalar_one_or_none()
    if not current_user or current_user.role != "teacher" or cls.teacher_id != data.user_id:
        raise HTTPException(status_code=403, detail="仅教师可使用班级AI问答")

    class_context = await build_class_context(class_id, db)
    system_prompt = CLASS_AI_SYSTEM_PROMPT.format(class_context=class_context)

    async def event_stream():
        async for chunk in call_llm_stream(system_prompt, data.question):
            yield f"data: {json.dumps({'content': chunk}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )