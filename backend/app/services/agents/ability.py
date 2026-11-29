"""能力维度拆分智能体。

把「老师写不动的部分」交给模型：
- 从课程的知识点树与任务描述中，**归纳出 4~10 个能力维度**
- 为每个任务产出**能力权重向量**（和为 1）

产出的结果与旧系统手写的 `RADAR_DIMS` / `TASK_DIM_WEIGHTS` 结构完全兼容，
因此可以直接替换，且后续匹配算法无需改动。
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from app.services.llm import LLMClient, LLMUnavailable, get_llm

logger = logging.getLogger(__name__)

_ID_SAFE = re.compile(r"[^a-z0-9_]")


def _slugify(s: str, fallback: str) -> str:
    """把模型给的中文/乱码 id 规整为 ascii 标识。"""
    t = (s or "").strip().lower()
    t = re.sub(r"[\s\-]+", "_", t)
    t = _ID_SAFE.sub("", t)
    if not t or not t[0].isalpha():
        t = fallback
    return t[:24]


SYSTEM_SPLIT = """你是一位资深的课程与教学能力模型设计专家，精通 OBE（成果导向教育）与能力本位课程设计。
你的任务是从一门课程的内容中，归纳出一套**可测量、可评分、互相区分**的能力维度体系。

要求：
1. 维度数量 4~10 个。太少无法区分，太多无法聚焦。
2. 维度必须**彼此正交**（不要出现"能建表"和"能写SQL"这种包含关系）。
3. 维度名称要**动词化、可观测**，例如"数据建模""逻辑推理""形式化证明""算法设计"，而不是"知识掌握"这种空泛表述。
4. 每个维度必须有明确的**可评估内涵**（desc），说明达到该维度高分的表现是什么。
5. id 必须是纯小写英文/数字/下划线（如 logic、proof、model），不能有中文。
6. 必须结合课程的实际内容，不要套用通用模板。

只输出 JSON，不要任何解释文字。"""

SYSTEM_LINK = """你是课程设计专家。一门课的知识图谱里有若干**一级节点**，它们混着两类东西：
- 能力节点：名称是能力语句（如"能够使用数据库""能够进行数据库设计"），是课程的培养目标；
- 内容节点：教材的章节或主题（如"第1章 数据库概论""索引与查询优化"），是学习的载体。

你的任务：
1. 逐个判断每个一级节点是「能力」还是「内容」。
2. 若能力节点少于 3 个，补齐到 3~8 个：id 用 ab_ 前缀的纯英文（如 ab_sql），名称写成"能够…"的能力语句，并给出可评估的 desc。
3. 把每个**内容**节点归入恰好一个能力，并给出它在该能力下的权重 weight（0~100，同一能力下的内容合计 100）。
4. 归属和权重都要有依据（reason 一句话：为什么归这个能力、为什么是这个分量），不要平均主义。
5. 确实承载不了能力的内容（如"课程介绍"）放进 unassigned，不要硬塞。
6. ability_id 只能引用 abilities 列表里的 id。

只输出 JSON，不要任何解释文字：
{
  "abilities": [{"id": "ab_sql", "name": "能够编写SQL并管理数据表", "desc": "…", "existing": false}],
  "assignments": [{"node_id": "2", "ability_id": "ab_sql", "weight": 30, "reason": "该章是SQL操作的直接载体"}],
  "unassigned": [{"node_id": "9", "reason": "课程介绍类内容，不承载能力"}]
}"""

SYSTEM_WEIGHT = """你是一位课程评估专家。给定一门课程的能力维度体系与每个任务的具体内容，
你要为每个任务打出一个**能力权重向量**，表示该任务考察了哪些能力、各占多大比重。

要求：
1. 每个任务的权重**必须归一化**：所有权重之和严格等于 1.0。
2. 每个任务涉及 2~5 个维度，不要只给一个（除非该任务确实只考一种能力）。
3. 主要考察的能力权重应在 0.4~0.8；次要能力 0.1~0.3；不要出现 0.01 这种无意义的值。
4. 必须根据任务的**实际内容**判断，不要平均分配。
5. 只能使用给定的维度 id，不得新造。

