"""知识点划分智能体（ContentAgent）。

老师上传教材后得到一堆小节，但「小节 → 知识点」是语义工作：
老的兜底只是标题字符串匹配，标题与知识点名不一致的小节全部进 unmapped 黑洞
（实测 biology-g1：76 节教材、0 个知识点、0 挂载）。

本智能体读「教材小节 + 学科包现有知识点」产出**划分草稿**：
- 优先复用现有知识点（reuse_map）
- 覆盖不了的新建（new_nodes：name / 章序号 / 描述 / 父级引用 / 拥有哪些小节）
- 与学科无关的小节（目录/使用说明）明确标记跳过

id 编排（assign_ids）：数字层级 —— 顶层节点从 1 起递增，子节点 = <父id>.<序号>
（如 1、2、1.1、1.2），学科无关、不会再产出「kb-组成细胞的元素」这类中文 id。

divide_rule（上传教材的主路，不调模型、永远可用）产出**章→节两层**：
- 标准教材：章名「第1章 走近细胞」→ 父知识点；小节「一、细胞学说」→ 子知识点。
- 知识库式教材（章名是「§1.1 …」这种节级编号）：按 § 编号归组到「第N章」父，
  章名自身降为子知识点 —— biology-g1 的知识库文档就是这个形态。
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from app.services.llm import LLMClient, LLMUnavailable, get_llm
from app.services.textbook import (
    STRUCTURAL_TITLES,
    TextbookSection,
    match_node_by_title,
    strip_title_number,
)

logger = logging.getLogger(__name__)

SYSTEM = """你是一位教材编辑，擅长把教材章节整理成清晰的知识点体系。

划分原则：
1. 知识点分两层：章级知识点（parent 留空）与章下的小节级知识点
   （parent 填它所在章的章级知识点名，不带编号）。
2. 每个实质性小节都要归入恰好一个知识点（多个小节可以归同一个知识点）。
3. 优先复用已有知识点（给它的 node_id）；已有知识点覆盖不了时才新建。
4. 新知识点：name 用 2~12 字的学科术语（不带编号），description 用一句话概括，
   chapter 填它所在章的序号（整数；没有章信息填 null）。
5. 结构性小节（标题是「正文」「常见错点」「习题」这类词）跟随所在章的知识点，
   不单独建点。
6. 语义重复的小节（同一概念的正文与错点）合并到同一个知识点。
7. 目录、使用说明等与学科内容无关的小节，action 填 "skip" 并给 reason。

只输出 JSON，不要任何解释文字。"""

_CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _chapter_no(chapter: str) -> Optional[int]:
    """从章名提取序号：「第3章 …」「第三章 …」「§2.1 …」→ int。"""
    m = re.search(r"第\s*([0-9]+|[一二三四五六七八九十]+)\s*章", chapter or "")
    if m:
        raw = m.group(1)
        if raw.isdigit():
            return int(raw)
        if len(raw) == 1:
            return _CN_DIGITS.get(raw)
        if raw == "十":
            return 10
        m2 = re.match(r"^([一二三四五六七八九])?十([一二三四五六七八九])?$", raw)
        if m2:
            return (10 if not m2.group(1) else _CN_DIGITS[m2.group(1)] * 10) + (
                _CN_DIGITS.get(m2.group(2) or "", 0)
            )
        return None
    m = re.match(r"^\s*§?\s*(\d+)", chapter or "")
    return int(m.group(1)) if m else None


class ContentAgent:
    name = "content-agent"

    def __init__(self, llm: Optional[LLMClient] = None):
        self.llm = llm or get_llm()

    # ------------------------------------------------------------------
    # 主路：LLM 划分
    # ------------------------------------------------------------------

    async def divide(
        self, *, pack: Any, sections: List[TextbookSection], excerpt_len: int = 110
    ) -> Dict[str, Any]:
        """产出划分草稿（不写盘）。pack 是 SubjectPack（只读，用它的现有知识点）。"""
        if not self.llm.available:
            raise LLMUnavailable("未配置 LLM，走规则划分")

        existing = [(n.id, n.name) for n in pack.knowledge.nodes]
        existing_ids = {nid for nid, _ in existing}

        lines = []
        for s in sections:
            tag = ("[" + s.chapter + "] ") if s.chapter else ""
            lines.append(f"- {s.id} {tag}{s.title}：{s.excerpt(excerpt_len)}")
        existing_txt = "\n".join(f"- {nid}（{name}）" for nid, name in existing) or "（暂无）"

        user = f"""【课程】{pack.course.name}
