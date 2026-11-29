"""5C（课赛证研岗）目标库智能体。

职责
----
1. `research()` —— **联网实时探查**：针对课程所属学科，用搜索 API 找出
   真实的进阶课程 / 学科竞赛 / 职业认证 / 科研方向 / 目标岗位，
   并**保留来源 URL 作为溯源**（provenance），杜绝凭空编造。
2. `map_requirements()` —— 把探查到的条目映射到本课程的能力维度上，
   产出 `requirements`（门槛）与 `weights`（重视系数）。
3. `import_items()` —— 无搜索密钥时的降级通道：由具备联网能力的**外部智能体**
   产出 JSON 后导入（本平台自身不必联网）。

数学校验（关键）
----------------
- requirements 阈值 ∈ [40, 92]：太高导致永远无法解锁，太低失去区分度。
- 阈值**必须可达**：若某维度的课程最大可得分为 M，阈值不得超过 M。
- weights ∈ [0.2, 2.0]。
- 校验「能力全满时可解锁」，避免生成死条目。
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from app.services.llm import LLMClient, LLMUnavailable, get_llm
from app.services.search import SearchResult, SearchUnavailable, get_search

logger = logging.getLogger(__name__)

_META_NOISE = {"无", "none", "null", "-", "未知", "无明确学分", "无明确", "暂无"}


def _clean_meta(raw: Any) -> str:
    """把模型给的备注归一成一行能看的字。

    模型对这个字段很不老实，三种写法都见过：
      {"level": "国家级", "issuer": "组委会"}   → 国家级 · 组委会
      "国家级/省教育厅/无明确学分/无/高"        → 国家级 · 省教育厅（"无"和末尾的置信度都扔掉）
      "匹配度: 高"                              → 原样保留
    """
    if raw is None:
        return ""
    if isinstance(raw, dict):
        parts = [str(v) for v in raw.values()]
    else:
        parts = re.split(r"[/|｜;；]", str(raw))
    out: List[str] = []
    for part in parts:
        t = part.strip()
        if not t or t.lower() in _META_NOISE:
            continue
        out.append(t)
    # 末尾的"高/中/低"是模型顺手写进来的置信度，不属于备注
    if out and out[-1] in ("高", "中", "低"):
        out.pop()
    return " · ".join(dict.fromkeys(out))[:80]


CATEGORIES = ["course", "competition", "certificate", "research", "position"]

CATEGORY_LABEL = {
    "course": "进阶课程",
    "competition": "学科竞赛",
    "certificate": "职业资格认证",
    "research": "科研方向",
    "position": "目标岗位",
}

#: 每类的探查查询模板（{subject} 会替换为学科名）
QUERY_TEMPLATES = {
    "course": [
        "{subject} 后续课程 培养方案 课程体系",
        "{subject} 先修 后续 专业核心课 大学",
        "{subject} 考研 专业课 考试科目",
    ],
    "competition": [
        "全国大学生 {subject} 竞赛 主办单位 级别",
        "{subject} 学科竞赛 榜单 国家级 省部级",
        "大学生 {subject} 相关竞赛 获奖 含金量",
    ],
    "certificate": [
        "{subject} 职业资格 认证 证书 颁发机构",
        "{subject} 相关 职业技能等级证书 1+X",
        "软考 华为认证 {subject} 认证体系",
    ],
    "research": [
        "{subject} 研究方向 前沿 课题",
        "{subject} 国家自然科学基金 立项 方向",
        "{subject} 本科 科研训练 大创项目",
    ],
    "position": [
        "{subject} 岗位 招聘 任职要求",
        "{subject} 工程师 校招 JD 技能要求",
        "{subject} 相关 职业 能力要求 薪资",
    ],
}

SYSTEM_STRUCT = """你是一位严谨的教育数据研究员。我会给你一批**联网搜索结果**（含标题、摘要、URL），
你要从中提取出真实存在的目标条目，并**严格基于给定材料**作答。

铁律：
1. **绝对不许编造**。每个条目必须能在给定材料中找到依据。找不到就少给几条。
2. 每个条目必须附上它依据的**来源 URL**（从材料里原样复制，不得改写）。
3. `requirements`（能力门槛）与 `weights`（重视系数）见下方说明。
4. `meta` 字段：竞赛填级别（国家级/省部级/校级/国际级）；证书填颁发机构；
   课程填学分；科研填"可立项"或"前沿方向"；岗位填"匹配度"。
5. `confidence`：材料明确写出的填 high，能从多处推断的填 medium，推测的填 low。

