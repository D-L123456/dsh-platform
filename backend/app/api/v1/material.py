"""教材接口：上传 / 预览 / 切块 / 匹配 / 按章节建图。

路径一律挂在 `/api/v1/material/{course_id}` 下，学生和教师共用同一个前缀 ——
预览和阅读是行为，权限差异放在单个写接口上（upload / match / build-graph 要教师）。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response

from app.core.access import require_course_editor, require_course_reader
from app.core.deps import CurrentUser, current_user
from app.services import material as mat
from app.services import ocr_job
from app.services import textbook as tb
from app.services import pack_ops
from app.services.packs import PackError, get_store

router = APIRouter()


def _load(course_id: str):
    try:
        return get_store().load(course_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail=f"课程不存在：{course_id}（{exc}）")


def _parse_pages(spec: str) -> List[int]:
    """\"1-40,60\" → [1..40, 60]"""
    out: List[int] = []
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            try:
                lo, hi = int(a), int(b)
            except ValueError:
                continue
            if lo > hi:
                lo, hi = hi, lo
            out.extend(range(lo, min(hi, lo + 2000) + 1))
        else:
            try:
                out.append(int(part))
            except ValueError:
                continue
    return sorted(set(p for p in out if p > 0))



# --------------------------------------------------------------------------
# 上传
# --------------------------------------------------------------------------
@router.post("/{course_id}/upload", summary="上传教材（PDF/DOCX/MD）→ 抽文字 → 切块 → 向量化")
async def upload_material(
    course_id: str,
    file: UploadFile = File(...),
    embed: bool = Query(True, description="是否调用 bge-m3 向量化（关掉可先看切块效果，秒回）"),
    _: CurrentUser = Depends(require_course_editor),
):
    _load(course_id)

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="文件是空的")
    if len(raw) > 300 * 1024 * 1024:
        raise HTTPException(status_code=422, detail="文件超过 300MB，请先压缩或拆分")

    import asyncio

    try:
        # 抽文字是大文件的主要开销（PDF 上百页要几秒），放线程里跑
        meta = await asyncio.to_thread(
            mat.ingest_file, course_id, file.filename or "source.pdf", raw, embed=embed
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    return {
        "ok": True,
        **meta,
        "preview_url": f"/api/v1/material/{course_id}/page/1",
        "file_url": f"/api/v1/material/{course_id}/file",
    }


# --------------------------------------------------------------------------
# 读取
# --------------------------------------------------------------------------
@router.get("/{course_id}/meta", summary="教材概况：页数、是否有文字层、块数")
async def material_meta(course_id: str, _: CurrentUser = Depends(require_course_reader)):
    return mat.summarize(course_id)


@router.get("/{course_id}/file", summary="教材原件（供浏览器内置阅读器预览，图片天然支持）")
async def material_file(course_id: str, _: CurrentUser = Depends(require_course_reader)):
    src = mat.source_path(course_id)
    if not src:
        raise HTTPException(status_code=404, detail="这门课还没有导入教材")
    media = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".doc": "application/msword",
        ".md": "text/markdown; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
    }.get(src.suffix.lower(), "application/octet-stream")
    # inline：浏览器直接打开而不是下载；扫描版整页是图，阅读器会自己渲
    return FileResponse(str(src), media_type=media, headers={"Content-Disposition": "inline"})


@router.get("/{course_id}/page/{page}", summary="渲染某一页（懒生成 + 磁盘缓存）")
async def material_page(
    course_id: str,
    page: int,
    dpi: int = Query(100, ge=60, le=200),
    fmt: str = Query("jpeg", pattern="^(jpeg|png)$"),
    _: CurrentUser = Depends(require_course_reader),
):
    data = mat.render_page(course_id, page, dpi, fmt)
    if not data:
        raise HTTPException(status_code=404, detail=f"第 {page} 页不存在，或这门课的教材不是 PDF")
    return Response(
        content=data,
        media_type="image/jpeg" if fmt == "jpeg" else "image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/{course_id}/text", summary="教材正文（Word / Markdown：按章节返回文字）")
