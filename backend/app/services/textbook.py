"""教材接入服务：把「教材」挂到学科包知识点的 resources 上。

设计要点（为什么不是直接查旧系统的教材表）：
- 旧系统把教材正文存在 textbook_chapters / textbook_sections 表里，只有数据库一门课，
  且 node_ids 是人工映射好的。新平台要支持任意学科，不能让知识点资源依赖某张历史表。
- 因此做法是：**把教材正文抽出来落成学科包自带的资产** packs/_textbook/<course_id>.json，
  再在 knowledge.nodes[].resources 上放一条指向该资产的资源链接：
  /api/v1/courses/{course_id}/textbook/{section_id}。
- 于是「教材」和「学科」一起走，换课程 = 换学科包目录，后端不认识任何一门课。

三条来源：
1. load_sections_from_db()：从旧系统教材表读（兼容存量数据，表不存在则返回空 + 原因）
2. parse_docx()：解析 .docx（只用标准库 zipfile + ElementTree，不引第三方依赖）
3. sections_from_payload()：老师/智能体直接给结构化 section（JSON）
"""

from __future__ import annotations

import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

from app.schemas.pack import KnowledgeResource, SubjectPack
from app.services.textbook_formats import (  # noqa: F401  （parse_docx 等在此转出，保持既有调用点可用）
    PARSERS,
    parse_any,
    parse_docx,
    parse_markdown,
    parse_pdf,
    pdf_text,
)

#: 教材资产目录（与 packs 同级）
_ASSET_DIR = Path(__file__).resolve().parents[3] / "packs" / "_textbook"

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[\s\-_、，,。.;；:：()（）\[\]【】\"'“”‘’/\\]+")


@dataclass
class TextbookSection:
    """一节教材（章节标题 + 正文 Markdown/纯文本 + 关联知识点）。"""

    id: str
    title: str
    content: str = ""
    chapter: str = ""
    node_ids: List[str] = field(default_factory=list)

    def excerpt(self, n: int = 90) -> str:
        t = _WS.sub(" ", (self.content or "").strip())
        return t[:n] + ("…" if len(t) > n else "")


# --------------------------------------------------------------------------
# 来源 1：旧系统教材表
# --------------------------------------------------------------------------

async def load_sections_from_db() -> Tuple[List[TextbookSection], str]:
    """从 textbook_sections 读教材；返回 (sections, note)。

    表不存在/库连不上时不抛异常，而是返回空列表 + 可读原因 —— 教材是可选增强，
    不该让整个接入流程失败。
    """
    try:
        from sqlalchemy import text as sql_text

        from app.core.database import AsyncSessionLocal
    except Exception as exc:  # noqa: BLE001
        return [], "数据库模块不可用：" + str(exc)

    sql = """
        SELECT s.id, s.section_number, s.title, s.content_md, s.node_ids, s.position_index,
               c.chapter_number, c.title AS chapter_title
        FROM textbook_sections s
        LEFT JOIN textbook_chapters c ON c.id = s.chapter_id
        ORDER BY s.position_index
    """
    try:
        async with AsyncSessionLocal() as db:  # type: ignore[attr-defined]
            rows = (await db.execute(sql_text(sql))).fetchall()
    except Exception as exc:  # noqa: BLE001
        return [], "教材表不可用（" + type(exc).__name__ + "：" + str(exc)[:120] + "）"

    out: List[TextbookSection] = []
    for r in rows:
        sid, _num, title, content, node_ids, _pos, ch_no, ch_title = r
        chapter = str(ch_title or "")
        # 章节名本身可能已经带「第N章」，避免拼成「第2章 第2章 …」
        if ch_no and not re.match(r"^第\s*\d+\s*章", chapter):
            chapter = "第" + str(ch_no) + "章 " + chapter
        out.append(
            TextbookSection(
                id=str(sid),
                title=title or ("小节 " + str(sid)),
                content=content or "",
                chapter=chapter,
                node_ids=[str(x) for x in (node_ids or [])],
            )
        )
    return out, ("" if out else "教材表里没有数据")


# --------------------------------------------------------------------------
# 来源 2：.docx（标准库解析，零依赖）
# --------------------------------------------------------------------------

def slug(text: str) -> str:
    return _PUNCT.sub("-", (text or "").strip()).strip("-")[:80]