只输出 JSON，不要任何解释文字。"""

SYSTEM_MAP = """你是一位课程能力评估专家。给定：① 一门课程的能力维度体系（含各维度说明）
② 一批来自真实世界的目标条目（竞赛/证书/岗位/课程/科研）。

请为每个条目推断：
- `requirements`：**达到该目标所需的最低能力门槛**（只需要 2~4 个最相关的维度）
- `weights`：每个被引用的维度对该目标的**相对重要程度**（0.2~2.0）

思考要点：
- 门槛要能区分"刚入门"和"已具备该目标实力"。热门国家级竞赛门槛高（80-90），校级/入门级低（55-70）。
- 岗位类：核心技能维度权重高（1.4-1.8），边缘技能低（0.3-0.7）。
- 证书类：认证覆盖的技能维度门槛中等偏上（70-85）。
- 不要给所有维度都设门槛，只挑真正相关的 2~4 个。

只输出 JSON，不要任何解释文字。"""


class OutcomeAgent:
    name = "outcome-agent"

    def __init__(self, llm: Optional[LLMClient] = None, search=None):
        self.llm = llm or get_llm()
        self.search = search or get_search()

    # ------------------------------------------------------------------
    # 一、联网探查
    # ------------------------------------------------------------------

    def _queries_for(self, category: str, subject: str, hints: List[str]) -> List[str]:
        qs = [t.format(subject=subject) for t in QUERY_TEMPLATES.get(category, [])]
        for h in hints:
            qs.append(f"{subject} {h}")
        return qs

    async def _gather(self, subject: str, category: str, hints: List[str],
                      per_query: int = 6, hooks=None):
        """跑该类的查询，收集带 URL 的材料。

        `hooks(kind, *args)` 是给作业队列用的观察口（`query` / `links` / `error`），
        让前端能实时看到"搜了什么、命中哪些链接"，而不是等几分钟一起出结果。
        """
        if not self.search.has_search():
            raise SearchUnavailable(
                "未配置搜索 API，无法联网探查。请改用导入模式："
                "由外部智能体调研后调用 import_items()。"
            )
        collected: List[SearchResult] = []
        seen: set[str] = set()
        errors: List[str] = []
        for q in self._queries_for(category, subject, hints):
            try:
                results = await self.search.search(q, limit=per_query)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{q}: {exc}")
                if hooks:
                    hooks("error", q, str(exc)[:120])
                continue
            fresh: List[SearchResult] = []
            for r in results:
                if r.url and r.url not in seen:
                    seen.add(r.url)
                    collected.append(r)
                    fresh.append(r)
            if hooks:
                hooks("query", q, len(results))
                if fresh:
                    hooks("links", fresh)
        if not collected:
            raise SearchUnavailable(f"「{category}」未检索到任何结果。" + "; ".join(errors[:3]))
        return collected

    def _material_text(self, results: List[SearchResult], limit: int = 40) -> str:
        lines = []
        for i, r in enumerate(results[:limit], 1):
            lines.append(f"[{i}] {r.title}\n    URL: {r.url}\n    摘要: {r.snippet[:400]}")
        return "\n".join(lines)

    async def _structure_category(
        self,
        subject: str,
        category: str,
        results: List[SearchResult],
        *,
        min_items: int,
        dims: List[Dict[str, Any]],
        audience: str,
    ) -> List[Dict[str, Any]]:
        dim_txt = "\n".join(f"- {d['id']}｜{d['name']}｜{d.get('desc','')}" for d in dims)
        material = self._material_text(results)
        user = f"""【学科】{subject}
【面向学段】{audience}
【本次要提取的类别】{CATEGORY_LABEL.get(category, category)}（category = "{category}"）

【本课程的能力维度】（requirements/weights 只能用这些 id）
{dim_txt}

【联网检索到的材料】
{material}

请从上述材料中提取**至少 {min_items} 条**真实存在的「{CATEGORY_LABEL.get(category, category)}」条目。
如果材料不足以支撑 {min_items} 条，就有多少给多少，但必须在 notes 里说明。