只输出 JSON，不要任何解释文字。"""


class AbilityAgent:
    name = "ability-agent"

    def __init__(self, llm: Optional[LLMClient] = None):
        self.llm = llm or get_llm()

    # ------------------------------------------------------------------

    def _knowledge_digest(self, nodes: List[Dict[str, Any]], limit: int = 120) -> str:
        lines = []
        by_parent: Dict[Optional[str], List[Dict[str, Any]]] = {}
        for n in nodes:
            by_parent.setdefault(n.get("parent"), []).append(n)

        def walk(parent, depth):
            for n in by_parent.get(parent, [])[:limit]:
                lines.append("  " * depth + f"- {n.get('name')}（{n.get('id')}）")
                if depth < 2:
                    walk(n.get("id"), depth + 1)

        walk(None, 0)
        return "\n".join(lines[:limit])

    def _task_digest(self, tasks: List[Dict[str, Any]], stages: Dict[str, Any]) -> str:
        lines = []
        for t in tasks:
            sts = stages.get(t["id"]) or []
            stems = []
            for st in sts:
                for it in st.get("items", []):
                    p = it.get("payload") or {}
                    s = p.get("stem") or p.get("task_title") or p.get("task_title") or ""
                    if not s:
                        g = p.get("guide")
                        if isinstance(g, list) and g:
                            s = next((x for x in reversed(g) if "请补充" in x or "补充" in x), g[-1])
                    if s:
                        stems.append(str(s)[:80])
            lines.append(
                f"- {t['id']} {t['name']}｜关卡目标: {t.get('level_title','')}"
                + (f"｜题目片段: {' / '.join(stems[:3])}" if stems else "")
            )
        return "\n".join(lines)

    # ------------------------------------------------------------------

    async def split_dims(
        self,
        course_name: str,
        course_desc: str,
        knowledge_nodes: List[Dict[str, Any]],
        tasks: List[Dict[str, Any]],
        stages: Dict[str, Any],
        *,
        min_dims: int = 4,
        max_dims: int = 8,
    ) -> List[Dict[str, Any]]:
        kb = self._knowledge_digest(knowledge_nodes)
        tb = self._task_digest(tasks, stages)
        user = f"""【课程】{course_name}
【课程说明】{course_desc or '（无）'}

【知识点体系】
{kb}

【关卡与任务】
{tb}

请归纳出该课程的 {min_dims}~{max_dims} 个能力维度。

输出 JSON：
{{
  "dims": [
    {{"id": "logic", "name": "逻辑推理", "desc": "能够识别命题结构，正确使用真值表与推理规则进行演绎，并能判断论证有效性"}}
  ],
  "rationale": "一段话说明维度划分的依据（100字内）"
}}"""
        data = await self.llm.chat_json(
            [{"role": "system", "content": SYSTEM_SPLIT}, {"role": "user", "content": user}],
            temperature=0.3,
        )
        raw = data.get("dims") if isinstance(data, dict) else data
        if not isinstance(raw, list) or not raw:
            raise LLMUnavailable("能力拆分未返回有效 dims")

        out: List[Dict[str, Any]] = []
        used: set[str] = set()
        for i, d in enumerate(raw[:max_dims]):
            did = _slugify(d.get("id") or "", f"dim{i + 1}")
            while did in used:
                did = f"{did}_{i + 1}"
            used.add(did)
            out.append(
                {
                    "id": did,
                    "name": (d.get("name") or did).strip(),
                    "desc": (d.get("desc") or "").strip(),
                    "generated_by": self.name,
                }
            )
        if len(out) < min_dims:
            logger.warning("模型只返回 %d 个维度，少于下限 %d", len(out), min_dims)
        return out

    # ------------------------------------------------------------------

    async def assign_weights(
        self,
        course_name: str,
        dims: List[Dict[str, Any]],
        tasks: List[Dict[str, Any]],
        stages: Dict[str, Any],
    ) -> Dict[str, Dict[str, float]]:
        dim_list = "\n".join(f"- {d['id']}｜{d['name']}｜{d.get('desc','')}" for d in dims)
        tb = self._task_digest(tasks, stages)
        ids = [t["id"] for t in tasks]
        user = f"""【课程】{course_name}

