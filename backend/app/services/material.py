"""教材管理：存储、页面渲染、切块、向量化、与知识点匹配。

设计取舍：

- **原件只存一份**，页面图按需渲染并落盘缓存（584 页的扫描书全渲染一次要 400MB，
  但用户通常只看几页，所以用 `pages/{n}.png` 懒生成）。
- **切块保留页码**：每个块必须能回答"这段来自第几页"，否则做不了"点节点跳原文"。
- **扫描版不假装能切**：没有文字层时 `chunks` 为空、`has_text=False`，
  前端据此切成"预览 + 手工划章"模式，而不是给一堆空块。
- 向量存 JSON（`chunks.json`），不引向量库 —— 一本教材几百个块，
  内存里算余弦足够；引 FAISS/pgvector 会让部署多一个组件。
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.config import settings

#: backend/data/materials/<course_id>/
MATERIAL_ROOT = Path(__file__).resolve().parents[2] / "data" / "materials"

#: 教材允许上传的格式。Word 两代都在（.docx / .doc）+ 纯文本三类 + PDF：
#: 老师手里的教材就是这几种，多一种少一种都直接影响"敢不敢点上传"。
SUPPORTED_EXT = {".pdf", ".docx", ".doc", ".md", ".markdown", ".txt"}

#: 切块目标长度（字符）。中文教材一段 500~700 字，正好是"一个知识点"的粒度。
CHUNK_SIZE = 620
CHUNK_OVERLAP = 80


# --------------------------------------------------------------------------
# 路径
# --------------------------------------------------------------------------
def course_dir(course_id: str) -> Path:
    d = MATERIAL_ROOT / course_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def meta_path(course_id: str) -> Path:
    return course_dir(course_id) / "meta.json"


def chunks_path(course_id: str) -> Path:
    return course_dir(course_id) / "chunks.json"


def source_path(course_id: str) -> Optional[Path]:
    """按固定文件名找原件。

    不要从 meta 里读文件名：上传流程是「存原件 → 抽文字 → 写 meta」，
    中间那一步 meta 还不存在，依赖它会导致第一次上传永远读不到文件（pages=0）。
    """
    d = course_dir(course_id)
    for ext in SUPPORTED_EXT:
        p = d / ("source" + ext)
        if p.exists():
            return p
    return None


def load_meta(course_id: str) -> Dict[str, Any]:
    p = meta_path(course_id)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_meta(course_id: str, meta: Dict[str, Any]) -> None:
    meta_path(course_id).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")


# --------------------------------------------------------------------------
# 导入
# --------------------------------------------------------------------------
def store_source(course_id: str, filename: str, data: bytes) -> str:
    """存原件，返回相对文件名。同名覆盖。"""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXT:
        raise ValueError(f"不支持的格式 {ext}，支持 pdf / docx / doc / md / txt")
    name = "source" + ext
    # 换格式重传 = 换教材：旧原件必须删掉，否则 source_path() 可能先命中旧的
    # source.pdf，老师传了 Word 却还在解析上一本 PDF。
    for old_ext in SUPPORTED_EXT:
        if old_ext == ext:
            continue
        stale = course_dir(course_id) / ("source" + old_ext)
        if stale.exists():
            stale.unlink()
    (course_dir(course_id) / name).write_bytes(data)
    return name


def ingest_file(course_id: str, filename: str, data: bytes, *, embed: bool = False) -> Dict[str, Any]:
    """存原件 → 抽文字 → 切块 →（可选）向量化 → 写 meta，返回 meta。

    上传接口和「教材导入」共用这一条：老师在知识图谱页导完 Word，点「教材」要能
    立刻读到原文 —— 两条路各存一份的话，导入完是看不到书的。
    """
    name = store_source(course_id, filename, data)
    pages, has_text = read_page_texts(course_id)
    chunks = build_chunks(pages, has_text)

    embedded = 0
    note = ""
    if chunks and embed:
        try:
            vecs = embed_texts([c["text"] for c in chunks])
            for c, v in zip(chunks, vecs):
                c["vector"] = v
            embedded = len(vecs)
        except Exception as exc:  # noqa: BLE001
            note = f"向量化失败（切块仍可用）：{str(exc)[:120]}"
    elif not chunks:
        note = "这份文件没有可提取的文字层（扫描版）。已保存原件，可在预览里按页阅读；如需自动建图请先 OCR。"

    chunks_path(course_id).write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")

    meta = {
        "source": name,
        "filename": filename,
        "bytes": len(data),
        "pages": len(pages),
        "has_text": has_text,
        "chunk_size": CHUNK_SIZE,
        "embedded": embedded,
        "note": note,
    }
    save_meta(course_id, meta)
    return {**meta, "chunks": len(chunks),
            "chapters": len(chapters_from_chunks(chunks)) if chunks else 0}


def read_page_texts(course_id: str) -> Tuple[List[str], bool]:
    """抽取每页文字。返回 (pages, has_text)。

    扫描版 PDF 每页是整页图片，`get_text()` 返回空 —— 这时 has_text=False，
    上层要据此切到"预览 + 手工划章"模式，不要拿空文本去建图。
    """
    src = source_path(course_id)
    if not src:
        return [], False
    ext = src.suffix.lower()

    # 扫描版教材 OCR 过之后，页文本以 OCR 结果为准：
    # 原件里 `get_text()` 永远为空，不查这一步的话"识别完了却还是 0 块"。
    ocr = course_dir(course_id) / "ocr"
    if ocr.is_dir():
        mds = sorted(ocr.glob("*.md"))
        if mds:
            if ext == ".pdf":
                import fitz

                doc = fitz.open(str(src))
                total = doc.page_count
                doc.close()
            else:
                total = len(mds)
            pages = []
            for i in range(1, total + 1):
                f = ocr / f"{i:04d}.md"
                pages.append(f.read_text(encoding="utf-8") if f.exists() else "")
            return pages, any(p.strip() for p in pages)
    if ext != ".pdf":
        # docx/md/txt 走现有解析器，按"节"返回；这里把它们拼成"一页"，
        # 页码统一记为 0，切块时靠标题而非页码定位。
        from app.services.textbook_formats import parse_any

        secs = parse_any(str(src))
        text = "\n\n".join(f"{s.title}\n{s.content}" for s in secs if (s.title or s.content))
        return [text], bool(text.strip())

    import fitz

    doc = fitz.open(str(src))
    try:
        pages = []
        for i in range(doc.page_count):
            pages.append(doc[i].get_text() or "")
        has_text = sum(len(p.strip()) for p in pages) > 200
        return pages, has_text
    finally:
        doc.close()


def render_page(course_id: str, page: int, dpi: int = 100, fmt: str = "jpeg") -> Optional[bytes]:
    """渲染第 page 页（1 起），落盘缓存。

    默认 JPEG：扫描页 2494x3740 存 PNG 有 4.6MB，翻页会明显卡；
    JPEG(q=82) 大约 400KB，肉眼几乎看不出差别。
    """
    ext = "jpg" if fmt == "jpeg" else "png"
    cache_dir = course_dir(course_id) / "pages"
    cache_dir.mkdir(exist_ok=True)
    cache = cache_dir / f"{page}_{dpi}.{ext}"
    if cache.exists():
        return cache.read_bytes()

    src = source_path(course_id)
    if not src or src.suffix.lower() != ".pdf":
        return None
    import fitz

    doc = fitz.open(str(src))
    try:
        if page < 1 or page > doc.page_count:
            return None
        # 扫描页本身就是一张嵌好的 JPEG，直接抠出来是瞬时的；
        # 重新 render 一页要 4 秒，翻页会明显顿一下。
        if fmt == "jpeg":
            imgs = doc[page - 1].get_images(full=True)
            if len(imgs) == 1:
                try:
                    info = doc.extract_image(imgs[0][0])
                except Exception:
                    info = None
                ext = ((info or {}).get("ext") or "").lower()
                if info and info.get("image") and ext in ("jpeg", "jpg") and (info.get("width") or 0) >= 900:
                    cache.write_bytes(info["image"])
                    return info["image"]
        pix = doc[page - 1].get_pixmap(dpi=dpi)
        data = pix.tobytes("jpeg", jpg_quality=82) if fmt == "jpeg" else pix.tobytes("png")
        cache.write_bytes(data)
        return data
    finally:
        doc.close()


# --------------------------------------------------------------------------
# 切块
# --------------------------------------------------------------------------
_HEAD = re.compile(r"^\s*(第[一二三四五六七八九十百\d]+[章节篇]|[一二三四五六七八九十]+、|\d+(?:\.\d+){0,2}\s+\S)")


def _split_by_heading(text: str) -> List[Tuple[str, str]]:
    """按"第X章/第X节/一、/1.2 标题"把长文切成 (标题, 正文) 段。"""
    lines = text.splitlines()
    out: List[Tuple[str, str]] = []
    cur_title = ""
    buf: List[str] = []
    for ln in lines:
        s = ln.strip()
        if s and len(s) <= 40 and _HEAD.match(s):
            if buf:
                out.append((cur_title, "\n".join(buf).strip()))
            cur_title = s
            buf = []
            continue
        buf.append(ln)
    if buf:
        out.append((cur_title, "\n".join(buf).strip()))
    return [(t, b) for t, b in out if b or t]


def _window(body: str) -> List[str]:
    """按字符窗口切，带重叠，避免一句话被切断在句号之外。"""
    body = body.strip()
    if len(body) <= CHUNK_SIZE:
        return [body] if body else []
    out = []
    start = 0
    n = len(body)
    while start < n:
        end = min(n, start + CHUNK_SIZE)
        # 尽量在句末收口
        seg = body[start:end]
        cut = max(seg.rfind("。"), seg.rfind("\n"), seg.rfind("；"))
        if end < n and cut > CHUNK_SIZE * 0.55:
            end = start + cut + 1
            seg = body[start:end]
        out.append(seg.strip())
        if end >= n:
            break
        # 关键：必须真的往前走。原来写 max(end-OVERLAP, start+1)，
        # 当 end-OVERLAP <= start（尾段不足一个块）时每轮只挪 1 个字符，
        # 同一段会被切成几百个"每次少一个字"的重复块（实测 1109 块里全是这种）。
        start = end - CHUNK_OVERLAP
    return [s for s in out if s]


def build_chunks(pages: List[str], has_text: bool) -> List[Dict[str, Any]]:
    """页文本 → 块列表。每块带 page / title / text。"""
    if not has_text:
        return []
    chunks: List[Dict[str, Any]] = []
    for idx, raw in enumerate(pages, start=1):
        if not raw or not raw.strip():
            continue
        for title, body in _split_by_heading(raw):
            for seg in _window(body):
                chunks.append({
                    "id": f"c{len(chunks) + 1}",
                    "page": idx,
                    "title": title,
                    "text": seg,
                    "chars": len(seg),
                })
    return chunks


# --------------------------------------------------------------------------
# 向量化
# --------------------------------------------------------------------------
def embed_texts(texts: List[str], *, batch: int = 16) -> List[List[float]]:
    """bge-m3 批量向量化。失败就返回空（调用方据此判断"没向量"而不是崩）。"""
    if not texts:
        return []
    if not settings.EMBEDDING_API_KEY:
        return []
    import httpx

    out: List[List[float]] = []
    url = settings.EMBEDDING_API_URL
    headers = {"Authorization": "Bearer " + settings.EMBEDDING_API_KEY}
    with httpx.Client(timeout=120, trust_env=False) as c:
        for i in range(0, len(texts), batch):
            part = [t[:2000] for t in texts[i:i + batch]]
            r = c.post(url, headers=headers, json={"model": settings.EMBEDDING_MODEL, "input": part})
            if r.status_code != 200:
                raise RuntimeError(f"embedding 失败：{r.status_code} {r.text[:120]}")
            data = sorted(r.json()["data"], key=lambda x: x.get("index", 0))
            out.extend([d["embedding"] for d in data])
    return out


def cosine(a: List[float], b: List[float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def match_nodes(
    chunks: List[Dict[str, Any]],
    nodes: List[Dict[str, Any]],
    *,
    top_k: int = 3,
    min_score: float = 0.42,
) -> Dict[str, List[Dict[str, Any]]]:
    """把知识点匹配到教材段落。

    节点用「名称 + 描述」拼成查询文本；块侧用「标题 + 正文前 400 字」，
    这样标题里的"第X节"也能参与匹配，不至于只靠正文。
    返回 {node_id: [{chunk_id, page, score, excerpt}]}
    """
    if not chunks or not nodes:
        return {}
    node_texts = [(n.get("name", "") + "。" + (n.get("description") or ""))[:400] for n in nodes]
    chunk_texts = [((c.get("title") or "") + "。" + c["text"])[:600] for c in chunks]
    vecs = embed_texts(node_texts + chunk_texts)
    if len(vecs) != len(node_texts) + len(chunk_texts):
        return {}
    nv, cv = vecs[: len(node_texts)], vecs[len(node_texts):]

    out: Dict[str, List[Dict[str, Any]]] = {}
    for i, node in enumerate(nodes):
        scored = []
        for j, ch in enumerate(chunks):
            s = cosine(nv[i], cv[j])
            if s >= min_score:
                scored.append((s, ch))
        if not scored:
            continue
        scored.sort(key=lambda x: -x[0])
        out[node["id"]] = [
            {
                "chunk_id": ch["id"],
                "page": ch["page"],
                "score": round(s, 3),
                "excerpt": ch["text"][:120],
            }
            for s, ch in scored[:top_k]
        ]
    return out


# --------------------------------------------------------------------------
# 从块里推章节树（不调模型，纯标题规则）
# --------------------------------------------------------------------------
_CH_CN = "一二三四五六七八九十"


def _cn_num(s: str) -> int:
    """中文数字 → int，够用即可（1~99）。"""
    if s.isdigit():
        return int(s)
    total = 0
    unit = {"十": 10, "百": 100}
    num = 0
    for ch in s:
        if ch in _CH_CN:
            num = _CH_CN.index(ch) + 1
        elif ch in unit:
            total += (num or 1) * unit[ch]
            num = 0
    return total + num


def chapters_from_chunks(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """把块的标题归成 [{'title','page','sections':[{'title','page'}]}]。

    识别"第X章 / 第X节 / X.Y 标题"；认不出的块挂到上一章，
    避免出现一堆没有归属的浮动段落。
    """
    chapters: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    seen_ch: set[str] = set()

    for ch in chunks:
        t = (ch.get("title") or "").strip()
        if not t:
            if cur is not None:
                cur["sections"].append({"title": "(正文)", "page": ch["page"], "chunk_id": ch["id"]})
            continue

        m_ch = re.match(r"^第([一二三四五六七八九十百\d]+)[章篇]", t)
        m_sec = re.match(r"^第([一二三四五六七八九十百\d]+)[节]", t)
        m_num = re.match(r"^(\d+)\.(\d+)", t)
        # "2 概述" 这种一级编号也算章（Word 导出的教材常见）
        m_ch_num = re.match(r"^(\d+)\s+\S", t)

        if m_ch or (m_ch_num and not m_num):
            if t in seen_ch:
                continue
            seen_ch.add(t)
            cur = {"title": t, "page": ch["page"], "sections": []}
            chapters.append(cur)
        elif m_sec or m_num:
            if cur is None:
                # 没有显式"第N章"标题时（Word 导出的单章文档、三级编号教材），
                # 用编号第一段当章号，标题记成"第 2 章"，比叫"正文"有信息量
                cur = {"title": f"第 {m_num.group(1)} 章" if m_num else "正文", "page": ch["page"], "sections": []}
                chapters.append(cur)
            cur["sections"].append({"title": t, "page": ch["page"], "chunk_id": ch["id"]})
        else:
            if cur is None:
                cur = {"title": t, "page": ch["page"], "sections": []}
                chapters.append(cur)
            else:
                cur["sections"].append({"title": t, "page": ch["page"], "chunk_id": ch["id"]})
    return chapters


# --------------------------------------------------------------------------
# 汇总
# --------------------------------------------------------------------------
def summarize(course_id: str) -> Dict[str, Any]:
    meta = load_meta(course_id)

    # chunks / embedded / ocr_pages 入库时就写进 meta.json 了。旧写法每次请求
    # 都 json.loads 一遍 chunks.json（大教材 1873 段、几 MB）再 glob 584 个 OCR
    # 文件计数，实测单接口 2.2 秒；闯关页跳知识图谱时整段串行等待尤其明显。
    # 只有 meta 缺字段才回退扫盘，保证老数据不受影响。
    chunks_count = int(meta.get("chunks") or 0)
    embedded = int(meta.get("embedded") or 0)
    if not chunks_count:
        cp = chunks_path(course_id)
        if cp.exists():
            try:
                chunks = json.loads(cp.read_text(encoding="utf-8"))
                chunks_count = len(chunks)
                embedded = sum(1 for c in chunks if c.get("vector"))
            except Exception:  # noqa: BLE001 - 块文件坏了不该让概况接口 500
                pass
    ocr_pages = int(meta.get("ocr_pages") or 0)
    if not ocr_pages and (course_dir(course_id) / "ocr").is_dir():
        ocr_pages = sum(1 for _ in (course_dir(course_id) / "ocr").glob("*.md"))

    # 章节数优先取 OCR 结构（模型校正过的），退回 meta 里的值
    n_ch = 0
    sp = course_dir(course_id) / "ocr" / "structure.json"
    if sp.exists():
        try:
            n_ch = len(json.loads(sp.read_text(encoding="utf-8")).get("chapters") or [])
        except Exception:
            n_ch = 0
    if not n_ch:
        n_ch = int(meta.get("chapters") or 0)

    return {
        **meta,
        # kind：只有 PDF 有页图可翻；Word / Markdown 是纯文字，阅读器要换成文本模式，
        # 否则前端会去请求 /page/1 拿到 404（"这一页不存在"）。
        "kind": "pdf" if (src := source_path(course_id)) and src.suffix.lower() == ".pdf" else "text",
        "chunks": chunks_count,
        "embedded": embedded,
        "chapters": n_ch,
        "ocr_pages": ocr_pages,
        "ocr_ready": ocr_pages > 0,
    }