输出 JSON：
{{
  "items": [
    {{
      "id": "{category[:4]}1",
      "category": "{category}",
      "title": "条目名称",
      "desc": "一句话说明它是什么、考察/要求什么能力",
      "meta": "级别/颁发机构/学分/可立项/匹配度",
      "requirements": {{"维度id": 75}},
      "weights": {{"维度id": 1.4}},
      "source_urls": ["从材料里原样复制的URL"],
      "evidence": "材料中的哪句话支撑这个条目",
      "confidence": "high"
    }}
  ],
  "notes": "材料不足或其他需要说明的情况"
}}"""
        data = await self.llm.chat_json(
            [{"role": "system", "content": SYSTEM_STRUCT}, {"role": "user", "content": user}],
            temperature=0.25,
            max_tokens=6000,
        )
        items = data.get("items") if isinstance(data, dict) else data
        if not isinstance(items, list):
            return []
        allowed = {d["id"] for d in dims}
        out = []
        for i, it in enumerate(items):
            if not isinstance(it, dict) or not it.get("title"):
                continue
            urls = [u for u in (it.get("source_urls") or []) if isinstance(u, str) and u.startswith("http")]
            if not urls:
                # 没有来源的条目一律丢弃，防止编造
                logger.warning("丢弃无来源条目：%s", it.get("title"))
                continue
            meta_txt = _clean_meta(it.get("meta"))

            out.append(
                {
                    "id": it.get("id") or f"{category[:4]}{i + 1}",
                    "category": category,
                    "title": str(it["title"]).strip()[:120],
                    "desc": str(it.get("desc") or "").strip()[:300],
                    "meta": meta_txt[:80],
                    "requirements": {
                        k: int(v) for k, v in (it.get("requirements") or {}).items()
                        if k in allowed and isinstance(v, (int, float))
                    },
                    "weights": {
                        k: float(v) for k, v in (it.get("weights") or {}).items()
                        if k in allowed and isinstance(v, (int, float))
                    },
                    "source_urls": urls[:4],
                    "evidence": str(it.get("evidence") or "")[:300],
                    "confidence": it.get("confidence") if it.get("confidence") in ("high", "medium", "low") else "medium",
                }
            )
        return out

    async def research(
        self,
        subject: str,
        *,
        dims: List[Dict[str, Any]],
        hints: Optional[List[str]] = None,
        audience: str = "本科生",
        min_per_category: int = 4,
        categories: Optional[List[str]] = None,
        progress=None,
        hooks=None,
    ) -> Dict[str, Any]:
        """联网探查全部 5C 类别。"""
        hints = hints or []
        # 课程目标由老师自己定，联网探查也不必生成
        cats = [c for c in (categories or CATEGORIES) if c != "course"]
        all_items: List[Dict[str, Any]] = []
        notes: List[str] = []
        for cat in cats:
            if progress:
                progress(f"正在探查「{CATEGORY_LABEL.get(cat, cat)}」…")
            try:
                results = await self._gather(subject, cat, hints, hooks=hooks)
                items = await self._structure_category(
                    subject, cat, results, min_items=min_per_category,
                    dims=dims, audience=audience,
                )
                logger.info("「%s」探查到 %d 条", cat, len(items))
                all_items.extend(items)
                if len(items) < min_per_category:
                    notes.append(f"{CATEGORY_LABEL.get(cat, cat)}：仅得到 {len(items)} 条（低于下限 {min_per_category}）")
            except Exception as exc:  # noqa: BLE001
                logger.warning("「%s」探查失败：%s", cat, exc)
                notes.append(f"{CATEGORY_LABEL.get(cat, cat)}：探查失败（{exc}）")
        return {
            "course_name": subject,
            "items": all_items,
            "notes": "；".join(notes),
            "agent": self.name,
            "mode": "web-research",
        }

    # ------------------------------------------------------------------
    # 一·B、纯 LLM 模式（没有搜索 API 时的降级路径）
    # ------------------------------------------------------------------

    async def suggest(
        self,
        subject: str,
        *,
        dims: List[Dict[str, Any]],
        audience: str = "本科生",
        per_category: int = 3,
        hints: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """不联网，直接让模型凭领域知识给出候选 5C 目标。

        环境通常没有配 TAVILY/SERPER/BOCHA，联网探查会 503；
        这里退一步：模型知道这个学科对应哪些岗位、竞赛、证书、研究方向，
        只是拿不到带 URL 的实时证据（provenance 会标成 llm-only）。
        """
        hints = hints or []
        dim_txt = "\n".join(
            f"- {d['id']}｜{d['name']}｜{d.get('description', '')}" for d in dims
        )
        dim_ids = [d["id"] for d in dims]
        hint_txt = ("\n【补充要求】" + "；".join(hints)) if hints else ""
        all_items: List[Dict[str, Any]] = []
        notes: List[str] = []

        for cat in CATEGORIES:
            # 课程目标由老师自己定，不该由模型编；只生成赛/证/研/岗
            if cat == "course":
                continue
            label = CATEGORY_LABEL.get(cat, cat)
            user = f"""【学科】{subject}
