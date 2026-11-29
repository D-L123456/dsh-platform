"""扫描版教材的 OCR 作业：逐页识别 → 推章节结构 → 切块 → 向量化。

为什么是「后台作业 + 轮询进度」而不是一个同步接口：

一本 584 页的扫描书，实测单页 2~3.5 秒、并发到 6 后总吞吐约 0.34 页/秒，
整本要 25~30 分钟。任何 HTTP 请求都撑不到那么久（前端 300s、网关 180s、
代理层更短），同步接口只会让老师看到"失败"，而后台其实还在好好跑。

所以拆成三件事：
- `start()`  立刻返回，起一个线程去干活；
- `state()`  秒回当前进度，前端 1.5s 轮一次；
- 每页结果单独落盘（`ocr/{页码}.md`），**中断后可续跑**，
  重跑同一本书时已有页直接跳过 —— 调试和二次导入都省事。
"""

from __future__ import annotations

import json
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings
from app.services import book_structure, gateway
from app.services import material as mat

#: 课程 → 作业状态。进程内单例即可：uvicorn 单进程，且同一门课同时只允许一个作业。
_STATES: Dict[str, Dict[str, Any]] = {}
_CANCEL: Dict[str, bool] = {}
_LOCK = threading.Lock()


def ocr_dir(course_id: str) -> Path:
    d = mat.course_dir(course_id) / "ocr"
    d.mkdir(parents=True, exist_ok=True)
    return d


def page_file(course_id: str, page: int) -> Path:
    return ocr_dir(course_id) / f"{page:04d}.md"


def state_path(course_id: str) -> Path:
    return ocr_dir(course_id) / "state.json"


def _save_state(course_id: str) -> None:
    st = _STATES.get(course_id) or {}
    try:
        # 先写临时文件再替换：前端可能正好在读，避免读到半个 JSON
        tmp = state_path(course_id).with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(state_path(course_id))
    except Exception:
        pass


def _default_state(course_id: str) -> Dict[str, Any]:
    return {
        "status": "idle",
        "total": 0,
        "done": 0,
        "failed": 0,
        "msg": "",
        "started_at": 0,
        "finished_at": 0,
        "chapters": 0,
        "chunks": 0,
        "embedded": 0,
        "engine": settings.GATEWAY_OCR_MODEL,
    }


def state(course_id: str) -> Dict[str, Any]:
    with _LOCK:
        st = _STATES.get(course_id)
        if st is None:
            # 进程重启后从磁盘捡回来，否则前端会以为"从没跑过"
            cached = _default_state(course_id)
            p = state_path(course_id)
            if p.exists():
                try:
                    cached.update(json.loads(p.read_text(encoding="utf-8")))
                    if cached.get("status") == "running":
                        cached["status"] = "interrupted"
                        cached["msg"] = "上次任务被中断（服务重启），可重新开始，已识别的页会跳过"
                except Exception:
                    pass
            _STATES[course_id] = cached
            st = cached
    out = dict(st)
    # 已缓存页数实时算：中断续跑时前端能看到"已完成 N 页"
    if out.get("status") in ("running", "interrupted", "done"):
        out["pages_cached"] = _cached_pages(course_id)
    return out


def _cached_pages(course_id: str) -> int:
    try:
        return sum(1 for p in ocr_dir(course_id).glob("*.md"))
    except Exception:
        return 0


def cancel(course_id: str) -> None:
    _CANCEL[course_id] = True


#: 每个线程各持一个 PDF 句柄。
#: 两个原因必须这么干：
#:   1. `fitz.Document` 不是线程安全的，共享会偶发崩溃；
#:   2. 这份 PDF 有 186MB，`fitz.open()` 一次约 1~2 秒 ——
#:      584 页每页重开一次，光打开文件就浪费 15 分钟。
_local = threading.local()


def _doc_for(src: Path):
    import fitz

    key = str(src)
    doc = getattr(_local, "doc", None)
    if doc is None or getattr(_local, "key", None) != key:
        doc = fitz.open(key)
        _local.doc = doc
        _local.key = key
    return doc


def close_thread_doc() -> None:
    doc = getattr(_local, "doc", None)
    if doc is not None:
        try:
            doc.close()
        except Exception:
            pass
        _local.doc = None
        _local.key = None