# --------------------------------------------------------------------------
# 来源 3：结构化 payload（老师后台 / 智能体直接给）
# --------------------------------------------------------------------------

def sections_from_payload(items: List[Dict[str, Any]]) -> List[TextbookSection]:
    out: List[TextbookSection] = []
    for i, it in enumerate(items or []):
        title = str(it.get("title") or ("小节 " + str(i + 1)))
        chapter = str(it.get("chapter") or "")
        out.append(
            TextbookSection(
                id=str(it.get("id") or slug(chapter + "-" + title) or ("sec-" + str(i + 1))),
                title=title,
                content=str(it.get("content") or it.get("content_md") or ""),
                chapter=chapter,
                node_ids=[str(x) for x in (it.get("node_ids") or [])],
            )
        )
    return out


# --------------------------------------------------------------------------
# 映射：教材小节 → 知识点
# --------------------------------------------------------------------------

def _norm(s: str) -> str:
    return _PUNCT.sub("", (s or "").lower())


#: 结构词小节标题：标题本身不带学科信息（「正文」「常见错点」这种知识库结构行），
#: 按标题匹配只会失败，真正该匹配的是它所在的章名。
STRUCTURAL_TITLES = {
    "正文", "正文内容", "内容", "使用说明", "说明", "节点总表", "总表", "目录",
    "概述", "简介", "小结", "总结", "常见错点", "错点", "易错点", "常见错误",
    "习题", "练习", "思考", "思考题", "答案", "参考答案", "考点", "重点",
}

#: 去标题编号：阿拉伯（1.1 / §1.2 / 「1 准备实验」）与中文序号（一、/ 十.）。
#: 中文序号必须带分隔符（一、），否则「一元二次方程」这类普通词会被误去首字。
#: 「第N章」前缀不是纯编号，不去。
_RE_TITLE_NUM = re.compile(
    r"^[\s§]*(?:[0-9]+(?:[.．][0-9]+)*\s*[、.．]?\s*|[一二三四五六七八九十]+\s*[、.．]\s*)"
)


def strip_title_number(t: str) -> str:
    """去掉标题里的编号（「1.1 元素」→「元素」，「§1.2 水」→「水」，「一、细胞学说」→「细胞学说」）。"""
    return _RE_TITLE_NUM.sub("", (t or "").strip()).strip()


def match_node_by_title(pack: SubjectPack, title: str) -> Optional[str]:
    """按标题与知识点名的包含关系做兜底匹配（教材没带 node_ids 时用）。"""
    t = _norm(title)
    if not t:
        return None
    best: Optional[Tuple[int, str]] = None
    for n in pack.knowledge.nodes:
        name = _norm(n.name)
        if not name:
            continue
        score = 0
        if name == t:
            score = 100
        elif name in t:
            score = 60 + len(name)
        elif t in name:
            score = 40 + len(t)
        if score and (best is None or score > best[0]):
            best = (score, n.id)
    return best[1] if best else None


def match_node(pack: SubjectPack, *, title: str, chapter: str = "") -> Optional[str]:
    """小节 → 知识点的两级兜底匹配：先按标题，标题是结构词或匹配不上再按章名。

    章名常常就是知识点名（「§1.1 组成细胞的元素」↔ 知识点「组成细胞的元素」），
    只看标题会把整章内容漏掉。
    """
    if strip_title_number(title) not in STRUCTURAL_TITLES:
        hit = match_node_by_title(pack, title)
        if hit:
            return hit
    if chapter:
        return match_node_by_title(pack, chapter)
    return None


def build_resource(course_id: str, s: TextbookSection) -> KnowledgeResource:
    """一条教材小节 → 知识点上的 doc 资源（ingest 与知识点划分 apply 共用）。"""
    return KnowledgeResource(
        type="doc",
        title=(s.chapter + " · " + s.title) if s.chapter else s.title,
        url="/api/v1/courses/" + course_id + "/textbook/" + s.id,
        description=s.excerpt(),
    )