async def material_text(course_id: str, _: CurrentUser = Depends(require_course_reader)):
    """给阅读器用的纯文字正文。

    为什么单开一个接口而不是让前端读 chunks：chunk 是**检索**单位（620 字带重叠，
    句子会被切断），拿它当书读会出现"同一段话出现两遍"。这里直接返回解析出来的
    章节结构（标题 + 正文），前端按章节排版即可。
    """
    import asyncio

    src = mat.source_path(course_id)
    if not src:
        raise HTTPException(status_code=404, detail="这门课还没有导入教材")
    if src.suffix.lower() == ".pdf":
        # PDF 有页图，阅读器走 /page/{n}，不需要这条通路
        return {"ok": True, "kind": "pdf", "sections": [], "truncated": False}

    from app.services.textbook_formats import parse_any

    try:
        secs = await asyncio.to_thread(parse_any, str(src))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"解析失败：{exc}")

    # 整本教材几十万字，一次性灌给浏览器会卡；超出上限就截断并如实告知
    LIMIT = 400_000
    out: List[Dict[str, Any]] = []
    used = 0
    truncated = False
    for sec in secs:
        content = sec.content or ""
        if used + len(content) > LIMIT:
            content = content[: max(0, LIMIT - used)]
            truncated = True
        out.append({"title": sec.title, "chapter": getattr(sec, "chapter", ""), "content": content})
        used += len(content)
        if truncated:
            break
    return {"ok": True, "kind": "text", "sections": out, "truncated": truncated}


@router.get("/{course_id}/chunks", summary="教材切块（不含向量）")
async def material_chunks(
    course_id: str,
    page: Optional[int] = Query(None, description="只取某一页的块"),
    limit: int = Query(200, ge=1, le=1000),
    _: CurrentUser = Depends(require_course_reader),
):
    cp = mat.chunks_path(course_id)
    if not cp.exists():
        return {"ok": True, "total": 0, "items": []}
    chunks = json.loads(cp.read_text(encoding="utf-8"))
    if page is not None:
        chunks = [c for c in chunks if c.get("page") == page]
    items = [{k: v for k, v in c.items() if k != "vector"} for c in chunks[:limit]]
    return {"ok": True, "total": len(chunks), "items": items}


@router.get("/{course_id}/chapters", summary="按块标题推出章节树（不调模型）")
async def material_chapters(course_id: str, _: CurrentUser = Depends(require_course_reader)):
    cp = mat.chunks_path(course_id)
    if not cp.exists():
        return {"ok": True, "chapters": []}
    chunks = json.loads(cp.read_text(encoding="utf-8"))
    chs = mat.chapters_from_chunks(chunks)
    return {"ok": True, "chapters": chs, "count": len(chs)}


# --------------------------------------------------------------------------
# OCR（扫描版教材）
#
# 一本书要跑 25~30 分钟，所以是「起作业 → 轮询进度」。
# 前端每 1.5s 调一次 status，拿到 done/total 画进度条；
# 每页结果落盘，中断后可续跑（重跑时已识别的页直接跳过）。
# --------------------------------------------------------------------------
@router.post("/{course_id}/ocr/start", summary="开始 OCR（扫描版教材）：逐页识别 → 分章 → 切块 → 向量化")
async def material_ocr_start(
    course_id: str,
    pages: Optional[str] = Query(None, description="只识别这些页，如 \"1-40,60\"；不传则整本"),
    dpi: int = Query(0, ge=0, le=220, description="渲染分辨率，0 = 用配置默认值"),
    _: CurrentUser = Depends(require_course_editor),
):
    _load(course_id)
    if not ocr_job.gateway.enabled():
        raise HTTPException(
            status_code=503,
            detail="没有配置校内模型网关的 key（GATEWAY_API_KEY），OCR 不可用",
        )

    sel = None
    if pages:
        sel = _parse_pages(pages)
        if not sel:
            raise HTTPException(status_code=422, detail="pages 格式不对，示例：1-40,60,62")
    try:
        st = ocr_job.start(course_id, sel, dpi)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"ok": True, **st}


@router.get("/{course_id}/ocr/status", summary="OCR 进度")
async def material_ocr_status(course_id: str, _: CurrentUser = Depends(require_course_reader)):
    st = ocr_job.state(course_id)
    total = st.get("total") or 0
    st["percent"] = int(round((st.get("done", 0) / total) * 100)) if total else 0
    return {"ok": True, **st}


