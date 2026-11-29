"""课程知识库接口（AI 助学的检索底座）。

- `GET /{course_id}/stats`  ：教材块 / 知识点 / 章节各多少，向量建了多少
- `GET /{course_id}/search` ：按问题检索，返回带页码与章节的片段

前端用 search 做「AI 到底参考了什么」的预览；正式回答时由 `ai.py` 内部调用同一套检索。
权限与教材接口一致：登录 + 能读这门课。
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import can_read_content, require_course_row
from app.core.database import get_db
from app.core.deps import CurrentUser, current_user
from app.services import kb
from app.services.packs import PackError, PackNotFound, get_store

router = APIRouter()


def _load_pack(course_id: str):
    try:
        return get_store().load(course_id)
    except PackNotFound:
        raise HTTPException(status_code=404, detail="学科包不存在：" + course_id)
    except PackError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


async def _guard(course_id: str, me: CurrentUser, db: AsyncSession) -> None:
    await require_course_row(db, course_id)
    if not await can_read_content(me, course_id, db):
        raise HTTPException(
            status_code=403,
            detail="你还没有加入这门课程。请先在选课中心选课，或向任课老师申请",
        )


@router.get("/{course_id}/stats", summary="知识库规模（教材块 / 知识点 / 章节）")
async def kb_stats(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _guard(course_id, me, db)
    # _load_pack 要解析整份 YAML + Pydantic（大课约 1.3 秒），必须和索引构建
    # 一起放进线程，否则会卡住事件循环，连 manifest/meta 都跟着排队。
    def _work():
        return kb.stats(course_id, _load_pack(course_id))
    stats = await asyncio.to_thread(_work)
    return {"ok": True, **stats}


@router.get("/{course_id}/search", summary="按问题检索课程知识库")
async def kb_search(
    course_id: str,
    q: str = Query(..., min_length=1, description="学生的问题或关键词"),
    k: int = Query(6, ge=1, le=12),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    await _guard(course_id, me, db)
    def _work():
        return kb.search(course_id, _load_pack(course_id), q, k)
    hits = await asyncio.to_thread(_work)
    return {"ok": True, "query": q, "hits": hits}
