"""蜂群编排引擎：三个角色共用的一套协作逻辑。

设计要点
--------
- **每个动作一条 SSE 流**：入场 / 追问 / 生成报告各自跑完即关流，不需要常驻长连接，
  刷新页面从 `SwarmEvent` 表回放即可。engine 只负责「产出事件」，不碰数据库。
- **结构化过程事件**，而不是让模型裸吐思维链：`thought / tool / handoff / debate`
  由编排器在真实动作发生时 emit，稳定、可审计、可回放。
- **真实联网 + 明确降级**：搜索不可用时不编数据，改为「仅平台学情」并置 `online=False`，
  报告与页面都要显示"本次未联网"。
- **学生学情是唯一内部真源**：能力分来自 `_course_progress`（逐题证据后验），
  5C 目标来自 `rank_outcomes`，engine 不自己算正确率或加权平均。
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.services import learning as engine
from app.services.class_policy import pack_for_policy, policy_for_student
from app.services.llm import get_llm
from app.services.packs import get_store
from app.services.search import get_search
from app.services.swarm.roles import (
    CATEGORY_LABELS,
    SHARED_RULES,
    seat_of,
    TEAMS,
)

logger = logging.getLogger(__name__)

Emit = Callable[[Dict[str, Any]], Awaitable[None]]

DISCLAIMER = (
    "本分数为「专家团评审分」，依据本次交流中可核对的证据独立评定，"
    "不计入、也不影响课程能力分与成绩；外部情报与学生个人学情已分开标注。"
)

#: 触发 Scout 补充检索的提问关键词
_SEARCH_HINTS = (
    "查一下", "查查", "搜", "最新", "今年", "近年", "招聘", "薪资", "待遇", "企业",
    "岗位要求", "技能要求", "趋势", "前景", "网上", "资料", "来源", "链接", "通知",
    "报名", "大纲", "考纲", "文献", "论文", "前沿", "官方", "真实情况",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


async def emit_event(
    emit: Emit, kind: str, agent: str, text: str,
    *, to: str = "", payload: Optional[Dict[str, Any]] = None,
) -> None:
    await emit({
        "type": kind,
        "agent": agent,
        "to": to,
        "text": text,
        "ts": _now(),
        "payload": payload or {},
    })


# ---------------------------------------------------------------------------
# 学生学情快照：会话创建时取一次，之后所有 agent 与报告都引用同一份
# ---------------------------------------------------------------------------


async def build_student_snapshot(db, user_id: int, course_id: str,
                                 category: str, student_name: str = "") -> Dict[str, Any]:
    """只在这里读一次学情，避免多个 agent 各算一套口径。"""
    from app.api.v1.submission import _course_progress

    pack = get_store().load(course_id)
    data = await _course_progress(db, user_id, course_id, pack, with_evidence=True)
    _, policy = await policy_for_student(db, user_id, course_id)
    live = engine.pack_live(pack_for_policy(pack, policy))
    items = engine.rank_outcomes(
        live, data["ability_raw"], category,
        task_scores=data["task_scores"], with_plan=True, evidence=data.get("_evidence"),
    )
    dim_names = {str(d.id): (d.name or str(d.id)) for d in pack.ability_dims}

    outcomes = []
    for i in items[:8]:
        miss = [
            f"{dim_names.get(m.get('dim'), m.get('dim'))} {m.get('actual')}→{m.get('required')}"
            for m in (i.get("missing") or [])
        ]
        outcomes.append({
            "title": i.get("title", ""),
            "meta": i.get("meta", ""),
            "matchScore": i.get("matchScore", 0),
            "unlocked": bool(i.get("unlocked")),
            "missing": miss[:4],
        })

    all_tasks = [(t.id, t.name) for lv in pack.levels for t in lv.tasks]
    abilities = [
        {"id": k, "name": dim_names.get(k, k), "score": int(v)}
        for k, v in sorted((data.get("ability_raw") or {}).items(), key=lambda x: -int(x[1]))
    ]
    return {
        "course_id": course_id,
        "course_name": pack.course.name if pack.course else course_id,
        "student_name": student_name,
        "category": category,
        "category_label": CATEGORY_LABELS.get(category, category),
        "abilities": abilities,
        "completed_tasks": len(data.get("completed_tasks") or []),
        "total_tasks": len(all_tasks),
        "outcomes": outcomes,
        "outcomes_total": len(items),
        "outcomes_unlocked": sum(1 for i in items if i.get("unlocked")),
    }


def snapshot_text(snap: Dict[str, Any]) -> str:
    """给 LLM 的学情白名单文本。只有这里出现的数字才允许被引用。"""
    lines = [
        f"【课程】{snap['course_name']}",
        f"【学生】{snap.get('student_name') or '同学'}",
        f"【闯关进度】已完成 {snap['completed_tasks']} / {snap['total_tasks']} 个任务",
        "【能力现状（0-100，平台逐题证据后验）】",
    ]
    lines += [f"- {a['name']}：{a['score']}" for a in snap["abilities"]] or ["- 暂无能力数据"]
    lines.append(
        f"【{snap['category_label']}类目标】共 {snap['outcomes_total']} 项，"
        f"已达成 {snap['outcomes_unlocked']} 项"
    )
    if snap["outcomes"]:
        for o in snap["outcomes"]:
            state = "已达成" if o["unlocked"] else f"匹配度 {o['matchScore']}%"
            lines.append(f"- {o['title']}｜{state}" + (f"｜还差：{'、'.join(o['missing'])}" if o["missing"] else ""))
    else:
        lines.append("- 本课程包尚未配置该分类目标（不要编造目标）")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# ① 入场：五个席位逐个就位 + Scout/Analyst 并行产出意见卡 + Lead 汇总
# ---------------------------------------------------------------------------


async def _search_one(query: str, limit: int = 5) -> List[Dict[str, str]]:
    try:
        rows = await get_search().search(query, limit=limit)
        return [r.to_dict() for r in rows[:limit]]
    except Exception as exc:  # noqa: BLE001 - 单个 query 失败不该拖垮入场
        logger.warning("蜂群检索失败 %s：%s", query, exc)
        return []


def _dedup_sources(rows: List[Dict[str, str]], limit: int = 12) -> List[Dict[str, str]]:
    seen = set()
    out = []
    for r in rows:
        url = (r.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        out.append({
            "title": (r.get("title") or "")[:120],
            "url": url,
            "snippet": (r.get("snippet") or "")[:300],
            "source": r.get("source") or "",
        })
        if len(out) >= limit:
            break
    return out


def _sources_text(sources: List[Dict[str, str]]) -> str:
    return "\n".join(
        f"[{i}] {s['title']} | {s['url']}\n    {s['snippet']}"
        for i, s in enumerate(sources, 1)
    ) or "（无）"


def _local_briefing(snap: Dict[str, Any], online: bool, reason: str) -> Dict[str, Any]:
    """无联网 / 无模型时的降级简报：只说平台里确实存在的事实。"""
    findings: List[Dict[str, Any]] = []
    if snap["abilities"]:
        top = snap["abilities"][0]
        low = snap["abilities"][-1]
        findings.append({
            "claim": f"平台学情：当前最高能力项「{top['name']}」{top['score']} 分，"
                     f"最低「{low['name']}」{low['score']} 分。",
            "source_nos": [], "urls": [], "origin": "platform", "confidence": "high",
        })
    findings.append({
        "claim": f"课程包中「{snap['category_label']}」类目标共 {snap['outcomes_total']} 项，"
                 f"已达成 {snap['outcomes_unlocked']} 项；闯关进度 "
                 f"{snap['completed_tasks']}/{snap['total_tasks']}。",
        "source_nos": [], "urls": [], "origin": "platform", "confidence": "high",
    })
    return {
        "online": online,
        "sources": [],
        "findings": findings,
        "summary": (
            "本次未取得可核对的外部公开情报，专家团将仅依据平台内真实学情与课程包 5C 目标交流；"
            "不会给出生效日期、薪资、就业统计等无法核实的数据。" + (f"（{reason}）" if reason else "")
        ),
        "degraded": True,
        "reason": reason,
        "generated_at": _now(),
    }


def meta_focus(meta: Optional[Dict[str, Any]]) -> str:
    """所有 agent 共享的「本次聚焦目标」段落。没有目标就不注入，保持通用问答。"""
    target = str((meta or {}).get("target") or "").strip()
    if not target:
        return ""
    return (
        f"【本次聚焦目标】{target}\n"
        "本次会诊的所有检索、提问、点评与评分都围绕这个具体目标展开；"
        "不得把行业公开情报说成该学生的个人情况，不得编造该目标的官方数据、通过率或薪资。\n"
    )


async def _elite_block(category: str) -> str:
    """取同 category 精英档案的注入段（DGM 第二件）。

    独立 AsyncSessionLocal 查库，不改 run_boot 签名；档案为空返回空串，
    查询异常静默跳过（零风险回退），绝不拖垮入场流程。
    """
    from app.core.database import AsyncSessionLocal
    from app.services.swarm.elite import elite_context

    try:
        async with AsyncSessionLocal() as db:
            return await elite_context(db, category)
    except Exception as exc:  # noqa: BLE001 - 注入失败不能影响会诊本身
        logger.warning("精英档案注入失败，已跳过：%s", exc)
        return ""


# ---------------------------------------------------------------------------
# 子智能体：学情分析师（只读平台数据，不联网）+ 给 Lead 的压缩意见卡
# ---------------------------------------------------------------------------


def _local_analysis(snap: Dict[str, Any], question: str = "") -> Dict[str, Any]:
    """模型不可用时的降级意见卡：只用快照里存在的能力分、进度与目标名。"""
    ab = snap["abilities"] or []
    top = ab[0] if ab else {"name": "暂无能力数据", "score": 0}
    low = ab[-1] if ab else {"name": "暂无能力数据", "score": 0}
    nxt = next((o["title"] for o in snap["outcomes"] if not o["unlocked"]), "")
    steps: List[str] = []
    if nxt:
        steps.append(f"优先推进课程包里真实存在的目标「{nxt}」")
    if snap["completed_tasks"] < snap["total_tasks"]:
        steps.append(f"继续完成未通关任务（当前 {snap['completed_tasks']}/{snap['total_tasks']}）")
    return {
        "summary": (
            f"平台口径：闯关 {snap['completed_tasks']}/{snap['total_tasks']}，"
            f"最强「{top['name']}」{top['score']} 分、最弱「{low['name']}」{low['score']} 分。"
            + (f"本轮问题：{question[:24]}。" if question else "")
        ),
        "strengths": [f"{top['name']} {top['score']} 分"] if ab else [],
        "gaps": [f"{low['name']} {low['score']} 分"] if ab else [],
        "next_steps": steps[:2],
        "origin": "platform",
        "degraded": True,
    }


async def _run_analyst(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                       question: str = "", focus: str = "") -> Dict[str, Any]:
    """学情分析师产出紧凑意见卡，供 Lead 汇总；绝不联网、绝不碰外部数字。"""
    analyst = seat_of(category, "analyst")
    await emit_event(
        emit, "thought", "analyst",
        "针对本轮问题核对平台学情与任务进度…" if question else "读取平台学情，整理差距与下一步…",
        payload={"phase": "analyze", "question": question[:60]},
    )
    if not get_llm().available:
        a = _local_analysis(snapshot, question)
        await emit_event(emit, "opinion", "analyst", a["summary"], to="host",
                         payload={"kind": "analysis", "analysis": a, "degraded": True})
        return a

    sys = (
        analyst["system"] + "\n" + SHARED_RULES + "\n" + focus + "\n"
        "输出严格 JSON：{\"summary\":\"2 句以内\", \"strengths\":[\"…\"], "
        "\"gaps\":[\"…\"], \"next_steps\":[\"…\"]}\n"
        "硬性要求：strengths / gaps / next_steps 各最多 2 条；"
        "只能引用【学生学情快照】里真实出现的能力分、进度、目标名与关卡；"
        "next_steps 必须指向课程包里真实存在的目标或任务，不许编造机构、薪资、时间与就业数据；"
        "summary 里明确这是平台学情口径，不是行业情报。"
    )
    user = (
        f"【学生学情快照（平台内部真源）】\n{snapshot_text(snapshot)}\n\n"
        f"【本轮问题】{question or '（入场阶段，无具体问题）'}\n"
    )
    try:
        raw = await get_llm().chat_json(
            [{"role": "system", "content": sys}, {"role": "user", "content": user}],
            temperature=0.2, max_tokens=900,
        )
        if not isinstance(raw, dict):
            raise ValueError("学情意见卡不是 JSON 对象")

        def _lst(key: str) -> List[str]:
            v = raw.get(key) or []
            return [str(x)[:120] for x in v if str(x).strip()][:2] if isinstance(v, list) else []

        fallback = _local_analysis(snapshot, question)
        a = {
            "summary": str(raw.get("summary") or fallback["summary"])[:400],
            "strengths": _lst("strengths"),
            "gaps": _lst("gaps"),
            "next_steps": _lst("next_steps"),
            "origin": "platform",
            "degraded": False,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("学情分析师失败，降级：%s", exc)
        a = _local_analysis(snapshot, question)
        await emit_event(emit, "thought", "analyst", "模型不可用，意见卡改用平台数据的固定规则。",
                         payload={"level": "warn"})
    await emit_event(emit, "opinion", "analyst", a["summary"], to="host",
                     payload={"kind": "analysis", "analysis": a, "degraded": a["degraded"]})
    return a


def _analysis_text(a: Dict[str, Any]) -> str:
    lines = [f"结论：{a.get('summary') or '（无）'}"]
    for title, key in (("优势", "strengths"), ("差距", "gaps"), ("下一步", "next_steps")):
        vals = a.get(key) or []
        if vals:
            lines.append(f"{title}：" + "；".join(str(v) for v in vals[:2]))
    if a.get("degraded"):
        lines.append("（本卡为降级口径，未做语义判断）")
    return "\n".join(lines)


def _compact_snapshot(snap: Dict[str, Any]) -> str:
    """Lead 只看压缩上下文，不再吞整份快照 + 简报 + 全部历史。"""
    ab = "、".join(f"{a['name']} {a['score']}" for a in snap["abilities"][:6]) or "暂无能力数据"
    goals = "、".join(o["title"] for o in snap["outcomes"][:4]) or "本课程包尚未配置该分类目标"
    return (
        f"进度 {snap['completed_tasks']}/{snap['total_tasks']}；能力（平台口径）：{ab}；"
        f"该分类目标：{goals}；已达成 {snap['outcomes_unlocked']}/{snap['outcomes_total']} 项。"
    )


def _compact_briefing(briefing: Dict[str, Any]) -> str:
    lines = [str(briefing.get("summary") or "（无入场简报）")[:220]]
    for f in (briefing.get("findings") or [])[:3]:
        nos = f.get("source_nos") or []
        lines.append(f"- {str(f.get('claim') or '')[:120]}" + (f"［来源 {nos}］" if nos else "［平台］"))
    lines.append("外部状态：" + ("已联网，带可核对来源" if briefing.get("online") else "本次未联网"))
    return "\n".join(lines)


async def run_boot(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                   offline: bool = False, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    team = TEAMS[category]
    target = str((meta or {}).get("target") or "").strip()
    focus = meta_focus(meta)
    await emit_event(emit, "stage", "system", "专家团正在入场，开始读取背景资料",
                     payload={"pct": 4, "step": "assemble", "target": target})

    for idx, seat in enumerate(team["seats"]):
        await emit_event(emit, "thought", seat["key"], seat["opening"],
                         payload={"seat": seat["name"], "phase": "entrance", "index": idx + 1})
        await asyncio.sleep(0.18)
        await emit_event(emit, "stage", "system", f"{seat['name']} 已就位",
                         payload={"pct": 8 + idx * 5, "step": "assemble"})

    # 指定具体目标后，检索式换成「该目标」的任职资格/考点；否则仍按课程做通用探查
    templates = team["target_queries"] if (target and team.get("target_queries")) else team["queries"]
    queries = [
        tpl.format(course=snapshot["course_name"], target=target or snapshot["course_name"])
        for tpl in templates
    ]
    if target:
        await emit_event(emit, "thought", "scout",
                         f"本次锁定目标「{target}」，检索式已改为该目标的公开要求与常见考点。",
                         payload={"phase": "focus", "target": target})
    sources: List[Dict[str, str]] = []
    reason = ""

    if offline or not get_search().has_search():
        reason = "当前部署未配置可用的联网检索服务"
        await emit_event(emit, "thought", "scout", f"{reason}，转为仅使用平台真实学情。",
                         payload={"level": "warn", "phase": "search"})
    else:
        for q in queries:
            await emit_event(emit, "tool", "scout", f"计划检索：{q}",
                             payload={"query": q, "phase": "planned"})
        # 并发检索，避免三次串行把入场拖到两分钟
        batches = await asyncio.gather(*[_search_one(q) for q in queries])
        for q, rows in zip(queries, batches):
            links = _dedup_sources(rows, limit=5)
            sources.extend(links)
            await emit_event(
                emit, "tool", "scout",
                f"命中 {len(links)} 条公开来源" if links else f"未命中：{q}",
                payload={"query": q, "links": links, "ok": bool(links), "phase": "done"},
            )
        sources = _dedup_sources(sources, limit=12)
        if not sources:
            reason = "联网检索未返回可核对的公开来源"

    await emit_event(emit, "stage", "system", "整理背景简报",
                     payload={"pct": 74, "step": "briefing"})

    # Lead 并行分派：情报简报（scout）与学情意见卡（analyst）同时跑，
    # 不拉长入场时间，入场期就有两个子智能体的真实产出。
    await emit_event(emit, "delegate", "host",
                     "情报官整理公开来源的同时，学情分析师拆平台数据，两份意见卡一起交回。",
                     to="scout", payload={"phase": "briefing", "parallel": ["scout", "analyst"]})
    briefing, analysis, elite = await asyncio.gather(
        _make_briefing(emit, snapshot=snapshot, category=category,
                       sources=sources, offline_reason=reason, focus=focus),
        _run_analyst(emit, snapshot=snapshot, category=category, focus=focus),
        _elite_block(category),
    )
    briefing["analysis"] = analysis
    briefing["elite"] = elite
    await emit_event(emit, "merge", "host",
                     "已汇总公开情报与平台学情两张意见卡，入场完成。",
                     payload={"phase": "ready", "cards": 2})

    await emit_event(emit, "handoff", "scout",
                     f"已把 {len(briefing.get('sources') or [])} 条公开来源与平台学情交给总览官。",
                     to="host", payload={"count": len(briefing.get("sources") or [])})
    await emit_event(emit, "thought", "host",
                     (f"背景简报已收到，本次聚焦「{target}」。" if target else "背景简报已收到。")
                     + "我会把外部情报与学生真实能力分分开讲，你想从哪一块开始？",
                     payload={"phase": "ready"})
    await emit_event(emit, "thought", "judge", "已建立证据链记录，交流全程我会旁听。",
                     payload={"phase": "ready"})
    await emit_event(emit, "stage", "system", "专家团已就位",
                     payload={"pct": 100, "step": "ready"})

    return briefing


async def _make_briefing(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                         sources: List[Dict[str, str]], offline_reason: str,
                         focus: str = "") -> Dict[str, Any]:
    if not sources:
        b = _local_briefing(snapshot, False, offline_reason)
        await emit_event(emit, "thought", "scout", b["summary"], payload={"level": "warn"})
        return b
    if not get_llm().available:
        b = _local_briefing(snapshot, True, "模型服务不可用，未对检索结果做归纳")
        b["sources"] = sources
        await emit_event(emit, "tool", "scout", "已保留原始来源链接，但不做模型归纳。",
                         payload={"links": sources, "phase": "raw"})
        return b

    sys = (
        "你是专家团的情报探查官，负责把联网检索结果压成一份简短背景简报。\n"
        + SHARED_RULES + "\n"
        "输出严格为 JSON：{\"summary\": \"2-3 句\", "
        "\"findings\": [{\"claim\": \"一句可核对的事实\", \"source_nos\": [1,2], "
        "\"confidence\": \"high|medium|low\"}]}\n"
        "findings 最多 4 条；source_nos 只能引用下面列出的编号，不得杜撰链接或数字；"
        "检索结果里没有的数字一律不要写。"
    )
    if focus:
        sys += "\n" + focus
    user = (
        (focus + "\n" if focus else "")
        + f"【分类侧重】{TEAMS[category]['focus']}\n\n"
        f"【学生学情快照（平台内部真源）】\n{snapshot_text(snapshot)}\n\n"
        f"【联网检索结果（外部公开情报，编号引用）】\n{_sources_text(sources)}\n\n"
        "请区分「行业公开情报」与「该学生个人学情」，不要把行业数据写成学生的情况。"
    )
    try:
        raw = await get_llm().chat_json(
            [{"role": "system", "content": sys}, {"role": "user", "content": user}],
            temperature=0.2, max_tokens=2400,
        )
        findings = []
        raw_findings = (raw.get("findings") or []) if isinstance(raw, dict) else []
        for f in raw_findings[:4]:
            nos = [int(n) for n in (f.get("source_nos") or []) if isinstance(n, (int, float, str)) and str(n).isdigit()]
            urls = [sources[n - 1]["url"] for n in nos if 1 <= n <= len(sources)]
            claim = str(f.get("claim") or "").strip()
            if not claim:
                continue
            findings.append({
                "claim": claim[:300], "source_nos": nos, "urls": urls,
                "origin": "web" if urls else "platform",
                "confidence": str(f.get("confidence") or "medium"),
            })
        if not findings:
            raise ValueError("模型未给出可用结论")
        b = {
            "online": True, "sources": sources, "findings": findings,
            "summary": str(raw.get("summary") or "")[:600] or "已完成公开情报归纳。",
            "degraded": False, "reason": "", "generated_at": _now(),
        }
        await emit_event(emit, "thought", "scout",
                         f"归纳出 {len(findings)} 条可核对结论：{findings[0]['claim']}",
                         payload={"phase": "briefing"})
        return b
    except Exception as exc:  # noqa: BLE001
        logger.warning("背景简报归纳失败，降级：%s", exc)
        b = _local_briefing(snapshot, True, "模型归纳失败，已保留原始来源")
        b["sources"] = sources
        return b


# ---------------------------------------------------------------------------
# ② 交流：Host 主聊，按需 handoff Scout，Judge 全程旁听
# ---------------------------------------------------------------------------


def _need_search(question: str) -> bool:
    return any(k in question for k in _SEARCH_HINTS)


#: 意图判定的模型调用超时（秒）；超时视为模型不可用路径，回退白名单口径
_INTENT_GATE_TIMEOUT = 8.0


async def _intent_gate(question: str, briefing: Dict[str, Any],
                       history: List[Dict[str, str]]) -> tuple[bool, str]:
    """追问联网判定的模型兜底：白名单未命中时，结合简报与近期上下文判定意图。

    返回 (need_search, rewritten_query)；永不抛出——模型不可用、8s 超时或
    输出不可解析一律回退关键词白名单口径 (need_search, "")，不阻塞追问。
    """
    fallback = _need_search(question)
    if not get_llm().available:
        return fallback, ""
    recent = "\n".join(
        f"- {'学生' if h.get('role') == 'user' else '专家团'}：{str(h.get('content') or '')[:120]}"
        for h in history[-3:]
    ) or "（无）"
    sys = (
        "你是专家团的联网意图判定器。结合入场简报与最近对话，判断学生的最新问题"
        "是否需要检索「简报未覆盖的新外部公开信息」（如最新招聘、薪资、政策、前沿动态）。\n"
        "问题里的「这个岗位/该方向」等口语指代必须结合上下文还原成完整实体。\n"
        "只输出严格 JSON：{\"need_search\": true|false, \"query\": \"中文检索式\"}\n"
        "要求：need_search=false 时 query 给空字符串；"
        "query 需含完整实体（课程名、岗位/目标名），不得出现「这个」「那」等指代词。"
    )
    user = (
        f"【入场简报摘要】\n{_compact_briefing(briefing)}\n\n"
        f"【最近对话】\n{recent}\n\n"
        f"【最新问题】{question[:200]}"
    )
    try:
        raw = await asyncio.wait_for(
            get_llm().chat_json(
                [{"role": "system", "content": sys}, {"role": "user", "content": user}],
                temperature=0.2, max_tokens=200, retries=0,
            ),
            timeout=_INTENT_GATE_TIMEOUT,
        )
        if not isinstance(raw, dict) or "need_search" not in raw:
            raise ValueError("意图判定输出形状不符")
        if not bool(raw.get("need_search")):
            return False, ""
        query = str(raw.get("query") or "").strip()
        return True, (query[:80] if query else "")
    except Exception as exc:  # noqa: BLE001 - 判定失败保守回退，不阻塞追问
        logger.warning("追问意图判定失败，回退关键词白名单：%s", exc)
        return fallback, ""


def briefing_text(briefing: Dict[str, Any]) -> str:
    lines = [f"摘要：{briefing.get('summary') or '（无）'}"]
    for i, f in enumerate(briefing.get("findings") or [], 1):
        tag = "外部公开情报" if f.get("origin") == "web" else "平台内部学情"
        lines.append(f"{i}. [{tag}/{f.get('confidence', 'medium')}] {f.get('claim')}")
        if f.get("urls"):
            lines.append("   来源：" + "、".join(f["urls"][:3]))
    lines.append(f"联网状态：{'已联网' if briefing.get('online') else '本次未联网'}")
    return "\n".join(lines)


def _fallback_answer(snapshot: Dict[str, Any], briefing: Dict[str, Any],
                     question: str) -> str:
    ab = snapshot["abilities"]
    strongest = f"{ab[0]['name']}（{ab[0]['score']} 分）" if ab else "暂无能力数据"
    weakest = f"{ab[-1]['name']}（{ab[-1]['score']} 分）" if ab else "暂无能力数据"
    lines = [
        f"关于「{question[:60]}」，先给你一份基于**平台真实学情**的回答（模型服务暂时不可用，未做自由发挥）：",
        "",
        f"- 你当前最强的是 {strongest}，最需要补的是 {weakest}。",
        f"- 闯关进度 {snapshot['completed_tasks']}/{snapshot['total_tasks']}，"
        f"「{snapshot['category_label']}」类目标已达成 {snapshot['outcomes_unlocked']}/{snapshot['outcomes_total']} 项。",
    ]
    if snapshot["outcomes"]:
        nxt = next((o for o in snapshot["outcomes"] if not o["unlocked"]), None)
        if nxt:
            lines.append(f"- 最接近的目标是「{nxt['title']}」（匹配度 {nxt['matchScore']}%）"
                         + (f"，还差：{'、'.join(nxt['missing'])}" if nxt["missing"] else ""))
    lines += [
        "",
        f"外部情报状态：{'本次已联网并带回可核对来源' if briefing.get('online') else '本次未联网，不涉及外部数据'}。"
        "我不会用行业数据来推断你个人的就业或录取结果。",
        "",
        "想继续的话，可以直接问某个目标具体差在哪几关，或让我把外部公开要求和你的能力分逐条对齐。",
    ]
    return "\n".join(lines)



async def run_message(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                      briefing: Dict[str, Any], history: List[Dict[str, str]],
                      question: str, meta: Optional[Dict[str, Any]] = None) -> str:
    """Lead 分派 → 子智能体并行产出意见卡 → Lead 汇总作答。

    与旧版的区别：host 不再吞下整份快照 + 简报 + 历史独自写长回答；
    scout（按需联网）与 analyst（只读平台学情）用 asyncio.gather 同时跑，
    各自 emit opinion 意见卡，Lead 只基于压缩上下文 + 意见卡汇总回答。
    """
    team = TEAMS[category]
    host = seat_of(category, "host")
    scout = seat_of(category, "scout")
    analyst = seat_of(category, "analyst")
    judge = seat_of(category, "judge")
    focus = meta_focus(meta)
    target = str((meta or {}).get("target") or "").strip()

    await emit_event(emit, "thought", "host",
                     "收到问题，拆成「外部情报」与「平台学情」两条并行任务。",
                     payload={"phase": "triage"})

    # R2：本轮补检索是否「尝试过但未命中新来源」；scout_task 内回填，sys 构造前已就绪
    search_missed: List[bool] = []

    async def scout_task() -> tuple[str, str]:
        """返回（补充检索原文，给 Lead 的紧凑意见卡）。不联网也要交卡。"""
        reuse_card = (f"【{scout['name']} 意见卡｜行业口径】\n沿用入场简报，不重复联网：\n"
                      + _compact_briefing(briefing))

        async def _reuse(thought: str = "") -> tuple[str, str]:
            if thought:
                await emit_event(emit, "thought", "scout", thought,
                                 payload={"level": "info"})
            await emit_event(emit, "opinion", "scout",
                             "沿用入场简报的可核对结论，已交回主理人（行业口径）。",
                             to="host", payload={"kind": "web-reuse", "reused": True})
            return "", reuse_card

        if not (briefing.get("online") and get_search().has_search()):
            return await _reuse()

        fallback_query = f"{snapshot['course_name']} {team['focus']} {question[:28]}"
        if _need_search(question):
            # 快速通道：白名单命中（高置信）直接联网，不调模型，检索式仍用现拼接
            q = fallback_query
        else:
            need, rewritten = await _intent_gate(question, briefing, history)
            if not need:
                return await _reuse("模型判定本轮无需补充检索，沿用入场简报。")
            # 检索式优先级：模型改写式优先于现拼接（解决口语指代污染检索式）
            q = rewritten or fallback_query
        await emit_event(emit, "tool", "scout", f"补充检索：{q}",
                         payload={"query": q, "phase": "planned"})
        links = _dedup_sources(await _search_one(q, limit=4), limit=4)
        await emit_event(emit, "tool", "scout",
                         f"带回 {len(links)} 条来源" if links else "这次没有拿到新来源",
                         payload={"query": q, "links": links, "ok": bool(links), "phase": "done"})
        if not links:
            search_missed.append(True)
            card = (f"【{scout['name']} 意见卡｜行业口径】\n本轮补充检索未拿到新来源，"
                    "沿用入场简报，不引入外部数字。")
            return "", card
        extra = "【本轮补充检索（仅可引用以下来源）】\n" + _sources_text(links)
        await emit_event(emit, "opinion", "scout",
                         f"补充 {len(links)} 条公开来源，已交回主理人（行业口径，非学生情况）。",
                         to="host", payload={"kind": "web", "count": len(links), "links": links})
        card = (f"【{scout['name']} 意见卡｜行业口径】\n本轮带回 {len(links)} 条可核对来源，"
                "它们属于行业公开情报，不是该学生的个人情况。")
        return extra, card

    async def analyst_task() -> Dict[str, Any]:
        return await _run_analyst(emit, snapshot=snapshot, category=category,
                                 question=question, focus=focus)

    await emit_event(emit, "delegate", "host",
                     f"并行分派：{scout['name']} 核查外部情报、{analyst['name']} 拆平台学情。",
                     to="scout",
                     payload={"phase": "delegate", "parallel": ["scout", "analyst"],
                              "question": question[:60]})
    (extra, scout_card), analysis = await asyncio.gather(scout_task(), analyst_task())

    cards = [
        f"【{analyst['name']} 意见卡｜平台学情口径】\n{_analysis_text(analysis)}",
        scout_card,
    ]
    if extra:
        cards.append(extra)
    await emit_event(emit, "merge", "host",
                     "两张子智能体意见卡已到齐，开始汇总取舍。",
                     payload={"phase": "merge", "cards": 2})

    # 评审官的旁听存疑：两类口径不能混成一个结论
    if briefing.get("findings") and snapshot["abilities"]:
        low = snapshot["abilities"][-1]
        await emit_event(emit, "debate", "judge",
                         f"记录一处需要区分：外部要求属于行业口径，而学生「{low['name']}」当前是 "
                         f"{low['score']} 分（平台口径）。回答里请分开讲，别混成一个结论。",
                         to="host", payload={"kind": "evidence-boundary"})

    await emit_event(emit, "thought", "host", "正在把两张意见卡汇总成一段可执行的回答。",
                     payload={"phase": "compose"})

    sys = (
        host["system"] + "\n" + SHARED_RULES + "\n"
        "回答用简体中文 Markdown，长度由内容决定：表达清楚即可，一句话能说清就一句话，"
        "需要展开时用小标题（###）、Markdown 表格与分点充分组织，不设字数上限；"
        "杜绝空话、套话与对问题原文的复述，每一段都要给出新信息或新判断；"
        "先回应问题本身，再给可执行的下一步（只能指向意见卡里真实存在的目标与任务）；"
        "外部行业情报与平台学情必须分开表述，分歧要讲清楚，不要抹平。"
        "引用外部资料时，行内以 [n] 标注（n 为背景简报来源序号），不要使用全角括号或『来源』字样包裹。"
        + ("\n" + focus if focus else "")
    )
    elite = str((briefing or {}).get("elite") or "").strip()
    if elite:
        # 入场时取出的同 category 高分策略摘录，拼在主理人 system prompt 末尾；
        # 空档案时为空串不拼，摘录自带防编造硬约束
        sys += "\n" + elite
    if search_missed:
        # R2：补检索降级明说，消除「到底联没联网」的困惑
        sys += ("\n补充约束：明确告诉学生：本轮已尝试联网补充检索但未命中新来源，"
                "以下判断基于入场探查资料。")
    ctx = (
        f"【压缩上下文｜平台口径】\n{_compact_snapshot(snapshot)}\n\n"
        f"【入场简报摘要｜外部口径】\n{_compact_briefing(briefing)}\n\n"
        + "\n\n".join(cards) + "\n"
    )
    messages: List[Dict[str, str]] = [{"role": "system", "content": sys + "\n\n" + ctx}]
    for h in history[-6:]:
        messages.append({"role": h.get("role") or "user", "content": h.get("content") or ""})
    messages.append({"role": "user", "content": question})

    full: List[str] = []
    if get_llm().available:
        try:
            async for chunk in get_llm().chat_stream(messages, temperature=0.55, max_tokens=2600):
                full.append(chunk)
                await emit({"type": "message_delta", "agent": "host", "to": "",
                            "text": chunk, "ts": _now(), "payload": {}})
        except Exception as exc:  # noqa: BLE001 - 流已开，降级补齐而不是抛 500
            logger.warning("蜂群主聊流式失败：%s", exc)
            full = []
    if not full:
        text = _fallback_answer(snapshot, briefing, question)
        for part in [text[i:i + 60] for i in range(0, len(text), 60)]:
            await emit({"type": "message_delta", "agent": "host", "to": "",
                        "text": part, "ts": _now(), "payload": {}})
        full = [text]
        await emit_event(emit, "thought", "host", "模型不可用，本轮回答仅使用平台真实学情。",
                         payload={"level": "warn"})

    answer = "".join(full)
    await emit_event(emit, "message", "host", answer,
                     payload={"role": "assistant", "degraded": not get_llm().available})
    await emit_event(emit, "thought", "judge",
                     f"已存证第 {sum(1 for h in history if h.get('role') == 'user') + 1} 轮问答："
                     f"学生关注「{question[:24]}」，本轮汇总 {len(cards)} 份子智能体意见卡。",
                     payload={"phase": "record", "cards": len(cards)})

    return answer


# ---------------------------------------------------------------------------
# ③ 评审：Judge 汇总证据链，按量规逐项打分（分数由后端重算）
# ---------------------------------------------------------------------------


def _history_text(history: List[Dict[str, str]]) -> str:
    if not history:
        return "（本次会话没有问答记录）"
    out = []
    for h in history[-16:]:
        who = "学生" if h.get("role") == "user" else "专家团总览官"
        out.append(f"- {who}：{str(h.get('content') or '')[:400]}")
    return "\n".join(out)


def _local_report(snapshot: Dict[str, Any], briefing: Dict[str, Any],
                  history: List[Dict[str, str]]) -> Dict[str, Any]:
    scores = [a["score"] for a in snapshot["abilities"]] or [0]
    avg = sum(scores) / len(scores)
    rounds = sum(1 for h in history if h.get("role") == "user")
    rubric = [
        {"key": "ability", "label": "能力准备度", "max": 25,
         "score": int(round(avg * 0.25)), "reason": "按平台能力分均值折算（降级口径）",
         "evidence": f"能力分均值 {avg:.1f}（{snapshot['course_name']} 逐题证据后验）"},
        {"key": "clarity", "label": "认知清晰度", "max": 25,
         "score": min(25, 6 + rounds * 4),
         "reason": f"本次共 {rounds} 轮有效提问（降级口径）", "evidence": f"问答记录 {rounds} 轮"},
        {"key": "evidence", "label": "证据与溯源", "max": 25,
         "score": 15 if briefing.get("online") else 8,
         "reason": "依据入场简报的联网与溯源状态（降级口径）",
         "evidence": f"外部来源 {len(briefing.get('sources') or [])} 条"},
        {"key": "action", "label": "行动可行性", "max": 25,
         "score": 12 if snapshot["outcomes"] else 5,
         "reason": "依据课程包中是否存在可指向的真实目标（降级口径）",
         "evidence": f"可用目标 {snapshot['outcomes_total']} 项"},
    ]
    return {
        "score": sum(int(r["score"]) for r in rubric),
        "rubric": rubric,
        "summary": "模型服务不可用，本报告由平台可核对数据按固定规则生成，不含主观推断。",
        "strengths": [f"当前最高能力项：{snapshot['abilities'][0]['name']}"] if snapshot["abilities"] else [],
        "gaps": [f"当前最低能力项：{snapshot['abilities'][-1]['name']}"] if snapshot["abilities"] else [],
        "actions": ["回到闯关补齐清单，把缺口能力对应的关卡做完再回来复评"],
        "evidence": [
            {"kind": "platform", "text": f"能力分均值 {avg:.1f}"},
            {"kind": "platform", "text": f"本分类目标 {snapshot['outcomes_unlocked']}/{snapshot['outcomes_total']} 已达成"},
            {"kind": "session", "text": f"本次会话 {rounds} 轮问答"},
        ],
        "confidence": "low",
        "degraded": True,
        "disclaimer": DISCLAIMER,
    }


async def run_report(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                     briefing: Dict[str, Any], history: List[Dict[str, str]],
                     interview: Optional[Dict[str, Any]] = None,
                     meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    judge = seat_of(category, "judge")
    team = TEAMS[category]
    is_iv = bool(interview and interview.get("transcript"))
    label = team["interview"]["label"] if is_iv else "会诊"
    rubric_def = team["interview"]["rubric"] if is_iv else team["rubric"]
    transcript: List[Dict[str, Any]] = (interview or {}).get("transcript") or []

    await emit_event(emit, "stage", "judge", f"汇总{label}证据链与学生学情快照",
                     payload={"pct": 15, "step": "collect",
                              "mode": "interview" if is_iv else "chat"})
    await emit_event(emit, "thought", "judge",
                     f"证据链：外部来源 {len(briefing.get('sources') or [])} 条、"
                     + (f"{label}逐题作答 {len(transcript)} 题、"
                        if is_iv else f"问答 {sum(1 for h in history if h.get('role') == 'user')} 轮、")
                     + f"能力维度 {len(snapshot['abilities'])} 项。",
                     payload={"phase": "collect"})

    rubric_desc = "\n".join(
        f"- {r['key']}｜{r['label']}｜满分 {r['max']}｜{r['desc']}" for r in rubric_def
    )
    await emit_event(emit, "thought", "judge", "按四项量规逐项比对证据，每项都要能指出依据。",
                     payload={"phase": "score"})

    report: Dict[str, Any]
    if not get_llm().available:
        report = (_local_interview_report(snapshot, briefing, interview, rubric_def)
                  if is_iv else _local_report(snapshot, briefing, history))
        await emit_event(emit, "thought", "judge", "模型不可用，改用平台可核对数据的固定规则评分。",
                         payload={"level": "warn"})
    else:
        extra_rule = (
            "面试模式：rubric 的 evidence 必须引用「第N题」的逐题得分或学生原话，"
            "或【学生学情快照】里出现的能力分数字；不许用行业情报推断学生水平。"
            if is_iv else
            "每一项 evidence 必须引用下面材料里真实出现的数字、目标名或来源编号，不许编造。"
        )
        sys = (
            judge["system"] + "\n" + SHARED_RULES + "\n"
            + (meta_focus(meta) + "\n" if meta_focus(meta) else "")
            + "请输出严格 JSON：{\"rubric\":[{\"key\":\"...\",\"score\":0,\"reason\":\"...\","
              "\"evidence\":\"...\"}], \"summary\":\"3-4 句总评\", \"strengths\":[\"...\"], "
              "\"gaps\":[\"...\"], \"actions\":[\"...\"], \"confidence\":\"high|medium|low\"}\n"
              "硬性要求：rubric 必须覆盖全部四个 key；score 在 0~该项满分之间；"
            + extra_rule
            + " strengths / gaps / actions 各 2~3 条，actions 只能指向课程包里真实存在的目标或关卡。"
        )
        user = (
            f"【评分量规】\n{rubric_desc}\n\n"
            f"【学生学情快照（平台内部真源）】\n{snapshot_text(snapshot)}\n\n"
            f"【入场背景简报（外部公开情报）】\n{briefing_text(briefing)}\n\n"
            f"【全程问答】\n{_history_text(history)}\n"
            + ((f"\n【{label}逐题作答】\n{_transcript_text(transcript)}\n") if is_iv else "")
        )
        try:
            raw = await get_llm().chat_json(
                [{"role": "system", "content": sys}, {"role": "user", "content": user}],
                temperature=0.2, max_tokens=3000,
            )
            if not isinstance(raw, dict):
                raise ValueError("报告不是 JSON 对象")
            report = _normalize_report(raw, snapshot, briefing, history, rubric_def,
                                       interview=interview)
        except Exception as exc:  # noqa: BLE001
            logger.warning("评审报告生成失败，降级：%s", exc)
            report = (_local_interview_report(snapshot, briefing, interview, rubric_def)
                      if is_iv else _local_report(snapshot, briefing, history))
            await emit_event(emit, "thought", "judge", "模型输出不可用，已切换固定规则评分。",
                             payload={"level": "warn"})

    report.setdefault("mode", "interview" if is_iv else "chat")
    report.setdefault("transcript", transcript if is_iv else [])
    await emit_event(emit, "stage", "judge", "评审完成", payload={"pct": 100, "step": "done"})
    await emit_event(emit, "report", "judge",
                     f"评审分 {report['score']} / 100（专家团独立口径，不影响课程能力分）",
                     payload={"report": report})
    return report


def _normalize_report(raw: Dict[str, Any], snapshot: Dict[str, Any],
                      briefing: Dict[str, Any], history: List[Dict[str, str]],
                      rubric_def: List[Dict[str, Any]],
                      interview: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """模型给的分只作参考：按 key 对齐、夹到区间、总分后端重算。"""
    given = {str(r.get("key")): r for r in (raw.get("rubric") or []) if isinstance(r, dict)}
    rows = []
    for d in rubric_def:
        g = given.get(d["key"]) or {}
        try:
            score = int(round(float(g.get("score", d["max"] // 2))))
        except (TypeError, ValueError):
            score = d["max"] // 2
        score = max(0, min(int(d["max"]), score))
        rows.append({
            "key": d["key"], "label": d["label"], "max": d["max"], "score": score,
            "reason": str(g.get("reason") or "模型未给出理由，按中位分计入")[:200],
            "evidence": str(g.get("evidence") or "未标注证据")[:300],
            "estimated": d["key"] not in given,
        })
    evidence = [{"kind": "rubric", "text": f"{r['label']}：{r['evidence']}"} for r in rows]
    evidence += [{"kind": "web", "text": s["title"], "url": s["url"]}
                 for s in (briefing.get("sources") or [])[:6]]
    evidence.append({"kind": "platform",
                     "text": f"能力维度 {len(snapshot['abilities'])} 项，"
                             f"目标 {snapshot['outcomes_unlocked']}/{snapshot['outcomes_total']} 已达成"})
    evidence.append({"kind": "session",
                     "text": f"本次会话 {sum(1 for h in history if h.get('role') == 'user')} 轮问答"})

    transcript: List[Dict[str, Any]] = (interview or {}).get("transcript") or []
    for i, t in enumerate(transcript, 1):
        evidence.append({
            "kind": "interview",
            "text": f"第{i}题（{t.get('dimension') or '综合'}）{t.get('score', 0)}分："
                    f"{str(t.get('comment') or '')[:120]}",
        })
    # 结构化逐题复盘挂在 evidence 里，刷新后 _report_dict 会还原成 report.transcript
    if transcript:
        evidence.append({"kind": "transcript",
                         "text": f"逐题复盘（{len(transcript)} 题）", "items": transcript})

    def _list(key: str) -> List[str]:
        v = raw.get(key) or []
        return [str(x)[:200] for x in v if str(x).strip()][:3] if isinstance(v, list) else []

    return {
        "score": sum(r["score"] for r in rows),
        "rubric": rows,
        "summary": str(raw.get("summary") or "")[:800],
        "strengths": _list("strengths"),
        "gaps": _list("gaps"),
        "actions": _list("actions"),
        "evidence": evidence,
        "confidence": str(raw.get("confidence") or "medium"),
        "degraded": False,
        "mode": "interview" if interview else "chat",
        "transcript": transcript if interview else [],
        "disclaimer": DISCLAIMER,
    }


def report_markdown(report: Dict[str, Any]) -> str:
    lines = [report.get("summary") or "专家团已完成本次评审。", "", "### 分项评分", ""]
    for r in report.get("rubric") or []:
        lines.append(f"- **{r['label']}** {r['score']}/{r['max']}：{r.get('reason')}")
        lines.append(f"  - 依据：{r.get('evidence')}")
    for title, key in (("优势", "strengths"), ("待补短板", "gaps"), ("下一步", "actions")):
        if report.get(key):
            lines += ["", f"### {title}", ""] + [f"- {x}" for x in report[key]]
    for i, t in enumerate(report.get("transcript") or [], 1):
        lines += ["", f"### 第 {i} 题 · {t.get('dimension') or '综合'} · {t.get('score', 0)} 分", "",
                  f"> 问：{t.get('question') or ''}", "",
                  f"> 答：{str(t.get('answer') or '')[:400]}", "",
                  f"- 点评：{t.get('comment') or ''}"]
        if t.get("better"):
            lines.append(f"- 可改进说法：{t['better']}")
        if t.get("hits"):
            lines.append(f"- 命中的要点：{'、'.join(str(x) for x in t['hits'][:4])}")
    lines += ["", "---", "", f"> {report.get('disclaimer') or DISCLAIMER}"]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# ④ 模拟面试：锁定具体目标 → 组卷 → 逐题作答评分 → 面试专用评审报告
#    Scout 提供命题依据、Lead 主持、Examiner 组卷与逐题评分、Judge 只出最终报告。
# ---------------------------------------------------------------------------


def _transcript_text(transcript: List[Dict[str, Any]]) -> str:
    if not transcript:
        return "（尚无作答）"
    out: List[str] = []
    for i, t in enumerate(transcript, 1):
        out.append(f"第{i}题｜维度 {t.get('dimension') or '综合'}｜得分 {t.get('score', 0)}/100")
        out.append(f"  问：{t.get('question') or ''}")
        out.append(f"  学生答：{str(t.get('answer') or '')[:600]}")
        out.append(f"  评审：{t.get('comment') or ''}")
        if t.get("hits"):
            out.append("  命中：" + "、".join(str(x)[:40] for x in t["hits"][:4]))
        if t.get("miss"):
            out.append("  缺失：" + "、".join(str(x)[:40] for x in t["miss"][:4]))
    return "\n".join(out)


def _local_questions(snapshot: Dict[str, Any], category: str,
                     meta: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    """模型不可用时的降级题库：只引用平台里确实存在的能力项与目标，不碰外部数据。"""
    cfg = TEAMS[category]["interview"]
    target = str((meta or {}).get("target") or "").strip() or "这个方向"
    ab = snapshot["abilities"]
    hi = ab[0]["name"] if ab else "已掌握的知识"
    lo = ab[-1]["name"] if ab else "尚未补齐的知识"
    nxt = next((o["title"] for o in snapshot["outcomes"] if not o["unlocked"]), "")
    ability_line = "、".join(f"{a['name']} {a['score']}" for a in ab[:3]) or "暂无能力数据"
    templates = [
        f"请用一分钟说明你理解的「{target}」日常工作内容，以及它最看重哪两类能力。",
        f"结合本课程，说说你目前最扎实的「{hi}」能用在「{target}」的哪类具体任务上，并举一个你实际做过的例子。",
        f"假设你在「{target}」的实际工作里碰到一道和「{lo}」有关、但你没做过的问题，你会怎么定位、怎么补齐？",
        f"你当前的能力分是：{ability_line}。如果面试官追问你的短板，你会怎么回答而不回避？",
        f"接下来三个月，你打算按什么顺序完成课程里的哪些关卡或目标，来靠近「{target}」？"
        + (f"可以先谈「{nxt}」这个目标。" if nxt else ""),
    ]
    dims = cfg["dimensions"]
    return [
        {
            "dimension": dims[i] if i < len(dims) else "综合",
            "question": templates[i] if i < len(templates) else templates[-1],
            "rationale": "模型不可用，本题仅依据平台学情快照生成，未引用外部数据。",
        }
        for i in range(len(dims))
    ]


async def _make_questions(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                          briefing: Dict[str, Any],
                          meta: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    cfg = TEAMS[category]["interview"]
    dims = cfg["dimensions"]
    fallback = _local_questions(snapshot, category, meta)
    examiner = seat_of(category, "examiner")
    if not get_llm().available:
        await emit_event(emit, "thought", "examiner", "模型不可用，改用平台学情快照生成固定题库。",
                         payload={"level": "warn", "phase": "compose"})
        return fallback

    sys = (
        examiner["system"] + "\n"
        f"你现在为「{cfg['label']}」给一位学生出 {len(dims)} 道口头作答题。\n"
        + SHARED_RULES + "\n" + meta_focus(meta) + "\n"
        "输出严格 JSON：{\"questions\":[{\"dimension\":\"...\",\"question\":\"...\","
        "\"rationale\":\"...\"}]}\n"
        "硬性要求：\n"
        "1. questions 数量与顺序必须严格等于给定的维度列表，dimension 原样照抄。\n"
        "2. 每道题都紧扣【本次聚焦目标】；其中至少一道要对照【学生学情快照】里"
        "真实存在的能力分或 5C 目标来追问，不能泛泛而谈。\n"
        "3. rationale 只说明这道题依据了简报里的哪条结论或学情里的哪个数字/目标；"
        "不得编造企业、岗位数量、薪资、通过率、报考时间等外部数据。\n"
        "4. 题目要能在 1-2 分钟内口头作答，用简体中文，不要用选择题。\n"
        "5. 学生能力分只作为命题依据写在 rationale 里，题目正文不要直接写出分数、"
        "不要出现「能力分为 0」「均为 0」这类措辞，改用「你目前的储备」等中性说法；"
        "同一块短板最多在一道题里追问，避免连续多题重复强调，表述克制、不评价学生本人。"
    )
    user = (
        f"【题目维度（按顺序）】{'、'.join(dims)}\n\n"
        f"【学生学情快照（平台内部真源）】\n{snapshot_text(snapshot)}\n\n"
        f"【入场背景简报（外部公开情报）】\n{briefing_text(briefing)}\n"
    )
    try:
        raw = await get_llm().chat_json(
            [{"role": "system", "content": sys}, {"role": "user", "content": user}],
            temperature=0.35, max_tokens=2600,
        )
        rows = (raw.get("questions") or []) if isinstance(raw, dict) else []
        if not isinstance(rows, list) or not rows:
            raise ValueError("组卷结果为空")
        out: List[Dict[str, str]] = []
        for i, dim in enumerate(dims):
            r = rows[i] if i < len(rows) and isinstance(rows[i], dict) else {}
            question = str(r.get("question") or "").strip() or fallback[i]["question"]
            out.append({
                "dimension": dim,
                "question": question[:300],
                "rationale": (str(r.get("rationale") or "").strip()
                              or "依据入场背景简报与学生学情快照组卷。")[:220],
            })
        await emit_event(emit, "opinion", "examiner",
                         f"已围绕目标组好 {len(out)} 道题：{'、'.join(dims)}，交回主理人主持。",
                         to="host", payload={"phase": "compose", "count": len(out), "kind": "questions"})
        return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("面试组卷失败，降级：%s", exc)
        await emit_event(emit, "thought", "examiner", "组卷模型输出不可用，已切换平台学情固定题库。",
                         payload={"level": "warn", "phase": "compose"})
        return fallback


async def _emit_question(emit: Emit, interview: Dict[str, Any]) -> None:
    i = int(interview.get("index") or 0)
    q = interview["questions"][i]
    await emit_event(
        emit, "interview_question", "examiner", q["question"],
        payload={
            "index": i, "total": len(interview["questions"]),
            "dimension": q["dimension"], "question": q["question"],
            "rationale": q.get("rationale", ""), "target": interview.get("target", ""),
        },
    )


async def run_interview_start(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                              briefing: Dict[str, Any],
                              meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = TEAMS[category]["interview"]
    scout = seat_of(category, "scout")
    examiner = seat_of(category, "examiner")
    target = str((meta or {}).get("target") or "").strip()
    await emit_event(emit, "stage", "system",
                     f"{cfg['label']}开始：围绕「{target or '本方向'}」准备题目",
                     payload={"pct": 8, "step": "compose", "target": target})
    await emit_event(emit, "handoff", "host",
                     f"请 {scout['name']} 确认入场简报能否作为「{target or '本方向'}」的命题依据。",
                     to="scout", payload={"phase": "compose"})
    await emit_event(
        emit, "thought", "scout",
        f"入场简报有 {len(briefing.get('findings') or [])} 条可核对结论、"
        f"{len(briefing.get('sources') or [])} 条来源，沿用它们出题，不重复联网；"
        "检索不到的要求我不会补写。",
        payload={"phase": "reuse"},
    )
    await emit_event(emit, "delegate", "host",
                     f"请 {examiner['name']} 按 {len(cfg['dimensions'])} 个维度组卷；"
                     "评审官只在全部答完后出报告。",
                     to="examiner", payload={"phase": "compose", "dimensions": cfg["dimensions"]})
    await emit_event(emit, "thought", "judge", "我会汇总逐题记录，最后只按面试量规出总报告。",
                     payload={"phase": "listen"})
    questions = await _make_questions(
        emit, snapshot=snapshot, category=category, briefing=briefing, meta=meta,
    )
    interview: Dict[str, Any] = {
        "state": "asking", "index": 0, "questions": questions, "transcript": [],
        "target": target, "label": cfg["label"], "question_label": cfg["question_label"],
    }
    await emit_event(emit, "stage", "system", f"组卷完成，共 {len(questions)} 题",
                     payload={"pct": 85, "step": "ready"})
    await _emit_question(emit, interview)
    return interview


def _local_score(answer: str, question: Dict[str, str],
                 snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """模型不可用：只按可核对的文本特征给参考分，并在点评里明说降级。"""
    text = (answer or "").strip()
    n = len(text)
    parts = [p for p in text.replace("；", "。").replace(";", "。").replace("\n", "。").split("。") if p.strip()]
    names = [a["name"] for a in snapshot["abilities"] if a.get("name")]
    hits = [x for x in names if x in text]
    score = 28 + min(28, n // 10) + min(14, len(parts) * 3)
    score += 8 if any(ch.isdigit() for ch in text) else 0
    score += 10 if hits else 0
    score = max(0, min(100, int(score)))
    return {
        "score": score,
        "comment": "模型服务不可用，本题按作答长度、分点数量与是否引用平台能力项给出参考分，未做语义判断。",
        "better": "回答里最好点明具体知识点、给出一个做过的例子，并说明结果如何验证。",
        "hits": hits[:4],
        "miss": ["语义层面的准确性未评估（降级口径）"],
        "confidence": "low", "degraded": True,
    }


async def _score_answer(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                        briefing: Dict[str, Any], meta: Optional[Dict[str, Any]],
                        question: Dict[str, str], answer: str) -> Dict[str, Any]:
    if not get_llm().available:
        return _local_score(answer, question, snapshot)
    examiner = seat_of(category, "examiner")
    sys = (
        examiner["system"] + "\n" + SHARED_RULES + "\n" + meta_focus(meta) + "\n"
        "你现在只评一道模拟面试题的学生作答，输出严格 JSON："
        "{\"score\": 0-100, \"comment\": \"2-3 句具体点评\", \"better\": \"一句可直接照着说的改进示范\", "
        "\"hits\": [\"命中的要点\"], \"miss\": [\"缺失的要点\"], \"confidence\": \"high|medium|low\"}\n"
        "硬性要求：只能依据学生实际写出的内容打分，不许脑补他没写的知识，不许因为篇幅长就给高分；"
        "不得引用材料之外的企业、薪资、通过率等数据；"
        "如引用能力分，必须逐字使用【学生学情快照】里的数值，"
        "不得把岗位目标门槛说成学生当前水平；"
        "comment 必须指出这一题答到了什么、还差什么；hits/miss 各最多 4 条。\n"
        "6. 即使作答偏题，只要展示了可核对的知识、思路或真实经历，也应给 10-40 的部分分，"
        "并在 comment 里先指出偏题、再肯定答对的部分；"
        "0 分只用于空白、完全无关或明显敷衍的作答，不要因为没命中参考要点就一律判 0。"
    )
    user = (
        f"【题目 · {question.get('dimension')}】{question.get('question')}\n"
        f"【命题依据】{question.get('rationale') or '（无）'}\n\n"
        f"【学生作答】\n{(answer or '').strip()[:1600]}\n\n"
        f"【学生学情快照（平台内部真源）】\n{snapshot_text(snapshot)}\n\n"
        f"【入场背景简报】\n{briefing_text(briefing)}\n"
        + (f"\n【学情分析师意见卡｜平台口径】\n{_analysis_text(briefing['analysis'])}\n"
           if briefing.get("analysis") else "")
    )
    try:
        raw = await get_llm().chat_json(
            [{"role": "system", "content": sys}, {"role": "user", "content": user}],
            temperature=0.2, max_tokens=1600,
        )
        if not isinstance(raw, dict):
            raise ValueError("评分不是 JSON 对象")
        try:
            score = int(round(float(raw.get("score", 50))))
        except (TypeError, ValueError):
            score = 50
        score = max(0, min(100, score))

        def _lst(key: str) -> List[str]:
            v = raw.get(key) or []
            return [str(x)[:120] for x in v if str(x).strip()][:4] if isinstance(v, list) else []

        return {
            "score": score,
            "comment": str(raw.get("comment") or "本题已按作答内容记录。")[:300],
            "better": str(raw.get("better") or "")[:240],
            "hits": _lst("hits"), "miss": _lst("miss"),
            "confidence": str(raw.get("confidence") or "medium"),
            "degraded": False,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("逐题评分失败，降级：%s", exc)
        await emit_event(emit, "thought", "examiner", "逐题评分模型不可用，改用可核对的文本特征。",
                         payload={"level": "warn"})
        return _local_score(answer, question, snapshot)


async def run_interview_answer(emit: Emit, *, snapshot: Dict[str, Any], category: str,
                               briefing: Dict[str, Any], meta: Optional[Dict[str, Any]],
                               interview: Dict[str, Any], answer: str) -> Dict[str, Any]:
    questions = list(interview.get("questions") or [])
    i = int(interview.get("index") or 0)
    if not questions or i >= len(questions):
        raise ValueError("面试题目已全部作答，请生成评审报告")
    question = questions[i]

    examiner = seat_of(category, "examiner")
    await emit_event(emit, "thought", "host", f"收到第 {i + 1} 题作答，转给主考官逐题评分。",
                     payload={"phase": "grade", "index": i})
    await emit_event(emit, "delegate", "host", "请按题目依据给这一题打分，并给出可照着改的说法。",
                     to="examiner", payload={"index": i})
    if briefing.get("analysis"):
        await emit_event(emit, "opinion", "analyst",
                         f"沿用入场学情意见卡：{str(briefing['analysis'].get('summary') or '')[:80]}",
                         to="examiner", payload={"kind": "analysis", "reused": True})
    if briefing.get("findings"):
        await emit_event(
            emit, "debate", "scout",
            "提醒主考官：学生若引用了行业公开数据，那是外部情报，不是他本人的经历或成绩。",
            to="examiner", payload={"kind": "evidence-boundary"},
        )
    result = await _score_answer(
        emit, snapshot=snapshot, category=category, briefing=briefing,
        meta=meta, question=question, answer=answer,
    )
    row = {
        "index": i, "dimension": question.get("dimension", "综合"),
        "question": question.get("question", ""),
        "rationale": question.get("rationale", ""),
        "answer": (answer or "").strip(), **result,
    }
    transcript = list(interview.get("transcript") or [])
    transcript.append(row)
    interview["transcript"] = transcript
    await emit_event(
        emit, "interview_score", "examiner",
        f"第 {i + 1} 题 {result['score']} 分：{result['comment']}",
        payload={"index": i, "score": result["score"], "comment": result["comment"],
                 "better": result["better"], "hits": result["hits"], "miss": result["miss"],
                 "confidence": result["confidence"], "degraded": result["degraded"]},
    )
    if i + 1 < len(questions):
        interview["index"] = i + 1
        interview["state"] = "asking"
        await _emit_question(emit, interview)
    else:
        interview["state"] = "finished"
        avg = sum(int(t.get("score") or 0) for t in transcript) / max(1, len(transcript))
        await emit_event(
            emit, "interview_done", "judge",
            f"{len(questions)} 题已全部作答（逐题均分 {avg:.0f}），可以生成"
            f"{interview.get('label') or '面试'}评审报告。",
            payload={"count": len(questions), "avg": round(avg, 1)},
        )
        await emit_event(emit, "stage", "system", "面试结束",
                         payload={"pct": 100, "step": "done"})
    return interview


def _local_interview_report(snapshot: Dict[str, Any], briefing: Dict[str, Any],
                            interview: Dict[str, Any],
                            rubric_def: List[Dict[str, Any]]) -> Dict[str, Any]:
    """模型不可用时，只用逐题得分与平台能力分按固定规则折算。"""
    transcript = list((interview or {}).get("transcript") or [])
    scores = [int(t.get("score") or 0) for t in transcript]
    avg = sum(scores) / len(scores) if scores else 0.0
    ab = [int(a["score"]) for a in snapshot["abilities"]] or [0]
    ab_avg = sum(ab) / len(ab)
    coverage = (
        sum(min(len(str(t.get("answer") or "")), 200) / 200 for t in transcript)
        / max(1, len(transcript))
    )
    rows = []
    for d in rubric_def:
        if d["key"] == "knowledge":
            s = (avg * 0.6 + ab_avg * 0.4) * d["max"] / 100
        elif d["key"] == "fit":
            s = avg * d["max"] / 100 * (1.0 if briefing.get("online") else 0.8)
        elif d["key"] == "expression":
            s = min(1.0, coverage) * avg / 100 * d["max"]
        elif d["key"] == "growth":
            s = avg * d["max"] / 100
        else:
            s = d["max"] / 2
        rows.append({
            "key": d["key"], "label": d["label"], "max": d["max"],
            "score": max(0, min(int(d["max"]), int(round(s)))),
            "reason": "模型不可用，按逐题得分与平台可核对数据折算（降级口径）",
            "evidence": f"逐题均分 {avg:.1f}、平台能力分均值 {ab_avg:.1f}",
            "estimated": True,
        })
    evidence: List[Dict[str, Any]] = [
        {"kind": "platform", "text": f"能力分均值 {ab_avg:.1f}，目标 "
                                     f"{snapshot['outcomes_unlocked']}/{snapshot['outcomes_total']} 已达成"},
        {"kind": "session", "text": f"{interview.get('label') or '面试'}共 {len(transcript)} 题，逐题均分 {avg:.1f}"},
    ]
    for i, t in enumerate(transcript, 1):
        evidence.append({"kind": "interview",
                         "text": f"第{i}题（{t.get('dimension')}）{t.get('score', 0)}分"})
    evidence.append({"kind": "transcript", "text": f"逐题复盘（{len(transcript)} 题）",
                     "items": transcript})
    return {
        "score": sum(r["score"] for r in rows), "rubric": rows,
        "summary": "模型服务不可用，本报告由逐题得分与平台可核对数据按固定规则生成，不含主观推断。",
        "strengths": [f"最高能力项：{snapshot['abilities'][0]['name']}"] if snapshot["abilities"] else [],
        "gaps": [f"最低能力项：{snapshot['abilities'][-1]['name']}"] if snapshot["abilities"] else [],
        "actions": ["回到闯关补齐缺口能力对应的关卡，再重开一次模拟面试复评"],
        "evidence": evidence, "confidence": "low", "degraded": True,
        "mode": "interview", "transcript": transcript, "disclaimer": DISCLAIMER,
    }
