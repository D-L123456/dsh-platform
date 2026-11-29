"""题型插件接口。

老师后台据此渲染「选择题型 -> 自动生成表单」的交互：
`editor_schema` 是标准 JSON Schema，前端表单渲染器可直接消费。
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Body, HTTPException

from app.services.question_types import EvalContext, registry

router = APIRouter()


@router.get("/", summary="列出全部题型（含出题表单 Schema）")
async def list_types():
    metas = registry.list_meta()
    return {"count": len(metas), "types": metas}


@router.get("/grouped", summary="按类别分组的题型")
async def grouped_types():
    return {"groups": registry.grouped_meta()}


@router.get("/{type_id}", summary="获取单个题型定义")
async def get_type(type_id: str):
    qt = registry.get(type_id)
    if qt is None:
        raise HTTPException(status_code=404, detail=f"未注册的题型：{type_id}")
    return qt.to_meta()


@router.post("/{type_id}/validate", summary="校验题目 payload（出题时即时校验）")
async def validate_payload(type_id: str, payload: Dict[str, Any] = Body(...)):
    if registry.get(type_id) is None:
        raise HTTPException(status_code=404, detail=f"未注册的题型：{type_id}")
    problems = await registry.validate_item(type_id, payload)
    return {"ok": not problems, "problems": problems}


@router.post("/{type_id}/preview", summary="试答判分（老师后台预览）")
async def preview(type_id: str, body: Dict[str, Any] = Body(...)):
    """body = {payload: {...}, answer: ...}；不需要登录，仅用于出题预览。"""
    if registry.get(type_id) is None:
        raise HTTPException(status_code=404, detail=f"未注册的题型：{type_id}")
    payload = body.get("payload") or {}
    answer = body.get("answer")
    verdict = await registry.evaluate(
        {"type": type_id, "payload": payload}, answer, EvalContext()
    )
    return verdict.to_dict()