def map_to_nodes(
    pack: SubjectPack, sections: List[TextbookSection]
) -> Tuple[Dict[str, List[KnowledgeResource]], List[Dict[str, Any]]]:
    """返回 (node_id -> 资源列表, 未能映射的小节报告)。"""
    known = {n.id for n in pack.knowledge.nodes}
    by_node: Dict[str, List[KnowledgeResource]] = {}
    unmapped: List[Dict[str, Any]] = []

    for s in sections:
        targets = [nid for nid in s.node_ids if nid in known]
        if not targets:
            hit = match_node(pack, title=s.title, chapter=s.chapter)
            if hit:
                targets = [hit]
        if not targets:
            unmapped.append({"section_id": s.id, "title": s.title, "reason": "找不到对应知识点"})
            continue
        for nid in targets:
            by_node.setdefault(nid, []).append(build_resource(pack.course.id, s))
    return by_node, unmapped


# --------------------------------------------------------------------------
# 资产读写
# --------------------------------------------------------------------------

def asset_path(course_id: str) -> Path:
    return _ASSET_DIR / (course_id + ".json")


def structure_from_sections(sections: List[TextbookSection]) -> List[Dict[str, Any]]:
    """解析出来的小节 → 知识图谱用的章节树 [{title, page, sections: [...]}]。

    为什么要有这一步：知识图谱页读的是教材结构（`ocr/structure.json`），
    而导入时解析出来的是"扁平的节 + 章名"。不落地结构，老师传完 Word
    会看到"已解析 6 节"但画布仍是空的 —— 像没导进去。

    没有章的教材（Markdown / TXT 常见）：一节就是一层，不编造层级。
    纯文字教材没有真实页码，page 给 0（前端据此隐藏"翻到第 N 页"）。
    """
    chapters: List[Dict[str, Any]] = []
    by_title: Dict[str, Dict[str, Any]] = {}
    for sec in sections:
        title = (sec.title or "").strip()
        chapter = (sec.chapter or "").strip()
        if chapter:
            bucket = by_title.get(chapter)
            if bucket is None:
                bucket = {"title": chapter, "page": 0, "sections": []}
                by_title[chapter] = bucket
                chapters.append(bucket)
            if title and title != chapter:
                bucket["sections"].append({"title": title, "page": 0})
        elif title and title not in STRUCTURAL_TITLES:
            # 无章：这一节自己当一级节点，children 为空。
            # 「说明 / 前言 / 目录」这类结构词不进图 —— 画布上多一个叫"说明"的
            # 章节点，看着就像解析错了。
            chapters.append({"title": title, "page": 0, "sections": []})
    return chapters


def save_asset(course_id: str, sections: List[TextbookSection], source: str) -> Path:
    _ASSET_DIR.mkdir(parents=True, exist_ok=True)
    data = {
        "course_id": course_id,
        "source": source,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "count": len(sections),
        "sections": [
            {
                "id": s.id,
                "title": s.title,
                "chapter": s.chapter,
                "node_ids": s.node_ids,
                "content": s.content,
            }
            for s in sections
        ],
    }
    path = asset_path(course_id)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_asset(course_id: str) -> Optional[Dict[str, Any]]:
    path = asset_path(course_id)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def find_section(course_id: str, section_id: str) -> Optional[Dict[str, Any]]:
    data = load_asset(course_id)
    if not data:
        return None
    for s in data.get("sections") or []:
        if str(s.get("id")) == str(section_id):
            return s
    return None


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------

def ingest(
    pack: SubjectPack,
    sections: List[TextbookSection],
    *,
    source: str,
    replace: bool = True,
) -> Dict[str, Any]:
    """把教材挂到 pack 的知识点上（**就地修改 pack**，由调用方决定是否落盘）。

    幂等：replace=True 时先清掉该学科包里所有指向本课程教材资产的历史资源，
    因此重复导入不会堆叠出重复条目。
    """
    by_node, unmapped = map_to_nodes(pack, sections)

    removed = 0
    if replace:
        marker = "/api/v1/courses/" + pack.course.id + "/textbook/"
        for n in pack.knowledge.nodes:
            keep = [r for r in n.resources if marker not in (r.url or "")]
            removed += len(n.resources) - len(keep)
            n.resources = keep

    for n in pack.knowledge.nodes:
        for res in by_node.get(n.id, []):
            n.resources.append(res)

    return {
        "source": source,
        "sections": len(sections),
        "mapped_nodes": len(by_node),
        "resources_added": sum(len(v) for v in by_node.values()),
        "resources_removed": removed,
        "unmapped": unmapped,
    }


