"""课程知识库：把「教材正文 + 能力图谱 + 章节结构」合成一个可检索的索引。

为什么需要这一层
----------------
AI 助学原来只看得到"当前任务挂了哪几个知识点"（`build_subject_knowledge`），
学生问「球虫怎么防治」，模型只能凭参数记忆答，说不出"在你教材第 182 页"。
而这些语料本来就在库里：
  - 教材 OCR 出来的上千块正文（`data/materials/<cid>/chunks.json`，带 bge-m3 向量）
  - 老师手编的能力图谱节点（`pack.knowledge.nodes`：知识点/能力点 + 描述 + 目标 + 资料）
  - 教材目录结构（`structure.json`：章 / 节 / 起始页）

这里把它们统一成 `KBDoc`，检索时混排，回答时带引用（第几页 / 哪一节 / 哪个知识点）。

检索策略
--------
- **教材块**：已有向量，直接余弦；1800 块用 numpy 矩阵算 <10ms。
- **知识点 / 章名**：体量小、措辞正式，中文二字切片的字面匹配反而更准
  （「球虫」这种词在向量空间里容易被「寄生虫」稀释），所以只做词法分。
- **融合**：教材块 = 0.72×向量 + 0.28×词法；知识点/章节 = 词法 + 少量先验。
- **去重**：同一个「节」最多留 2 块，避免整段上下文被相邻页占满。

索引按课程缓存在进程内存里，键里带上文件 mtime 与图谱指纹，老师改完立刻生效。
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.services import material as mat

logger = logging.getLogger(__name__)

#: 单块送进提示词的字数上限（再长模型也读不完，还挤掉别的资料）
EXCERPT_CHARS = 520
#: 每节最多贡献几块
PER_SECTION = 2

_CACHE: Dict[str, Tuple[str, "KBIndex"]] = {}
_LOCK = threading.Lock()


def _bigrams(text: str) -> set:
    s = re.sub(r"\s+", "", (text or "").lower())
    if not s:
        return set()
    if len(s) < 2:
        return {s}
    # 只保留中英文数字，标点全部当分隔（不做分词，中文二字切片就够用）
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "", s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _lex_score(q: set, body: set, title: set) -> float:
    if not q:
        return 0.0
    body_ratio = len(q & body) / len(q)
    title_ratio = len(q & title) / len(q)
    return min(1.0, 0.6 * body_ratio + 0.55 * title_ratio)


@dataclass
class KBDoc:
    id: str
    #: textbook 教材块 / ability 能力图谱 / section 章节
    kind: str
    title: str
    text: str
    page: int = 0
    chapter: str = ""
    section: str = ""
    vec: Optional[List[float]] = None
    meta: Dict[str, Any] = field(default_factory=dict)
    grams: set = field(default_factory=set, repr=False)
    title_grams: set = field(default_factory=set, repr=False)

    def prepare(self) -> None:
        self.grams = _bigrams(self.title + "\n" + self.text)
        self.title_grams = _bigrams(self.title + " " + self.section)

    def cite(self, no: int, score: float) -> Dict[str, Any]:
        return {
            "no": no,
            "kind": self.kind,
            "title": self.title,
            "chapter": self.chapter,
            "section": self.section,
            "page": self.page,
            "score": round(float(score), 3),
        }


class KBIndex:
    """一门课的检索索引（构建一次，进程内复用）。"""

    def __init__(self, course_id: str):
        self.course_id = course_id
        self.docs: List[KBDoc] = []
        self.built_at = time.time()
        self.counts = {"textbook": 0, "ability": 0, "section": 0}
        self.has_vector = False
        self._m = None  # numpy 矩阵：只放有向量的教材块
        self._vec_idx: List[int] = []

    # ---------------- 构建 ----------------
    def add(self, doc: KBDoc) -> None:
        doc.prepare()
        self.docs.append(doc)
        self.counts[doc.kind] = self.counts.get(doc.kind, 0) + 1

    def finalize(self) -> None:
        import numpy as np

        rows, idx = [], []
        for i, d in enumerate(self.docs):
            if d.vec and len(d.vec) > 8:
                rows.append(d.vec)
                idx.append(i)
        if not rows:
            return
        m = np.asarray(rows, dtype="float32")
        norm = np.linalg.norm(m, axis=1, keepdims=True)
        norm[norm == 0] = 1.0
        self._m = m / norm
        self._vec_idx = idx
        self.has_vector = True

    # ---------------- 检索 ----------------
    def _query_vector(self, query: str) -> Optional[Any]:
        import numpy as np

        if not self.has_vector:
            return None
        try:
            vecs = mat.embed_texts([query[:1500]])
        except Exception as exc:  # noqa: BLE001
            logger.warning("知识库检索：向量化失败，退回纯词法（%s）", exc)
            return None
        if not vecs:
            return None
        v = np.asarray(vecs[0], dtype="float32")
        n = float(np.linalg.norm(v))
        return v / n if n else None

    def search(self, query: str, top_k: int = 6, *, max_ability: int = 2) -> List[Dict[str, Any]]:
        query = (query or "").strip()
        if not query or not self.docs:
            return []

        qv = self._query_vector(query)
        sims: Dict[int, float] = {}
        if qv is not None and self._m is not None:
            arr = self._m @ qv
            for pos, doc_i in enumerate(self._vec_idx):
                sims[doc_i] = float(arr[pos])

        q_grams = _bigrams(query)
        scored: List[Tuple[float, int]] = []
        for i, d in enumerate(self.docs):
            vec = max(0.0, sims.get(i, 0.0))
            lex = _lex_score(q_grams, d.grams, d.title_grams)
            if d.kind == "textbook":
                score = 0.72 * vec + 0.28 * lex + 0.02
                if vec < 0.34 and lex < 0.3:
                    continue
            else:
                # 知识点/章节：向量与词法并重 —— 学生不会照着节点名提问
                # （"索引为什么要用 B+ 树" 和节点名 "B+ 树索引" 只共享两个字），
                # 光靠字面匹配会漏；没有向量时才退回纯词法。
                score = 0.55 * vec + 0.45 * lex + 0.03
                if vec < 0.42 and lex < 0.22:
                    continue
            scored.append((score, i))

        scored.sort(reverse=True)
        picked: List[Dict[str, Any]] = []
        per_section: Dict[str, int] = {}
        seen_pages: set = set()
        ability_n = 0
        for score, i in scored:
            d = self.docs[i]
            if d.kind != "textbook":
                if ability_n >= max_ability:
                    continue
                ability_n += 1
            else:
                # 同一页只留一条：两块的引用角标长得一模一样，学生点了也是同一张图
                if d.page and d.page in seen_pages:
                    continue
                key = f"{d.chapter}|{d.section}"
                if per_section.get(key, 0) >= PER_SECTION:
                    continue
                if d.page:
                    seen_pages.add(d.page)
                per_section[key] = per_section.get(key, 0) + 1
            hit = d.cite(len(picked) + 1, score)
            hit["text"] = (d.text or "")[:EXCERPT_CHARS]
            hit["id"] = d.id
            picked.append(hit)
            if len(picked) >= top_k:
                break
        # 重排编号（被跳过的条目不占号）
        for n, h in enumerate(picked, 1):
            h["no"] = n
        return picked

    def stats(self) -> Dict[str, Any]:
        return {
            "course_id": self.course_id,
            "textbook_chunks": self.counts.get("textbook", 0),
            "ability_nodes": self.counts.get("ability", 0),
            "chapters": self.counts.get("section", 0),
            "vectors": len(self._vec_idx),
            "built_at": int(self.built_at),
            "ready": bool(self.docs),
        }


# ---------------------------------------------------------------------------
# 索引构建
# ---------------------------------------------------------------------------


def _page_lookup(struct: Dict[str, Any]) -> List[Tuple[int, int, str, str]]:
    """[(起始页, 结束页(0=不限), 章标题, 节标题)] —— 按页找章节用。"""
    rows: List[Tuple[int, int, str, str]] = []
    for ch in struct.get("chapters") or []:
        ctitle = str(ch.get("title") or "").strip()
        secs = ch.get("sections") or []
        for i, sec in enumerate(secs):
            start = int(sec.get("page") or 0)
            if start <= 0:
                continue
            nxt = int(secs[i + 1].get("page") or 0) if i + 1 < len(secs) else 0
            rows.append((start, nxt, ctitle, str(sec.get("title") or "").strip()))
        # 章自身也占一行（节之前的扉页 / 章末）
        cpage = int(ch.get("page") or 0)
        if cpage > 0:
            rows.append((cpage, cpage + 1, ctitle, ""))
    rows.sort(key=lambda r: r[0])
    return rows


def _locate(rows: List[Tuple[int, int, str, str]], page: int) -> Tuple[str, str]:
    best: Tuple[str, str] = ("", "")
    for start, end, ctitle, stitle in rows:
        if page < start:
            break
        if end and page >= end:
            continue
        best = (ctitle, stitle)
    return best


def _ability_docs(pack) -> List[KBDoc]:
    kg = getattr(pack, "knowledge", None)
    nodes = list(getattr(kg, "nodes", []) or [])
    if not nodes:
        return []
    by_id = {n.id: n for n in nodes}

    task_names: Dict[str, str] = {}
    for lv in (getattr(pack, "levels", None) or []):
        for t in (lv.tasks or []):
            task_names[t.id] = t.name

    tasks_by_node: Dict[str, List[str]] = {}
    for tid, ids in (getattr(kg, "task_node_map", {}) or {}).items():
        for nid in ids or []:
            tasks_by_node.setdefault(nid, []).append(task_names.get(tid, tid))

    def path_of(n) -> str:
        parts, cur, guard = [], n, 0
        while cur is not None and guard < 8:
            parts.append(cur.name)
            cur = by_id.get(cur.parent) if getattr(cur, "parent", None) else None
            guard += 1
        return " › ".join(reversed(parts))

    docs: List[KBDoc] = []
    for n in nodes:
        path = path_of(n)
        bits = [f"知识点：{path}"]
        if n.description:
            bits.append(n.description)
        if n.goal:
            bits.append("学习目标：" + n.goal)
        res = [r for r in (n.resources or []) if (r.title or r.url)]
        if res:
            bits.append(
                "配套资料：" + "；".join(
                    (r.title or r.url) + (f"（{r.description}）" if getattr(r, "description", "") else "")
                    for r in res
                )
            )
        if n.id in tasks_by_node:
            bits.append("关联任务：" + "、".join(tasks_by_node[n.id]))
        docs.append(
            KBDoc(
                id="ability:" + n.id,
                kind="ability",
                title=n.name,
                text="\n".join(bits),
                chapter=path.split(" › ")[0] if " › " in path else "",
                meta={"path": path, "weight": getattr(n, "weight", None)},
            )
        )
    return docs


def _chapter_docs(struct: Dict[str, Any]) -> List[KBDoc]:
    docs: List[KBDoc] = []
    for ch in struct.get("chapters") or []:
        title = str(ch.get("title") or "").strip()
        if not title:
            continue
        secs = [str(s.get("title") or "").strip() for s in (ch.get("sections") or [])]
        secs = [s for s in secs if s]
        text = f"章节：{title}"
        if secs:
            text += "\n本节包含：" + "、".join(secs)
        docs.append(
            KBDoc(
                id="section:" + title,
                kind="section",
                title=title,
                text=text,
                page=int(ch.get("page") or 0),
                chapter=title,
                meta={"sections": secs[:40]},
            )
        )
    return docs


def _fingerprint(course_id: str) -> str:
    parts = [course_id]
    for p in (mat.chunks_path(course_id), mat.course_dir(course_id) / "ocr" / "structure.json"):
        try:
            st = p.stat()
            parts.append(f"{p.name}:{st.st_mtime_ns}:{st.st_size}")
        except OSError:
            parts.append(f"{p.name}:missing")
    return hashlib.md5("|".join(parts).encode()).hexdigest()


def _pack_fingerprint(pack) -> str:
    kg = getattr(pack, "knowledge", None)
    nodes = getattr(kg, "nodes", []) or []
    raw = "|".join(
        f"{n.id}:{n.name}:{len(n.description or '')}:{len(n.goal or '')}:{len(n.resources or [])}"
        for n in nodes
    )
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def _vector_cache_path(course_id: str):
    return mat.course_dir(course_id) / "kb_vectors.json"


def _load_vec_cache(course_id: str) -> Dict[str, List[float]]:
    try:
        p = _vector_cache_path(course_id)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        pass
    return {}


def _save_vec_cache(course_id: str, cache: Dict[str, List[float]]) -> None:
    try:
        p = _vector_cache_path(course_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.warning("知识库：向量缓存写不进去（%s）", exc)


def _embed_missing(course_id: str, idx: "KBIndex") -> None:
    """给知识点/章节补向量（教材块本来就有）。

    首次会调一次 embedding（几十条，1~3 秒），结果按文本哈希落盘：
    之后重启进程也不用重算；老师改了节点内容，哈希变了自然重算那一条。
    """
    todo = [d for d in idx.docs if not d.vec and d.kind in ("ability", "section")]
    if not todo:
        return
    cache = _load_vec_cache(course_id)
    missing: List[KBDoc] = []
    for d in todo:
        h = hashlib.md5((d.title + "\n" + d.text).encode()).hexdigest()
        vec = cache.get(h)
        if isinstance(vec, list) and len(vec) > 8:
            d.vec = vec
        else:
            d.meta["_hash"] = h
            missing.append(d)
    if not missing:
        return
    try:
        vecs = mat.embed_texts([(d.title + "\n" + d.text)[:1500] for d in missing])
    except Exception as exc:  # noqa: BLE001
        logger.warning("知识库：知识点向量化失败，退回词法（%s）", exc)
        return
    if len(vecs) != len(missing):
        return
    for d, v in zip(missing, vecs):
        d.vec = v
        cache[d.meta.get("_hash")] = v
    _save_vec_cache(course_id, cache)


def build_index(course_id: str, pack) -> KBIndex:
    idx = KBIndex(course_id)

    # 1) 教材正文块
    chunks: List[Dict[str, Any]] = []
    cp = mat.chunks_path(course_id)
    if cp.exists():
        try:
            chunks = json.loads(cp.read_text(encoding="utf-8")) or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("知识库：chunks.json 读不了（%s）", exc)

    struct: Dict[str, Any] = {}
    try:
        from app.services import ocr_job

        struct = ocr_job.structure(course_id) or {}
    except Exception:  # noqa: BLE001
        struct = {}
    page_rows = _page_lookup(struct)

    for c in chunks:
        text = str(c.get("text") or "").strip()
        if not text:
            continue
        page = int(c.get("page") or 0)
        chapter, section = _locate(page_rows, page)
        raw_title = str(c.get("title") or "").strip()
        # 页眉里的"第十五章 …"会被切块当成标题，直接拿来当引用名等于没信息；
        # 这种情况退回"节"名（定位得到的话），引用才读得懂。
        looks_like_chapter = bool(re.match(r"^第\s*[一二三四五六七八九十百零〇\d]+\s*章", raw_title))
        # page=0 是封面/目录/前言这类没编页码的块，拼成"第 0 页"等于没信息，
        # 学生点到角标只会看到"第 0 页"三个字。给它一个能读的占位名。
        page_fallback = f"第 {page} 页" if page > 0 else "封面/目录"
        title = raw_title if raw_title and not looks_like_chapter else (section or chapter or page_fallback)
        idx.add(
            KBDoc(
                id="chunk:" + str(c.get("id") or len(idx.docs)),
                kind="textbook",
                title=title,
                text=text,
                page=page,
                chapter=chapter,
                section=section or title,
                vec=c.get("vector") or None,
            )
        )

    # 2) 章节（回答"哪一章讲什么"时直接命中章名）
    for d in _chapter_docs(struct):
        idx.add(d)

    # 3) 能力图谱
    for d in _ability_docs(pack):
        idx.add(d)

    # 4) 知识点/章节补向量（落盘缓存），然后统一成矩阵
    _embed_missing(course_id, idx)
    idx.finalize()
    logger.info(
        "知识库就绪 course=%s 教材块=%d 知识点=%d 章=%d 向量=%d",
        course_id, idx.counts["textbook"], idx.counts["ability"], idx.counts["section"], len(idx._vec_idx),
    )
    return idx


def get_index(course_id: str, pack) -> KBIndex:
    """取（或重建）索引。指纹变了就重建：老师刚改完图谱，下一次提问立刻生效。"""
    key = (course_id or "") + ":" + _pack_fingerprint(pack)
    fp = _fingerprint(course_id) + ":" + key
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] == fp:
            return hit[1]
    idx = build_index(course_id, pack)
    with _LOCK:
        _CACHE[key] = (fp, idx)
        if len(_CACHE) > 24:  # 只留最近用的，别把几百 MB 向量攒在内存里
            for k in list(_CACHE)[: len(_CACHE) - 24]:
                _CACHE.pop(k, None)
    return idx


def stats(course_id: str, pack) -> Dict[str, Any]:
    try:
        return get_index(course_id, pack).stats()
    except Exception as exc:  # noqa: BLE001
        logger.warning("知识库统计失败：%s", exc)
        return {"course_id": course_id, "textbook_chunks": 0, "ability_nodes": 0,
                "chapters": 0, "vectors": 0, "ready": False, "error": str(exc)[:200]}


def search(course_id: str, pack, query: str, top_k: int = 6) -> List[Dict[str, Any]]:
    try:
        return get_index(course_id, pack).search(query, top_k=top_k)
    except Exception as exc:  # noqa: BLE001
        logger.warning("知识库检索失败：%s", exc)
        return []


# ---------------------------------------------------------------------------
# 拼进提示词
# ---------------------------------------------------------------------------


def context_block(hits: List[Dict[str, Any]]) -> str:
    """把检索结果排成编号资料块，供模型引用 [1][2]。"""
    if not hits:
        return "（教材与能力图谱里没有检索到相关内容）"
    lines: List[str] = []
    for h in hits:
        if h["kind"] == "textbook":
            where = "教材"
            if h.get("page"):
                where += f" 第 {h['page']} 页"
            if h.get("chapter"):
                where += f" · {h['chapter']}"
            if h.get("section") and h["section"] != h.get("chapter"):
                where += f" / {h['section']}"
        elif h["kind"] == "ability":
            where = "能力图谱 · 知识点"
            if h.get("chapter"):
                where += f"（{h['chapter']}）"
        else:
            where = "教材目录"
        lines.append(f"[{h['no']}] {where}｜{h['title']}\n{h['text']}")
    return "\n\n".join(lines)


def citation_rule(hits: List[Dict[str, Any]]) -> str:
    """给系统提示追加的引用规则；没有检索结果时不要吓唬模型。"""
    if not hits:
        return ""
    return (
        "\n\n【引用规则】\n"
        "- 上面【教材相关知识】是按学生的问题检索出来的真实资料，编号 [1][2]…\n"
        "- 用到其中哪条，就在那句话末尾标上编号，例如「球虫卵囊需要在外界完成孢子化[2]」。\n"
        "- 引用教材时同时说清页码（如「教材第 182 页」），学生可以直接翻过去看。\n"
        "- 资料里没有的内容不要编；确实没有就直说「教材这一部分没讲到」。"
    )