def _page_image(src: Path, page: int, dpi: int) -> Tuple[bytes, str]:
    """取第 page 页的图像。返回 (字节, mime)。

    扫描版 PDF 的每一页就是**一张嵌进去的原始 JPEG**。直接 `extract_image`
    把它抠出来是 0.00 秒；走 `get_pixmap(dpi=140)` 重新渲染是 **4 秒**
    （解码 + 缩放 + PNG 编码），584 页光渲染就 40 分钟，而且期间占满 CPU，
    同一进程里的其它接口会被拖到十几秒才响应（实测 /meta 21s、/status 35s）。

    只有"一页里有多张图"或"抽不出图"时才退回渲染。
    """
    doc = _doc_for(src)
    p = doc[page - 1]
    imgs = p.get_images(full=True)
    if len(imgs) == 1:
        try:
            info = doc.extract_image(imgs[0][0])
        except Exception:
            info = None
        if info and info.get("image") and (info.get("width") or 0) >= 900:
            ext = (info.get("ext") or "png").lower()
            if ext in ("jpeg", "jpg", "png"):
                return info["image"], "image/jpeg" if ext in ("jpeg", "jpg") else "image/png"

    pix = p.get_pixmap(dpi=min(dpi, 120))
    return pix.tobytes("png"), "image/png"


def _ocr_one(src: Path, course_id: str, page: int, dpi: int) -> Tuple[int, bool, str]:
    """识别一页并落盘。返回 (页码, 是否成功, 错误)。"""
    if _CANCEL.get(course_id):
        return page, False, "cancelled"
    f = page_file(course_id, page)
    if f.exists():
        return page, True, ""
    try:
        img, mime = _page_image(src, page, dpi)
        md = gateway.ocr_image(img, mime)
        f.write_text(md or "", encoding="utf-8")
        return page, True, ""
    except Exception as exc:  # noqa: BLE001
        return page, False, f"{type(exc).__name__}: {str(exc)[:100]}"