# --------------------------------------------------------------------------
# AI 兜底：规则匹配不上的小节，交给 LLM 做语义映射
#
# 为什么需要：`map_to_nodes` 只看标题里有没有知识点名，所以两种情况必然 0% 覆盖——
#   1) 纯文本没标题（整篇成了一节，标题是文件名）；
#   2) 有标题但叫法不同（老师写「1. 概念梳理」，知识点叫「集合的表示法」）。
# 这里只对 unmapped 的小节调用模型，正常教材（标题规范）一分钱都不花。
# --------------------------------------------------------------------------

_AI_MAP_SYSTEM = """你是教材结构与知识点的映射助手，只做一件事：判断某个教材小节讲的是哪个已有知识点。

硬性要求：
1. node_id 只能从给定清单里选，**不许编造**、不许自拟。
2. 如果小节内容与清单里所有知识点都无关（比如前言、附录、习题答案），node_id 给 null，不要硬凑。
3. confidence 用 0~1 表示把握程度；只能沾一点边的给低分（<0.5）。
4. 只输出 JSON，不要任何解释性文字。"""


def _node_catalog_text(pack: SubjectPack, limit: int = 80) -> str:
    """知识点清单（id | 名称 | 说明），控制长度避免 prompt 过长。"""
    lines = []
    for n in pack.knowledge.nodes[:limit]:
        desc = (n.description or "").replace("\n", " ").strip()[:40]
        lines.append(f"{n.id} | {n.name} | {desc}")
    return "\n".join(lines)