【已有知识点】（优先复用，格式：node_id（名称））
{existing_txt}

【教材小节】（格式：id [章] 标题：摘要）
{chr(10).join(lines)}

请给每个小节分配知识点，输出 JSON：
{{
  "assignments": [
    {{"section_id": "…", "action": "reuse", "node_id": "已有知识点id"}},
    {{"section_id": "…", "action": "new", "name": "新知识点名", "description": "一句话描述", "chapter": 1, "parent": "所在章的章级知识点名（章级知识点自身留空）"}},
    {{"section_id": "…", "action": "skip", "reason": "为什么跳过"}}
  ]
}}"""

        data = await self.llm.chat_json(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            temperature=0.1,
            max_tokens=12000,
        )
        raw = (data or {}).get("assignments") if isinstance(data, dict) else data
        if not isinstance(raw, list):
            raise LLMUnavailable("知识点划分未返回有效 assignments")

        return self._normalize(raw, sections, existing_ids)

    def _normalize(
        self,
        raw: List[Any],
        sections: List[TextbookSection],
        existing_ids: set,
    ) -> Dict[str, Any]:
        """把模型的 assignments 归整成草稿结构，并兜住模型的常见失误。"""
        by_sec = {s.id: s for s in sections}
        assigned: set = set()
        new_nodes: List[Dict[str, Any]] = []
        new_index: Dict[str, Dict[str, Any]] = {}
        reuse_map: Dict[str, List[str]] = {}
        unassigned: List[Dict[str, Any]] = []

        for it in raw:
            if not isinstance(it, dict):
                continue
            sid = str(it.get("section_id") or "")
            s = by_sec.get(sid)
            if s is None or sid in assigned:
                continue  # 模型编造/重复的 section_id：丢弃
            action = str(it.get("action") or "")
            if action == "reuse":
                nid = str(it.get("node_id") or "")
                if nid in existing_ids:
                    reuse_map.setdefault(nid, []).append(sid)
                    assigned.add(sid)
            elif action == "new":
                name = strip_title_number(str(it.get("name") or ""))[:24]
                if name:
                    node = new_index.get(name)
                    if node is None:
                        parent = strip_title_number(str(it.get("parent") or "").strip())[:24]
                        node = {
                            "name": name,
                            "description": str(it.get("description") or "")[:200],
                            "chapter": it.get("chapter") if isinstance(it.get("chapter"), int) else None,
                            "parent_key": parent or None,
                            "section_ids": [],
                        }
                        new_index[name] = node
                        new_nodes.append(node)
                    node["section_ids"].append(sid)
                    assigned.add(sid)
            elif action == "skip":
                unassigned.append({"section_id": sid, "title": s.title,
                                   "reason": str(it.get("reason") or "模型标记跳过")})
                assigned.add(sid)

        for s in sections:
            if s.id not in assigned:
                unassigned.append({"section_id": s.id, "title": s.title, "reason": "模型未分配"})

        # 模型给了 parent（章名）但草稿里没有该章级节点 → 按章名自动补一个父，
        # 否则 assign_ids 解析不到父会把子降级成顶层点，层级就丢了。
        all_names = {n["name"] for n in new_nodes}
        for node in list(new_nodes):
            pk = node.get("parent_key")
            if not pk or pk in all_names:
                continue
            sid = (node.get("section_ids") or [""])[0]
            sec = by_sec.get(sid)
            raw_ch = (sec.chapter if sec else "") or pk
            new_nodes.append({
                "name": pk,
                "description": "来自教材章节「" + raw_ch + "」",
                "chapter": _chapter_no(raw_ch) if sec else None,
                "section_ids": [],
            })
            all_names.add(pk)

        return {
            "strategy": "llm",
            "new_nodes": new_nodes,
            "reuse_map": reuse_map,
            "unassigned": unassigned,
            "section_count": len(sections),
        }

    # ------------------------------------------------------------------
    # 兜底：纯规则划分（上传教材的主路：不调模型、不联网，永远可用）
    # ------------------------------------------------------------------

    #: 「§1.1 xxx」「1.2 xxx」风格的章名：教材把节写成了章（知识库式教材），
    #: 其真实父级是「第N章」（编号从 §x.y 提取），章名自身降为子知识点。
    _RE_PARA_CHAPTER = re.compile(r"^\s*§?\s*\d+(?:\.\d+)+\s*\S+")

    def divide_rule(self, *, pack: Any, sections: List[TextbookSection]) -> Dict[str, Any]:
        """章 → 父知识点、实质小节 → 子知识点（章→节两层结构）。

        两类教材形态：
        - 标准教材：章名「第1章 走近细胞」→ 父「走近细胞」；小节「一、细胞学说」→ 子。
        - 知识库式教材：章名本身是节级编号「§1.1 组成细胞的元素」→ 父「第1章」
          （编号从 § 提取），章名降为子知识点「组成细胞的元素」。

        防碎点：小节名能被本章子节点名包含（「糖类」⊂「糖类与脂质的种类和功能」）
        时挂那个子，不另建点；结构词小节（正文/常见错点）挂本章最后一个实质子节点
        （无子时挂父）。章名/节名能匹配现有知识点则复用；父级同理 —— 删子重传时
        父不会重建出重复点，幂等性保持。
        """
        new_nodes: List[Dict[str, Any]] = []
        reuse_map: Dict[str, List[str]] = {}
        unassigned: List[Dict[str, Any]] = []

        top_index: Dict[str, Dict[str, Any]] = {}      # 顶层散点（无章）按名去重
        children_by_parent: Dict[str, List[Dict[str, Any]]] = {}  # 父名 → 子节点列表
        parent_entry: Dict[str, Dict[str, Any]] = {}   # 父名 → {"reuse_id", "draft"}

        def ensure_parent(parent_name: str, ch_no: Optional[int], raw_chapter: str, implicit: bool) -> Dict[str, Any]:
            entry = parent_entry.get(parent_name)
            if entry is None:
                hit = match_node_by_title(pack, parent_name)
                if hit:
                    # 现有同名知识点直接当父：子挂它下面，父不重建
                    entry = {"reuse_id": hit, "draft": None, "implicit": implicit}
                else:
                    draft = {
                        "name": parent_name,
                        "description": "来自教材章节「" + raw_chapter + "」",
                        "chapter": ch_no,
                        "section_ids": [],
                    }
                    new_nodes.append(draft)
                    entry = {"reuse_id": None, "draft": draft, "implicit": implicit}
                parent_entry[parent_name] = entry
            return entry

        for s in sections:
            # 1) 小节标题本身能匹配现有知识点 → 复用
            hit = match_node_by_title(pack, s.title)
            if hit:
                reuse_map.setdefault(hit, []).append(s.id)
                continue
            # 2) 章名匹配现有知识点（含「正文」这类结构词小节：只能靠章）
            ch = (s.chapter or "").strip()
            if ch:
                hit = match_node_by_title(pack, ch)
                if hit:
                    reuse_map.setdefault(hit, []).append(s.id)
                    continue
            # 3) 有可用章 → 章父 + 节子两层
            if ch:
                ch_no = _chapter_no(ch)
                implicit = ch_no is not None and self._RE_PARA_CHAPTER.match(ch) is not None
                parent_name = ("第" + str(ch_no) + "章") if implicit else strip_title_number(ch)
                # 上限 24：真实教材章名带「第N章」前缀常到 17+ 字（如人教数学
                # 「第2章 一元二次函数、方程和不等式」= 17 字），16 会把整章拒掉
                parent_ok = implicit or (
                    bool(parent_name)
                    and len(parent_name) <= 24
                    and parent_name not in ("教材", "讲义", "目录")
                )
                if parent_ok:
                    entry = ensure_parent(parent_name, ch_no, ch, implicit)
                    kids = children_by_parent.setdefault(parent_name, [])
                    name = strip_title_number(s.title)
                    # 上限 24 与章名一致：真实教材节名也有 19 字的（人教数学
                    # 「充分条件、必要条件与全称量词、存在量词」），16 会把整节
                    # 静默并入前一节、知识点树里看不到该节
                    if name and len(name) >= 2 and len(name) <= 24 and name not in STRUCTURAL_TITLES:
                        if entry["draft"] is not None:
                            if implicit:
                                ch_name = strip_title_number(ch)
                                if name != ch_name and kids:
                                    # 知识库式教材（§x.y 当章）：章名行小节自身就是知识点
                                    # （name == ch_name 时落到下方建子），其余实义小节
                                    # （作用机理/三大特性…）是它的内部段落 → 挂章名行子
                                    kids[0]["section_ids"].append(s.id)
                                    continue
                            else:
                                if name == parent_name:
                                    # 显式章的章名行小节（标题与章名相同）→ 挂父
                                    entry["draft"]["section_ids"].append(s.id)
                                    continue
                                dup = next((k for k in kids if name in k["name"] or k["name"] in name), None)
                                if dup is not None:
                                    # 「糖类」⊂「糖类与脂质的种类和功能」→ 挂已有子，不碎点
                                    dup["section_ids"].append(s.id)
                                    continue
                        node = {
                            "name": name,
                            "description": "来自教材小节「" + s.title + "」",
                            "chapter": ch_no,
                            "parent_key": entry["reuse_id"] or parent_name,
                            "section_ids": [s.id],
                        }
                        kids.append(node)
                        new_nodes.append(node)
                        continue
                    # 结构词/超长小节标题 → 挂本章最后一个子；无子挂父（父复用时挂现有父）
                    if kids:
                        kids[-1]["section_ids"].append(s.id)
                    elif entry["draft"] is not None:
                        entry["draft"]["section_ids"].append(s.id)
                    else:
                        reuse_map.setdefault(entry["reuse_id"], []).append(s.id)
                    continue
            # 4) 没有章（或章名不可用）：小节标题自己建顶层点；
            #    结构词（使用说明/节点总表…）和超长标题不像知识点，不建、如实进未归属
            name = strip_title_number(s.title)
            if name and 2 <= len(name) <= 16 and name not in STRUCTURAL_TITLES:
                node = top_index.get(name)
                if node is None:
                    node = {
                        "name": name,
                        "description": "来自教材小节「" + s.title + "」",
                        "chapter": None,
                        "section_ids": [],
                    }
                    top_index[name] = node
                    new_nodes.append(node)
                node["section_ids"].append(s.id)
                continue
            unassigned.append({"section_id": s.id, "title": s.title, "reason": "无法确定归属"})

        return {
            "strategy": "rule",
            "new_nodes": new_nodes,
            "reuse_map": reuse_map,
            "unassigned": unassigned,
            "section_count": len(sections),
        }

    # ------------------------------------------------------------------
    # 草稿 → 可写盘的节点描述（upload / 手动添加端点调用）
    # ------------------------------------------------------------------

    @staticmethod
    def assign_ids(
        draft: Dict[str, Any], existing_ids: set, slug_fn=None
    ) -> Dict[str, Any]:
        """给草稿里的 new_nodes 生成与现有知识点不冲突的**数字层级 id**（就地修改并返回草稿）。

        编排：顶层节点（无 parent_key）从 1 起取未占用整数；子节点 = <父id>.<序号>，
        如 1、2、1.1、1.2 —— id 自带层级语义，与 discrete-math 等既有包的
        「1.1」式 id 一脉相承。teacher 审核草稿期间学科包可能被别人改过，
        因此 id 分配放在落盘前而不是 divide 时。

        parent_key 的解析顺序：
        1. 草稿内父节点名（divide_rule/LLM 草稿的内部引用）→ 用该父的 id；
        2. 已有节点 id（手动添加场景直接传现有父 id）→ 直接作为父 id；
        3. 都解析不到 → 降级为顶层整数 id（parent 清空，不悬空）。
        解析成功后写入 node["parent"]，草稿内部的 parent_key 同时清除。
        """
        used = set(existing_ids)
        nodes = draft.get("new_nodes") or []

        def next_int() -> str:
            n = 1
            while str(n) in used:
                n += 1
            return str(n)

        for node in nodes:
            if node.get("parent_key"):
                continue
            nid = next_int()
            used.add(nid)
            node["id"] = nid

        name_to_id = {n["name"]: n["id"] for n in nodes if n.get("id")}
        for node in nodes:
            pk = node.get("parent_key")
            if not pk:
                continue
            parent_id = name_to_id.get(pk) or (pk if pk in existing_ids else None)
            if parent_id is None:
                node.pop("parent_key", None)
                nid = next_int()
                used.add(nid)
                node["id"] = nid
                continue
            node["parent"] = parent_id
            k = 1
            while parent_id + "." + str(k) in used:
                k += 1
            nid = parent_id + "." + str(k)
            used.add(nid)
            node["id"] = nid
            node.pop("parent_key", None)
        return draft