def _run(course_id: str, pages: Optional[List[int]], dpi: int) -> None:
    st = _STATES[course_id]
    try:
        src = mat.source_path(course_id)
        if not src or src.suffix.lower() != ".pdf":
            st.update(
                status="error",
                msg="这本教材不是 PDF：Word 本身带文字层，直接建图即可；"
                    "若是整页图片版的 Word，请另存为 PDF 后再识别",
            )
            return

        import fitz

        doc = fitz.open(str(src))
        total = doc.page_count
        doc.close()

        target = pages or list(range(1, total + 1))
        with _LOCK:
            st.update(total=len(target), done=0, failed=0, msg="正在识别页面…")

        failures: List[str] = []
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=max(1, settings.OCR_CONCURRENCY)) as ex:
            futures = [ex.submit(_ocr_one, src, course_id, p, dpi) for p in target]
            for fut in futures:
                page, ok, err = fut.result()
                with _LOCK:
                    if ok:
                        st["done"] += 1
                    else:
                        st["failed"] += 1
                        if err != "cancelled" and len(failures) < 8:
                            failures.append(f"第 {page} 页：{err}")
                    done_now = st["done"] + st["failed"]
                    el = max(0.1, time.time() - t0)
                    speed = done_now / el
                    left = (len(target) - done_now) / speed if speed > 0 else 0
                    st["msg"] = (
                        f"识别页面 {done_now}/{len(target)}，"
                        f"约剩 {int(left // 60)} 分 {int(left % 60)} 秒"
                    )
                if _CANCEL.get(course_id):
                    break

        if _CANCEL.get(course_id):
            with _LOCK:
                st.update(status="cancelled", msg="已取消，已识别的页已保存，可继续")
            return

        # ---- 组装 ----
        with _LOCK:
            st["msg"] = "正在整理章节结构…"
        pages_md: List[Tuple[int, str]] = []
        for p in range(1, total + 1):
            f = page_file(course_id, p)
            pages_md.append((p, f.read_text(encoding="utf-8") if f.exists() else ""))

        # 目录骨架 + 正文定页（确定性算法，不用模型，不会漏章）
        struct = book_structure.build_structure(pages_md)
        chapters = struct.get("chapters", [])

        # 模型只做标题错字修正：条数必须一一对应，结构由算法决定。
        # 之前用"让模型重排整个章节树"，实测会把靠后的章整段吃掉。
        with _LOCK:
            st["msg"] = f"正在校正 {len(chapters)} 个标题…"
        fixed = book_structure.polish_titles(chapters)
        struct["title_fixed"] = fixed

        # ---- 切块（用 OCR 文本，带页码）----
        with _LOCK:
            st["msg"] = "正在切块…"
        texts = [md for _no, md in pages_md]
        chunks = mat.build_chunks(texts, has_text=any(t.strip() for t in texts))

        # ---- 向量化 ----
        embedded = 0
        if chunks:
            with _LOCK:
                st["msg"] = f"正在向量化 {len(chunks)} 个块…"
            try:
                vecs = mat.embed_texts([c["text"] for c in chunks])
                for c, v in zip(chunks, vecs):
                    c["vector"] = v
                embedded = len(vecs)
            except Exception as exc:  # noqa: BLE001
                st["msg"] = f"向量化失败（切块仍可用）：{str(exc)[:80]}"

        mat.chunks_path(course_id).write_text(
            json.dumps(chunks, ensure_ascii=False), encoding="utf-8"
        )
        (ocr_dir(course_id) / "structure.json").write_text(
            json.dumps(struct, ensure_ascii=False, indent=1), encoding="utf-8"
        )

        meta = mat.load_meta(course_id)
        meta.update(
            ocr=True,
            ocr_model=settings.GATEWAY_OCR_MODEL,
            ocr_pages=len(target),
            has_text=True,
            chunks=len(chunks),
            embedded=embedded,
            chapters=len(chapters),
            note=(
                f"已用 {settings.GATEWAY_OCR_MODEL} 识别 {len(target)} 页；"
                f"识别出 {len(chapters)} 章、{len(chunks)} 个段落块"
            ),
        )
        mat.save_meta(course_id, meta)

        with _LOCK:
            st.update(
                status="done",
                chapters=len(chapters),
                chunks=len(chunks),
                embedded=embedded,
                failed=len(failures),
                msg=(
                    f"完成：{len(chapters)} 章、{len(chunks)} 块、"
                    f"{embedded} 块已向量化"
                    + (f"；{len(failures)} 页失败（可重试）" if failures else "")
                ),
                finished_at=time.time(),
                failures=failures,
            )
    except Exception as exc:  # noqa: BLE001
        with _LOCK:
            st.update(
                status="error",
                msg=f"{type(exc).__name__}: {str(exc)[:200]}",
                finished_at=time.time(),
            )
        traceback.print_exc()
    finally:
        _save_state(course_id)
        _CANCEL.pop(course_id, None)


def start(course_id: str, pages: Optional[List[int]] = None, dpi: int = 0) -> Dict[str, Any]:
    """起一个 OCR 作业。已有作业在跑时直接返回当前状态（幂等）。"""
    if not gateway.enabled():
        raise RuntimeError("没有配置校内模型网关的 key（GATEWAY_API_KEY）")

    with _LOCK:
        st = _STATES.get(course_id)
        if st and st.get("status") == "running":
            return dict(st)
        fresh = _default_state(course_id)
        fresh.update(status="running", started_at=time.time(), msg="准备中…")
        _STATES[course_id] = fresh
        _CANCEL[course_id] = False

    threading.Thread(
        target=_run,
        args=(course_id, pages, dpi or settings.OCR_DPI),
        name=f"ocr-{course_id}",
        daemon=True,
    ).start()
    return state(course_id)


def structure(course_id: str) -> Dict[str, Any]:
    """读已生成的章节结构；没有就现场用缓存页推一遍（不调模型）。"""
    p = ocr_dir(course_id) / "structure.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    pages: List[Tuple[int, str]] = []
    for f in sorted(ocr_dir(course_id).glob("*.md")):
        try:
            pages.append((int(f.stem), f.read_text(encoding="utf-8")))
        except Exception:
            continue
    if not pages:
        return {"chapters": [], "toc": []}
    return book_structure.build_structure(pages)