async def ai_map_unmapped(
    pack: SubjectPack,
    sections: List[TextbookSection],
    unmapped: List[Dict[str, Any]],
    *,
    llm: Any = None,
    batch: int = 8,
    min_conf: float = 0.55,
) -> Dict[str, str]:
    """把规则匹配不上的小节交给 LLM 做语义映射。

    返回 {section_id: node_id}。任何异常都返回已拿到的部分（宁缺勿错），
    调用方据此决定要不要落盘。
    """
    import logging

    logger = logging.getLogger(__name__)

    if not unmapped or not pack.knowledge.nodes:
        return {}

    if llm is None:
        from app.services.llm import get_llm

        llm = get_llm()
    if not getattr(llm, "available", False):
        logger.info("教材导入：LLM 不可用，跳过 AI 兜底映射")
        return {}

    known = {n.id for n in pack.knowledge.nodes}
    by_id: Dict[str, TextbookSection] = {s.id: s for s in sections}
    catalog = _node_catalog_text(pack)
    batch = max(1, int(batch or 8))
    out: Dict[str, str] = {}

    for i in range(0, len(unmapped), batch):
        chunk = unmapped[i : i + batch]
        want_ids = {u["section_id"] for u in chunk}
        payload = []
        for u in chunk:
            sec = by_id.get(u["section_id"])
            payload.append({
                "section_id": u["section_id"],
                "title": u.get("title") or "",
                "excerpt": ((sec.content if sec else "") or "")[:200],
            })

        user = (
            "【已有知识点清单】（id | 名称 | 说明）\n"
            + catalog
            + "\n\n【待映射的教材小节】\n"
            + json.dumps(payload, ensure_ascii=False, indent=1)
            + '\n\n输出 JSON：{"mapping":[{"section_id":"...","node_id":"或 null","confidence":0.0,"reason":"20 字内"}]}'
        )

        try:
            data = await llm.chat_json(
                [{"role": "system", "content": _AI_MAP_SYSTEM},
                 {"role": "user", "content": user}],
                temperature=0.1,
                max_tokens=2000,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("教材 AI 映射调用失败（跳过这一批）：%s", exc)
            continue

        rows = data.get("mapping") if isinstance(data, dict) else data
        if not isinstance(rows, list):
            logger.warning("教材 AI 映射返回格式不符，跳过这一批")
            continue

        for row in rows:
            if not isinstance(row, dict):
                continue
            sid = str(row.get("section_id") or "")
            nid = row.get("node_id")
            try:
                conf = float(row.get("confidence") or 0)
            except (TypeError, ValueError):
                conf = 0.0
            if sid not in want_ids:
                continue
            if not nid or str(nid) not in known:
                continue
            if conf < min_conf:
                logger.info("教材 AI 映射置信度不足（%s→%s, %.2f），不采纳", sid, nid, conf)
                continue
            out[sid] = str(nid)

    return out


def apply_ai_mapping(
    pack: SubjectPack,
    sections: List[TextbookSection],
    mapping: Dict[str, str],
) -> int:
    """把 AI 映射结果挂成知识点资源，返回新增条数。"""
    if not mapping:
        return 0
    by_id = {s.id: s for s in sections}
    nodes = {n.id: n for n in pack.knowledge.nodes}
    added = 0
    for sid, nid in mapping.items():
        sec = by_id.get(sid)
        node = nodes.get(nid)
        if sec is None or node is None:
            continue
        # 同一小节不要重复挂
        url = "/api/v1/courses/" + pack.course.id + "/textbook/" + sec.id
        if any((r.url or "") == url for r in node.resources):
            continue
        node.resources.append(build_resource(pack.course.id, sec))
        added += 1
    return added


# --------------------------------------------------------------------------
# AI 切分：整篇纯文本没有章节结构时，按知识点把长文切成小节
#
# 为什么单独做：`map_to_nodes` / `ContentAgent.divide` 都是「给已有小节分配知识点」，
# 前提是**先有节**。纯文本切出来只有 1 节（标题是文件名），怎么分配都只有一个点，
# 覆盖率算出来还是 100% —— 看起来成功，实际整本教材挤在一个知识点上。
# 所以这种情况要动的是"切"这一步。
# --------------------------------------------------------------------------

_AI_SPLIT_SYSTEM = """你负责把一份没有章节结构的教材正文，按知识点切成若干小节。

要求：
1. 只切分、不改写内容；每段的原文必须完整保留在对应小节里，不要总结、不要编造。
2. 一个小节对应一个知识点；顺序与原文一致。
3. 如果某段与所有知识点都无关（前言、目录、习题答案），action 给 "skip"。
4. node_id 只能从给定清单里选，不许编造。
5. 只输出 JSON。"""


def _looks_flat(sections: List[TextbookSection]) -> bool:
    """判断是不是「没切开」：只有 1 节、没有章信息、正文不算太短。

    阈值取得比较低（250 字）是刻意的：判错的代价很小——模型若认为本来就该是一节，
    会原样返回一节，调用方保留原结果；但漏判的代价很大（整本教材挤在一个知识点上）。
    """
    if len(sections) != 1:
        return False
    s = sections[0]
    if (s.chapter or "").strip():
        return False
    return len((s.content or "").strip()) >= 250


async def ai_split_sections(
    text: str,
    pack: SubjectPack,
    *,
    llm: Any = None,
    max_chars: int = 6000,
    min_conf: float = 0.5,
) -> List[TextbookSection]:
    """把纯文本按知识点切成小节。失败返回空列表（调用方保留原结果）。"""
    import logging

    logger = logging.getLogger(__name__)
    if not text.strip() or not pack.knowledge.nodes:
        return []

    if llm is None:
        from app.services.llm import get_llm

        llm = get_llm()
    if not getattr(llm, "available", False):
        return []

    known = {n.id for n in pack.knowledge.nodes}
    body = text[:max_chars]
    user = (
        "【知识点清单】（id | 名称 | 说明）\n"
        + _node_catalog_text(pack)
        + "\n\n【教材正文】\n"
        + body
        + """

输出 JSON：
{"sections":[{"title":"小节标题","content":"该小节的原文","node_id":"知识点id 或 null","confidence":0.0,"action":"map 或 skip"}]}"""
    )

    try:
        data = await llm.chat_json(
            [{"role": "system", "content": _AI_SPLIT_SYSTEM},
             {"role": "user", "content": user}],
            temperature=0.1,
            max_tokens=6000,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("教材 AI 切分失败：%s", exc)
        return []

    rows = data.get("sections") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return []

    out: List[TextbookSection] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        if str(row.get("action") or "map") == "skip":
            continue
        title = str(row.get("title") or "").strip()[:60]
        content = str(row.get("content") or "").strip()
        if not title or not content:
            continue
        nid = row.get("node_id")
        try:
            conf = float(row.get("confidence") or 0)
        except (TypeError, ValueError):
            conf = 0.0
        node_ids = [str(nid)] if nid and str(nid) in known and conf >= min_conf else []
        out.append(TextbookSection(
            id=f"ai-{i + 1}",
            title=title,
            content=content,
            chapter="",
            node_ids=node_ids,
        ))
    return out


# --------------------------------------------------------------------------
# 章节层级：把知识点按教材的「章 → 节」挂起来
#
# 为什么需要：`ContentAgent.divide_rule` 遇到「小节标题正好等于已有知识点名」时，
# 会走复用分支直接 continue —— 不会给这个知识点建父节点。
# 结果就是已有知识点全部悬在顶层，而章节点成了孤立的兄弟节点，
# 知识点树看起来是平铺的一排，章和小节混在一起（实测截图就是这个现象）。
#
# 这里在导入收尾统一补层级：按 chapter 建/找章节点，把该章下各小节对应的知识点挂成子节点。
# --------------------------------------------------------------------------

_RE_CHAPTER_PREFIX = re.compile(r"^第\s*[0-9一二三四五六七八九十百千]+\s*[章部分篇节]\s*")


def _clean_chapter_name(text: str) -> str:
    t = (text or "").strip()
    return _RE_CHAPTER_PREFIX.sub("", t).strip() or t


def _chapter_no(text: str) -> Optional[int]:
    m = re.match(r"^第\s*([0-9]+)\s*章", (text or "").strip())
    return int(m.group(1)) if m else None


def apply_chapter_hierarchy(
    pack: SubjectPack,
    sections: List[TextbookSection],
    node_of_section: Dict[str, str],
) -> Dict[str, Any]:
    """按教材章节补父子关系。返回 {"chapters": 章节点数, "linked": 挂到章下的知识点数}。"""
    from app.schemas.pack import KnowledgeNode

    by_id = {n.id: n for n in pack.knowledge.nodes}
    by_name = {n.name: n.id for n in pack.knowledge.nodes}
    used_ids = set(by_id)

    def next_id() -> str:
        i = 1
        while str(i) in used_ids:
            i += 1
        used_ids.add(str(i))
        return str(i)

    chapters: list[str] = []
    linked = 0
    for ch in dict.fromkeys((s.chapter or "").strip() for s in sections):
        if not ch:
            continue
        kids = []
        for s in sections:
            if (s.chapter or "").strip() != ch:
                continue
            nid = node_of_section.get(s.id)
            if nid:
                kids.append(nid)
        if not kids:
            continue

        ch_name = _clean_chapter_name(ch)
        cid = by_name.get(ch_name) or by_name.get(ch)
        if not cid:
            # divide_rule 建的章名可能带「第 1 章 」前缀，按清理后的名字再找一遍，
            # 否则会为同一章再建一个空壳节点（实测出现过 5 章变 10 章）。
            for n in pack.knowledge.nodes:
                if _clean_chapter_name(n.name) == ch_name:
                    cid = n.id
                    # 顺手把「第 1 章 软件过程与生命周期」规范成「软件过程与生命周期」
                    if not (n.parent or "").strip() and n.name != ch_name:
                        n.name = ch_name
                        by_name[ch_name] = cid
                    break
        if not cid:
            # 老师可能在后台把章节点改成简名（如「第十八章 新发和再现原虫…」→「新发原虫」），
            # 只按名字找就会给同一章再建一个空壳。退一步按源头描述
            # 「来自教材章节「原标题」」找——它记录的是导入时的章标题，改名不会动它。
            tag = "来自教材章节「" + ch + "」"
            for n in pack.knowledge.nodes:
                if (n.description or "").strip().startswith(tag):
                    cid = n.id
                    break
        if not cid:
            cid = next_id()
            node = KnowledgeNode(
                id=cid, name=ch_name, chapter=_chapter_no(ch),
                description="来自教材章节「" + ch + "」", parent=None,
            )
            pack.knowledge.nodes.append(node)
            by_id[cid] = node
            by_name[ch_name] = cid
            chapters.append(cid)

        for kid in dict.fromkeys(kids):
            if kid == cid:
                continue
            n = by_id.get(kid)
            # 已有父节点的不动（可能是老师手工挂的）
            if n is not None and not (n.parent or "").strip():
                n.parent = cid
                linked += 1

    return {"chapters": len(chapters), "linked": linked}