【面向学段】{audience}
【本次要生成的类别】{label}（category = "{cat}"）

【本课程的能力维度】（requirements 的 key 只能用这些 id）
{dim_txt}
{hint_txt}

请凭你的领域知识，给出至少 {per_category} 条这门课真实能对应的「{label}」条目。
硬性要求：
1. 条目名称要具体（例如「数据库开发工程师（初级）」而不是「工程师」）
2. 不要编造不存在的证书或赛事
3. requirements 只从上面维度 id 里选 1~3 个，值取 50~85 的整数，表示达到它大致需要的水平

输出 JSON：
{{
  "items": [
    {{
      "id": "{cat[:4]}1",
      "category": "{cat}",
      "title": "条目名称",
      "desc": "一句话说明为什么这门课能支撑它",
      "requirements": {{"{dim_ids[0] if dim_ids else 'd1'}": 70}}
    }}
  ],
  "notes": "需要说明的情况（可为空）"
}}"""
            try:
                data = await self.llm.chat_json(
                    [{"role": "system", "content": SYSTEM_STRUCT}, {"role": "user", "content": user}],
                    temperature=0.4,
                    max_tokens=3000,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("「%s」生成失败：%s", cat, exc)
                notes.append(f"{label}：生成失败（{exc}）")
                continue

            items = data.get("items") if isinstance(data, dict) else data
            if not isinstance(items, list):
                notes.append(f"{label}：模型未返回有效数组")
                continue

            allowed = set(dim_ids)
            kept = 0
            for it in items:
                if not isinstance(it, dict) or not str(it.get("title") or "").strip():
                    continue
                req = {
                    k: int(v)
                    for k, v in (it.get("requirements") or {}).items()
                    if k in allowed and isinstance(v, (int, float))
                }
                if not req:
                    continue
                all_items.append({
                    "id": str(it.get("id") or f"{cat[:4]}{kept + 1}"),
                    "category": cat,
                    "title": str(it["title"]).strip(),
                    "desc": str(it.get("desc") or ""),
                    "meta": "",
                    "requirements": req,
                    "weights": {},
                    "source_urls": [],
                    "evidence": "由模型基于领域知识生成（未联网核验）",
                    "confidence": "low",
                })
                kept += 1
            if kept == 0:
                notes.append(f"{label}：没有可用条目")

        return {
            "course_name": subject,
            "items": all_items,
            "notes": "；".join([n for n in notes if n]),
            "agent": self.name,
            "mode": "llm-only",
        }

    # ------------------------------------------------------------------
    # 二、导入模式（外部智能体产出）
    # ------------------------------------------------------------------

    def import_items(
        self,
        subject: str,
        raw_items: List[Dict[str, Any]],
        *,
        allowed_dims: Optional[List[str]] = None,
        require_sources: bool = True,
    ) -> Dict[str, Any]:
        """导入外部智能体调研好的 5C 条目（不联网）。"""
        allowed = set(allowed_dims or [])
        items, dropped = [], []
        for it in raw_items or []:
            title = (it.get("title") or "").strip()
            cat = it.get("category")
            urls = [u for u in (it.get("source_urls") or []) if isinstance(u, str) and u.startswith("http")]
            if not title or cat not in CATEGORIES:
                dropped.append({"title": title, "reason": "缺少 title 或 category 非法"})
                continue
            if require_sources and not urls:
                dropped.append({"title": title, "reason": "缺少来源 URL"})
                continue
            reqs = {
                k: int(v) for k, v in (it.get("requirements") or {}).items()
                if isinstance(v, (int, float)) and (not allowed or k in allowed)
            }
            wts = {
                k: float(v) for k, v in (it.get("weights") or {}).items()
                if isinstance(v, (int, float)) and (not allowed or k in allowed)
            }
            items.append(
                {
                    "id": it.get("id") or title[:12],
                    "category": cat,
                    "title": title[:120],
                    "desc": (it.get("desc") or "").strip()[:300],
                    "meta": (it.get("meta") or "").strip()[:60],
                    "requirements": reqs,
                    "weights": wts,
                    "source_urls": urls[:4],
                    "evidence": (it.get("evidence") or "")[:300],
                    "confidence": it.get("confidence") if it.get("confidence") in ("high", "medium", "low") else "medium",
                    "research_date": it.get("research_date") or "",
                }
            )
        return {
            "course_name": subject,
            "items": items,
            "dropped": dropped,
            "notes": f"导入 {len(items)} 条，丢弃 {len(dropped)} 条",
            "agent": self.name,
            "mode": "import",
        }

    # ------------------------------------------------------------------
    # 三、能力映射（requirements / weights）
    # ------------------------------------------------------------------

    async def map_requirements(
        self,
        subject: str,
        items: List[Dict[str, Any]],
        dims: List[Dict[str, Any]],
        *,
        max_dim_score: Optional[Dict[str, int]] = None,
        batch: int = 10,
    ) -> List[Dict[str, Any]]:
        """为每条目标推断 requirements 与 weights，并做数学校验。"""
        dim_txt = "\n".join(
            f"- {d['id']}｜{d['name']}｜{d.get('desc','')}" for d in dims
        )
        allowed = {d["id"] for d in dims}
        out: List[Dict[str, Any]] = []

        for start in range(0, len(items), batch):
            chunk = items[start : start + batch]
            listing = "\n".join(
                f'{i + 1}. [{it["category"]}] {it["title"]}｜{it.get("desc","")}｜{it.get("meta","")}'
                for i, it in enumerate(chunk)
            )
            user = f"""【学科】{subject}