@router.post("/{course_id}/ocr/cancel", summary="取消 OCR（已识别的页保留）")
async def material_ocr_cancel(course_id: str, _: CurrentUser = Depends(require_course_editor)):
    ocr_job.cancel(course_id)
    return {"ok": True, **ocr_job.state(course_id)}


@router.get("/{course_id}/structure", summary="章节结构（OCR 后由模型校正过）")
async def material_structure(course_id: str, _: CurrentUser = Depends(require_course_reader)):
    struct = ocr_job.structure(course_id)
    chs = struct.get("chapters") or []
    return {
        "ok": True,
        "chapters": chs,
        "count": len(chs),
        "sections": sum(len(c.get("sections") or []) for c in chs),
        "toc": struct.get("toc") or [],
    }


def _clean_title(v: Any, where: str) -> str:
    s = str(v or "").strip()
    if not s:
        raise HTTPException(status_code=422, detail=f"{where}：标题不能为空")
    if len(s) > 120:
        raise HTTPException(status_code=422, detail=f"{where}：标题太长（最多 120 字）")
    return s


def _clean_page(v: Any, where: str) -> int:
    try:
        n = int(v or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail=f"{where}：页码必须是数字") from None
    if n < 0 or n > 99999:
        raise HTTPException(status_code=422, detail=f"{where}：页码超出范围")
    return n


@router.put("/{course_id}/structure", summary="编辑章节结构（老师手动校正 OCR 结果）")
async def material_structure_save(
    course_id: str,
    payload: Dict[str, Any],
    user: CurrentUser = Depends(require_course_editor),
):
    """
    整棵树整体覆盖写，不做增量 patch —— 前端本来就是"编辑一份草稿再整体保存"，
    这样也不会出现"改了三处、后端只认了两处"的半状态。

    `toc` / `offset` / `source` 这些 OCR 产物不在编辑范围内，原样保留。
    """
    raw = payload.get("chapters")
    if not isinstance(raw, list):
        raise HTTPException(status_code=422, detail="缺少 chapters 数组")
    allow_empty = bool(payload.get("allow_empty"))
    if not raw and not allow_empty:
        # 默认拦住"手滑删光"；前端清空整本时会显式带 allow_empty=true（带二次确认）
        raise HTTPException(status_code=422, detail="至少要保留一章")
    if len(raw) > 800:
        raise HTTPException(status_code=422, detail="章数过多（最多 800）")

    chapters: List[Dict[str, Any]] = []
    for ci, ch in enumerate(raw, start=1):
        if not isinstance(ch, dict):
            raise HTTPException(status_code=422, detail=f"第 {ci} 章：格式不对")
        title = _clean_title(ch.get("title"), f"第 {ci} 章")
        page = _clean_page(ch.get("page"), f"第 {ci} 章")
        secs_raw = ch.get("sections") or []
        if not isinstance(secs_raw, list):
            raise HTTPException(status_code=422, detail=f"第 {ci} 章：sections 必须是数组")
        sections: List[Dict[str, Any]] = []
        for si, sec in enumerate(secs_raw, start=1):
            if not isinstance(sec, dict):
                raise HTTPException(status_code=422, detail=f"第 {ci} 章 第 {si} 节：格式不对")
            sections.append({
                "title": _clean_title(sec.get("title"), f"第 {ci} 章 第 {si} 节"),
                # 节没填页码就跟章走，比留 0 更接近真实位置
                "page": _clean_page(sec.get("page"), f"第 {ci} 章 第 {si} 节") or page,
            })
        chapters.append({
            "title": title,
            "page": page,
            "part": str(ch.get("part") or "").strip(),
            "sections": sections,
        })

    old = ocr_job.structure(course_id) or {}
    out: Dict[str, Any] = {
        "chapters": chapters,
        "toc": old.get("toc") or [],
        "offset": old.get("offset") or 0,
        "source": old.get("source") or "manual",
        "edited_at": int(time.time()),
        "edited_by": getattr(user, "id", 0),
    }

    path = ocr_job.ocr_dir(course_id) / "structure.json"
    try:
        if path.exists():
            # 保留一份上一次的：老师改错了还能手工回滚，不至于把 OCR 半小时的成果弄丢
            path.with_suffix(".json.bak").write_bytes(path.read_bytes())
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"写入失败：{exc}") from exc

    return {
        "ok": True,
        "chapters": chapters,
        "count": len(chapters),
        "sections": sum(len(c.get("sections") or []) for c in chapters),
        "toc": out["toc"],
    }