【能力维度】
{dim_list}

【任务清单】
{tb}

请为下面这 {len(ids)} 个任务分别给出能力权重向量（每个任务权重和 = 1.0）：
{', '.join(ids)}

输出 JSON：
{{
  "weights": {{
    "{ids[0] if ids else '1.1'}": {{"{dims[0]['id'] if dims else 'logic'}": 0.6, "{dims[1]['id'] if len(dims) > 1 else 'proof'}": 0.3, "其他id": 0.1}}
  }}
}}"""
        data = await self.llm.chat_json(
            [{"role": "system", "content": SYSTEM_WEIGHT}, {"role": "user", "content": user}],
            temperature=0.2,
        )
        raw = data.get("weights") if isinstance(data, dict) else data
        if not isinstance(raw, dict):
            raise LLMUnavailable("权重生成未返回有效 weights")

        valid = {d["id"] for d in dims}
        out: Dict[str, Dict[str, float]] = {}
        for tid in ids:
            w = raw.get(tid) or {}
            if not isinstance(w, dict):
                continue
            clean = {
                k: float(v)
                for k, v in w.items()
                if k in valid and isinstance(v, (int, float)) and float(v) > 0
            }
            if not clean:
                continue
            total = sum(clean.values())
            out[tid] = {k: round(v / total, 4) for k, v in clean.items()}
        missing = [t for t in ids if t not in out]
        if missing:
            logger.warning("以下任务未获得权重：%s", missing)
        return out

    # ------------------------------------------------------------------

    async def link_abilities(
        self, course_name: str, knowledge_nodes: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """产「内容节点 → 能力」挂接提案。

        只提案不落盘：前端把提案应用到本地画布（可逐行改），老师确认后走既有
        保存接口，权重配平由 normalize_sibling_weights 兜底。
        """
        digest = self._knowledge_digest(knowledge_nodes, limit=200)
        user = f"""【课程】{course_name}

【节点树】
{digest}

请判断哪些一级节点是能力、哪些是内容，把内容挂到能力下并配权重，输出 JSON。"""
        data = await self.llm.chat_json(
            [{"role": "system", "content": SYSTEM_LINK}, {"role": "user", "content": user}],
            temperature=0.2,
        )
        if not isinstance(data, dict):
            raise LLMUnavailable("能力挂接未返回有效 JSON")
        abilities = data.get("abilities") or []
        assignments = data.get("assignments") or []
        unassigned = data.get("unassigned") or []
        if not isinstance(abilities, list) or not isinstance(assignments, list):
            raise LLMUnavailable("能力挂接返回结构不完整")
        return {
            "abilities": [a for a in abilities if isinstance(a, dict)],
            "assignments": [a for a in assignments if isinstance(a, dict)],
            "unassigned": [u for u in unassigned if isinstance(u, dict)],
            "agent": self.name,
        }

    # ------------------------------------------------------------------

    async def run(
        self,
        course_name: str,
        course_desc: str,
        knowledge_nodes: List[Dict[str, Any]],
        levels: List[Dict[str, Any]],
        stages: Dict[str, Any],
        *,
        max_dims: int = 8,
    ) -> Dict[str, Any]:
        """一次跑完：拆维度 + 配权重。"""
        tasks: List[Dict[str, Any]] = []
        for lv in levels:
            for t in lv.get("tasks", []):
                tasks.append({**t, "level_title": lv.get("goal", "")})

        dims = await self.split_dims(
            course_name, course_desc, knowledge_nodes, tasks, stages, max_dims=max_dims
        )
        weights = await self.assign_weights(course_name, dims, tasks, stages)
        return {"dims": dims, "task_ability": weights, "agent": self.name}