【能力维度】
{dim_txt}

【待映射的目标条目】
{listing}

请为上述每一个条目输出能力门槛与权重，顺序与上面完全一致。

输出 JSON：
{{
  "mapped": [
    {{"index": 1, "requirements": {{"维度id": 80}}, "weights": {{"维度id": 1.5}}}}
  ]
}}"""
            try:
                data = await self.llm.chat_json(
                    [{"role": "system", "content": SYSTEM_MAP}, {"role": "user", "content": user}],
                    temperature=0.2,
                )
                mapped = (data or {}).get("mapped") or []
            except Exception as exc:  # noqa: BLE001
                logger.warning("映射失败（批次 %d）：%s", start // batch + 1, exc)
                mapped = []

            by_index = {}
            for m in mapped:
                if isinstance(m, dict) and isinstance(m.get("index"), int):
                    by_index[m["index"]] = m

            for i, it in enumerate(chunk):
                m = by_index.get(i + 1) or {}
                reqs = {
                    k: int(v) for k, v in (m.get("requirements") or {}).items()
                    if k in allowed and isinstance(v, (int, float))
                }
                wts = {
                    k: float(v) for k, v in (m.get("weights") or {}).items()
                    if k in allowed and isinstance(v, (int, float))
                }
                merged = {**it, **self._sanitize(reqs, wts, max_dim_score)}
                out.append(merged)
        return out

    # ------------------------------------------------------------------

    @staticmethod
    def _sanitize(
        reqs: Dict[str, int],
        wts: Dict[str, float],
        max_dim_score: Optional[Dict[str, int]],
    ) -> Dict[str, Any]:
        """把模型给的门槛/权重夹到合理区间，并保证可达。"""
        clean_req: Dict[str, int] = {}
        for k, v in reqs.items():
            lo, hi = 40, 92
            if max_dim_score and k in max_dim_score:
                hi = min(hi, max(lo, int(max_dim_score[k])))
            clean_req[k] = max(lo, min(hi, int(v)))

        # 只保留与门槛相关的维度的权重；补全缺失的权重
        clean_w: Dict[str, float] = {}
        for k in set(clean_req) | set(wts):
            v = float(wts.get(k, 1.0))
            clean_w[k] = round(max(0.2, min(2.0, v)), 2)

        # 若模型只给了权重没给门槛，用权重最高的维度兜底一个门槛
        if not clean_req and clean_w:
            top = max(clean_w.items(), key=lambda kv: kv[1])[0]
            clean_req[top] = 65

        return {"requirements": clean_req, "weights": clean_w}

    # ------------------------------------------------------------------

    def validate_outcomes(
        self,
        outcomes: List[Dict[str, Any]],
        max_dim_score: Dict[str, int],
        dims: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """可解锁性校验：保证能力全满时**所有条目都能解锁**，否则报出死条目。"""
        dim_names = {d["id"]: d["name"] for d in dims}
        dead, unreachable = [], []
        for o in outcomes:
            reqs = o.get("requirements") or {}
            if not reqs:
                dead.append({"id": o.get("id"), "title": o.get("title"), "reason": "无门槛"})
                continue
            for dim, thr in reqs.items():
                cap = max_dim_score.get(dim, 100)
                if thr > cap:
                    unreachable.append(
                        {
                            "id": o.get("id"),
                            "title": o.get("title"),
                            "dim": dim,
                            "dim_name": dim_names.get(dim, dim),
                            "required": thr,
                            "max_reachable": cap,
                        }
                    )
        return {
            "ok": not dead and not unreachable,
            "dead_items": dead,
            "unreachable": unreachable,
        }