@router.post("/{course_id}/textbook/purge-nodes", summary="删除教材导入生成的知识点（按章标题）")
async def material_purge_nodes(
    course_id: str,
    payload: Dict[str, Any],
    _: CurrentUser = Depends(require_course_editor),
):
    """
    知识图谱页「删除本章」的联动：把这一章生成/挂接的知识点从图谱里清掉。

    范围判定（双保险，防止误删老师手编的节点）：
    - 只删**描述带「来自教材」标记**的节点（content.py 统一打标，老师改过描述即视为自己的）；
    - 小节知识点来自教材库资产里该章各小节挂的 node_ids；
    - 章父节点按描述「来自教材章节「标题」」精确匹配。
    传入空 chapters 数组 = 清掉全部教材导入生成的节点（清空整本重来）。
    """
    titles = payload.get("chapters")
    if not isinstance(titles, list):
        raise HTTPException(status_code=422, detail="缺少 chapters 数组")
    titles = [str(t or "").strip() for t in titles if str(t or "").strip()]

    asset = tb.load_asset(course_id) or {}
    node_ids: set[str] = set()
    if titles:
        want = set(titles)
        for s in asset.get("sections") or []:
            if str(s.get("chapter") or "").strip() in want:
                node_ids.update(s.get("node_ids") or [])
        node_ids.update(
            n.id
            for n in (pack_ops.load_for_edit(course_id).knowledge.nodes)
            if (n.description or "").startswith("来自教材章节「")
            and str(n.description or "").strip()[len("来自教材章节「"):-1].strip() in want
        )
    else:
        # 清空整本：所有带「来自教材」标记的节点
        node_ids.update(
            n.id
            for n in (pack_ops.load_for_edit(course_id).knowledge.nodes)
            if (n.description or "").startswith("来自教材")
        )

    # 圈范围时读一次即可（映射是只读的）；真正动手前在锁内重新加载、重新校验白名单
    pack = pack_ops.load_for_edit(course_id)
    allowed = {
        n.id for n in pack.knowledge.nodes if (n.description or "").startswith("来自教材")
    }
    doomed = node_ids & allowed
    # 导入作业全程持这把锁；清理也要拿，防止和正在跑的导入互相覆盖
    async with pack_ops.lock_for(course_id):
        pack = pack_ops.load_for_edit(course_id)
        allowed = {
            n.id for n in pack.knowledge.nodes if (n.description or "").startswith("来自教材")
        }
        doomed = node_ids & allowed
        removed = pack_ops.remove_nodes(pack, doomed)
        saved = pack_ops.save_pack(pack, course_id)
    return {
        "ok": True,
        "removed": removed,
        "chapters": titles or ["（全部）"],
        **saved,
    }


# --------------------------------------------------------------------------
# 匹配 / 建图
# --------------------------------------------------------------------------
@router.post("/{course_id}/match", summary="知识点 ↔ 教材段落 向量匹配")
async def material_match(
    course_id: str,
    top_k: int = Query(3, ge=1, le=8),
    min_score: float = Query(0.42, ge=0.0, le=1.0),
    _: CurrentUser = Depends(require_course_editor),
):
    pack = _load(course_id)
    cp = mat.chunks_path(course_id)
    if not cp.exists():
        raise HTTPException(status_code=404, detail="还没有切块，请先导入教材")
    chunks = json.loads(cp.read_text(encoding="utf-8"))
    if not chunks:
        raise HTTPException(status_code=422, detail="教材没有文字层，无法做段落匹配")
    if not any(c.get("vector") for c in chunks):
        # 上传时可能关了向量化，这里补算
        vecs = mat.embed_texts([c["text"] for c in chunks])
        for c, v in zip(chunks, vecs):
            c["vector"] = v
        cp.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")

    nodes = [{"id": n.id, "name": n.name, "description": n.description} for n in pack.knowledge.nodes]
    hits = mat.match_nodes(chunks, nodes, top_k=top_k, min_score=min_score)
    return {
        "ok": True,
        "matched_nodes": len(hits),
        "total_nodes": len(nodes),
        "matches": hits,
    }
