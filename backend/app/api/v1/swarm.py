"""5C 专家团 API（学生端）。

一次会话 = 三条独立的 SSE 流：`boot`（入场探查）→ 若干次 `message`（交流）
→ `report`（评审）。每条流跑完即关，全部结构化事件落 `swarm_events`，
刷新页面用 `GET /sessions/{sid}` 完整回放，不依赖前端内存。

所有端点身份只来自 `current_user`；会话归属逐个校验，不能靠改 sid 看别人的报告。
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, get_db
from app.core.deps import CurrentUser, current_user
from app.models.swarm import SwarmEvent, SwarmReport, SwarmSession
from app.services.packs import get_store
from app.services.swarm import engine, roles
from app.services.swarm.elite import collect_elite

logger = logging.getLogger(__name__)
router = APIRouter()

#: 不落库的瞬时帧：逐 token 存库没有意义，正式 message 会补一条完整文本
_TRANSIENT = {"message_delta", "done"}


class CreateSessionReq(BaseModel):
    course_id: str = Field(..., min_length=1, max_length=64)
    category: str = Field(..., description="position|competition|certificate|research")
    #: 本次聚焦的具体目标（岗位 / 赛事 / 证书 / 研究方向），留空 = 按课程做通用会诊
    target: str = Field("", max_length=60)
    #: chat = 自由问答；interview = 模拟面试 / 答辩 / 口试
    mode: str = Field("chat", pattern="^(chat|interview)$")


class MessageReq(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


class AnswerReq(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


# ---------------------------------------------------------------------------
# 持久化小工具：全部自带 session，避免 StreamingResponse 期间复用已归还的 db
# ---------------------------------------------------------------------------


def _event_dict(ev: SwarmEvent) -> Dict[str, Any]:
    return {
        "seq": ev.seq,
        "type": ev.type,
        "agent": ev.agent or "",
        "to": ev.to_agent or "",
        "text": ev.text or "",
        "ts": ev.created_at.isoformat() + "Z" if ev.created_at else "",
        "payload": ev.payload or {},
    }


async def _append_events(sid: str, events: List[Dict[str, Any]],
                         db: Optional[AsyncSession] = None) -> None:
    if not events:
        return
    if db is None:
        async with AsyncSessionLocal() as session:
            await _append_events(sid, events, session)
        return
    max_seq = (await db.execute(
        select(func.max(SwarmEvent.seq)).where(SwarmEvent.sid == sid)
    )).scalar() or 0
    for i, ev in enumerate(events):
        db.add(SwarmEvent(
            sid=sid,
            seq=int(max_seq) + i + 1,
            type=str(ev.get("type") or "thought")[:20],
            agent=str(ev.get("agent") or "")[:24],
            to_agent=str(ev.get("to") or "")[:24],
            text=ev.get("text") or "",
            payload=ev.get("payload") or {},
        ))
    await db.commit()


async def _history(db: AsyncSession, sid: str) -> List[Dict[str, str]]:
    rows = (await db.execute(
        select(SwarmEvent).where(SwarmEvent.sid == sid, SwarmEvent.type == "message")
        .order_by(SwarmEvent.seq)
    )).scalars().all()
    out = []
    for r in rows:
        role = "user" if r.agent == "user" else "assistant"
        out.append({"role": role, "content": r.text or ""})
    return out


async def _update_session(sid: str, **fields: Any) -> None:
    async with AsyncSessionLocal() as db:
        row = (await db.execute(
            select(SwarmSession).where(SwarmSession.sid == sid)
        )).scalar_one_or_none()
        if row is None:
            return
        for k, v in fields.items():
            setattr(row, k, v)
        await db.commit()


async def _save_report(sid: str, user_id: int, course_id: str,
                       category: str, rep: Dict[str, Any], content: str) -> None:
    async with AsyncSessionLocal() as db:
        row = (await db.execute(
            select(SwarmReport).where(SwarmReport.sid == sid)
        )).scalar_one_or_none()
        if row is None:
            row = SwarmReport(sid=sid, user_id=user_id, course_id=course_id, category=category)
            db.add(row)
        row.score = int(rep.get("score") or 0)
        row.rubric = rep.get("rubric") or []
        row.content = content
        row.strengths = rep.get("strengths") or []
        row.gaps = rep.get("gaps") or []
        row.actions = rep.get("actions") or []
        row.evidence = rep.get("evidence") or []
        row.confidence = str(rep.get("confidence") or "medium")[:12]
        row.degraded = 1 if rep.get("degraded") else 0
        row.disclaimer = rep.get("disclaimer") or ""
        await db.commit()


async def _collect_elite(sid: str, category: str, course_id: str,
                         meta: Dict[str, Any], rep: Dict[str, Any]) -> None:
    """评审完成后按哥德尔门沉淀精英档案；失败只记日志，不影响报告流。"""
    try:
        async with AsyncSessionLocal() as db:
            await collect_elite(db, sid, category, course_id,
                                str(meta.get("target") or ""), rep)
    except Exception:  # noqa: BLE001 - 沉淀失败不能把整场会话标 failed
        logger.exception("精英档案沉淀失败 sid=%s", sid)


def _report_dict(row: Optional[SwarmReport]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    ev = row.evidence or []
    # 结构化逐题复盘随 evidence 一起落库，刷新页面从这里还原，无需迁移新列
    transcript = next(
        (e.get("items") or [] for e in ev
         if isinstance(e, dict) and e.get("kind") == "transcript"),
        [],
    )
    return {
        "sid": row.sid, "score": row.score, "rubric": row.rubric or [],
        "content": row.content or "", "strengths": row.strengths or [],
        "gaps": row.gaps or [], "actions": row.actions or [],
        "evidence": ev, "confidence": row.confidence,
        "degraded": bool(row.degraded), "disclaimer": row.disclaimer or "",
        "mode": "interview" if transcript else "chat",
        "transcript": transcript,
        "created_at": row.created_at.isoformat() + "Z" if row.created_at else "",
    }


def _session_dict(row: SwarmSession) -> Dict[str, Any]:
    meta = row.meta or {}
    return {
        "sid": row.sid, "course_id": row.course_id, "category": row.category,
        "status": row.status, "briefing": row.briefing or {},
        "student_snapshot": row.student_snapshot or {},
        "meta": meta, "mode": str(meta.get("mode") or "chat"),
        "target": str(meta.get("target") or ""),
        "interview": dict(meta.get("interview") or {}),
        "created_at": row.created_at.isoformat() + "Z" if row.created_at else "",
    }


async def _own_session(db: AsyncSession, sid: str, me: CurrentUser) -> SwarmSession:
    row = (await db.execute(
        select(SwarmSession).where(SwarmSession.sid == sid)
    )).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="会话不存在或已结束")
    if row.user_id != me.id and me.role != "admin":
        raise HTTPException(status_code=403, detail="无权访问他人的专家团会话")
    return row


# ---------------------------------------------------------------------------
# SSE：队列驱动，事件边产边推，流结束时批量落库
# ---------------------------------------------------------------------------


def _sse(ev: Dict[str, Any]) -> str:
    return "data: " + json.dumps(ev, ensure_ascii=False, default=str) + "\n\n"


async def _run_stream(sid: str, work: Callable[[Any], Awaitable[None]]):
    queue: asyncio.Queue = asyncio.Queue()
    collected: List[Dict[str, Any]] = []
    counter = [0]

    async def emit(ev: Dict[str, Any]) -> None:
        counter[0] += 1
        frame = dict(ev)
        frame["seq"] = counter[0]
        await queue.put(frame)
        if frame.get("type") not in _TRANSIENT:
            collected.append(frame)

    async def worker() -> None:
        try:
            await work(emit)
        except Exception as exc:  # noqa: BLE001 - 流已开，不能抛 500
            logger.exception("专家团流异常 sid=%s：%s", sid, exc)
            await emit({
                "type": "error", "agent": "system",
                "text": f"专家团运行中断：{exc}。已保留此前记录，可重试。",
                "ts": engine._now(), "payload": {},
            })
            await _update_session(sid, status="failed", error=str(exc)[:500])
        finally:
            try:
                await _append_events(sid, collected)
            except Exception:  # noqa: BLE001
                logger.exception("专家团事件落库失败 sid=%s", sid)
            await queue.put(None)

    task = asyncio.create_task(worker())
    try:
        while True:
            frame = await queue.get()
            if frame is None:
                break
            yield _sse(frame)
        yield "data: [DONE]\n\n"
    finally:
        if not task.done():
            task.cancel()


def _stream_response(sid: str, work: Callable[[Any], Awaitable[None]]) -> StreamingResponse:
    return StreamingResponse(
        _run_stream(sid, work),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# 端点
# ---------------------------------------------------------------------------


@router.get("/teams", summary="5C 专家团列表（1 Lead + 4 子智能体 × 4 团 = 20 席位）")
async def list_teams():
    return {
        "teams": [roles.team_public(c) for c in roles.TEAM_ORDER],
        "enabled": roles.enabled_categories(),
        "note": "课不设团：由闯关与能力图谱承担，是其余 4C 的输入。Lead 负责拆解/分派/汇总，scout/analyst/examiner/judge 为专职子智能体。",
    }


@router.get("/targets", summary="课程包中可选的聚焦目标（不写死某门课）")
async def list_targets(
    course_id: str = Query(..., min_length=1),
    category: str = Query("position"),
    me: CurrentUser = Depends(current_user),
):
    if category not in roles.TEAMS:
        raise HTTPException(status_code=422, detail=f"不支持的 5C 分类：{category}")
    try:
        pack = get_store().load(course_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail=f"课程包不可用：{course_id}") from exc
    seen, targets = set(), []
    for o in pack.outcomes:
        if str(o.category) != category:
            continue
        title = str(o.title or "").strip()
        if title and title not in seen:
            seen.add(title)
            targets.append(title)
    return {
        "targets": targets[:8],
        "course_name": pack.course.name if pack.course else course_id,
        "target_hint": roles.TEAMS[category]["target_hint"],
    }


@router.post("/sessions", summary="创建专家团会话（同时固化学生学情快照）")
async def create_session(
    req: CreateSessionReq,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if req.category not in roles.TEAMS:
        raise HTTPException(status_code=422, detail=f"不支持的 5C 分类：{req.category}")
    if not roles.TEAMS[req.category]["enabled"]:
        raise HTTPException(status_code=422, detail="该专家团正在筹备，当前开放「岗位专家团」")
    try:
        snap = await engine.build_student_snapshot(
            db, me.id, req.course_id, req.category, me.name
        )
    except Exception as exc:  # noqa: BLE001 - 学科包不存在 / 读取失败
        logger.warning("创建专家团会话失败：%s", exc)
        raise HTTPException(status_code=404, detail=f"课程包不可用：{req.course_id}")

    # 去掉换行/多余空白，避免用户填的目标被拼进 prompt 时改变结构
    target = " ".join(req.target.split())[:60]
    meta = {
        "mode": req.mode, "target": target,
        "interview": {"state": "idle", "index": 0, "questions": [], "transcript": []},
    }
    sid = "sw-" + uuid.uuid4().hex[:12]
    db.add(SwarmSession(
        sid=sid, user_id=me.id, course_id=req.course_id, category=req.category,
        status="booting", briefing={}, student_snapshot=snap, meta=meta,
    ))
    await db.commit()
    return {"ok": True, "sid": sid, "session": {
        "sid": sid, "course_id": req.course_id, "category": req.category,
        "status": "booting", "course_name": snap["course_name"],
        "mode": req.mode, "target": target,
    }}


@router.get("/sessions", summary="我的专家团会话历史")
async def list_sessions(
    course_id: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=50),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(
        select(SwarmSession)
        .where(SwarmSession.user_id == me.id, SwarmSession.course_id == course_id)
        .order_by(SwarmSession.id.desc()).limit(limit)
    )).scalars().all()
    return {"sessions": [_session_dict(r) for r in rows]}


@router.get("/sessions/{sid}", summary="会话详情（事件回放 + 报告）")
async def get_session(
    sid: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await _own_session(db, sid, me)
    events = (await db.execute(
        select(SwarmEvent).where(SwarmEvent.sid == sid).order_by(SwarmEvent.seq)
    )).scalars().all()
    rep = (await db.execute(
        select(SwarmReport).where(SwarmReport.sid == sid)
    )).scalar_one_or_none()
    return {
        "session": _session_dict(row),
        "events": [_event_dict(e) for e in events],
        "report": _report_dict(rep),
        "team": roles.team_public(row.category) if row.category in roles.TEAMS else None,
    }


@router.post("/sessions/{sid}/boot", summary="专家团入场（SSE：联网探查 + 背景简报）")
async def boot(
    sid: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await _own_session(db, sid, me)
    if row.status != "booting":
        raise HTTPException(status_code=409, detail="专家团已经入场，请直接开始交流")
    snap = dict(row.student_snapshot or {})
    category = str(row.category)
    meta = dict(row.meta or {})

    async def work(emit):
        briefing = await engine.run_boot(
            emit, snapshot=snap, category=category, meta=meta,
        )
        await _update_session(sid, status="ready", briefing=briefing)

    return _stream_response(sid, work)


@router.post("/sessions/{sid}/message", summary="向专家团提问（SSE：交接 + 思考链 + 流式回答）")
async def send_message(
    sid: str,
    req: MessageReq,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await _own_session(db, sid, me)
    meta = dict(row.meta or {})
    if str(meta.get("mode") or "chat") == "interview":
        raise HTTPException(status_code=409, detail="本次会诊是模拟面试，请用「提交本题作答」")
    if row.status not in ("ready", "chatting", "reported"):
        raise HTTPException(status_code=409, detail="专家团还在入场，请稍候")
    history = await _history(db, sid)
    await _append_events(sid, [{
        "type": "message", "agent": "user", "to": "host",
        "text": req.content, "payload": {"role": "user"},
    }], db)
    snap = dict(row.student_snapshot or {})
    briefing = dict(row.briefing or {})
    category = str(row.category)
    question = req.content.strip()

    async def work(emit):
        await engine.run_message(
            emit, snapshot=snap, category=category, briefing=briefing,
            history=history, question=question, meta=meta,
        )
        await _update_session(sid, status="chatting")

    return _stream_response(sid, work)


@router.post("/sessions/{sid}/interview/start", summary="开始模拟面试（SSE：组卷 + 第一题）")
async def interview_start(
    sid: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await _own_session(db, sid, me)
    if row.status not in ("ready", "chatting", "interviewing", "reported"):
        raise HTTPException(status_code=409, detail="专家团还在入场，请稍候")
    meta = dict(row.meta or {})
    if str(meta.get("mode") or "chat") != "interview":
        raise HTTPException(status_code=409, detail="本次会诊不是模拟面试模式")
    prior = dict(meta.get("interview") or {})
    if prior.get("state") in ("asking", "finished"):
        raise HTTPException(status_code=409, detail="本轮面试已经开始，请继续作答")
    snap = dict(row.student_snapshot or {})
    briefing = dict(row.briefing or {})
    category = str(row.category)

    async def work(emit):
        iv = await engine.run_interview_start(
            emit, snapshot=snap, category=category, briefing=briefing, meta=meta,
        )
        m = dict(meta)
        m["interview"] = iv
        await _update_session(sid, status="interviewing", meta=m)

    return _stream_response(sid, work)


@router.post("/sessions/{sid}/interview/answer", summary="提交本题作答（SSE：逐题评分 + 下一题）")
async def interview_answer(
    sid: str,
    req: AnswerReq,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await _own_session(db, sid, me)
    meta = dict(row.meta or {})
    if str(meta.get("mode") or "chat") != "interview":
        raise HTTPException(status_code=409, detail="本次会诊不是模拟面试模式")
    iv = dict(meta.get("interview") or {})
    if iv.get("state") != "asking":
        raise HTTPException(status_code=409, detail="当前没有正在等待作答的题目")
    content = req.content.strip()
    await _append_events(sid, [{
        "type": "message", "agent": "user", "to": "judge",
        "text": content,
        "payload": {"role": "user", "interview_index": iv.get("index", 0)},
    }], db)
    snap = dict(row.student_snapshot or {})
    briefing = dict(row.briefing or {})
    category = str(row.category)

    async def work(emit):
        iv2 = await engine.run_interview_answer(
            emit, snapshot=snap, category=category, briefing=briefing,
            meta=meta, interview=iv, answer=content,
        )
        m = dict(meta)
        m["interview"] = iv2
        await _update_session(sid, status="interviewing", meta=m)

    return _stream_response(sid, work)


@router.post("/sessions/{sid}/report", summary="生成评审报告（SSE：证据链 + 逐项评分）")
async def make_report(
    sid: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await _own_session(db, sid, me)
    if row.status not in ("ready", "chatting", "interviewing", "reported"):
        raise HTTPException(status_code=409, detail="专家团还在入场，请稍候")
    history = await _history(db, sid)
    snap = dict(row.student_snapshot or {})
    briefing = dict(row.briefing or {})
    category = str(row.category)
    meta = dict(row.meta or {})
    interview = dict(meta.get("interview") or {})
    user_id, course_id = int(row.user_id), str(row.course_id)

    async def work(emit):
        rep = await engine.run_report(
            emit, snapshot=snap, category=category, briefing=briefing, history=history,
            interview=interview, meta=meta,
        )
        await _save_report(sid, user_id, course_id, category, rep, engine.report_markdown(rep))
        await _collect_elite(sid, category, course_id, meta, rep)
        await _update_session(sid, status="reported")

    return _stream_response(sid, work)
