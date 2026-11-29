"""5C 智能推荐：按学生真实学情 + 课程包内 5C 目标生成个性化学习路径。

对标参考项目 open2_3d 的 `/egg/recommend`（按钮 + SSE 流式 + Markdown 弹窗 + 换一批），
但本项目有两条不能破的规矩：

1. **课程包是唯一真源**：只推荐 `pack.outcomes` 里老师配置的条目，不联网检索、
   不许模型虚构清单外的课程 / 竞赛 / 证书 / 课题 / 岗位，也不编造机构、链接、
   报名时间、薪资。参考站那种让 LLM 自由生成的做法，换一门课就会串味。
2. **LLM 不可用也要能用**：降级成本地规则生成的 Markdown（同样的清单结构），
   按钮永远不会转圈到死或白屏。

输入的学生数据全部来自既有判分口径：`_course_progress`（按班级内容投放裁剪）
→ 能力向量、任务完成度；`engine.rank_outcomes`（with_plan）→ 匹配度、缺口、
「再补哪几关可达标」。前端不重复算，避免两端口径漂移。
"""

from __future__ import annotations

import json
import logging
from typing import Any, AsyncGenerator, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.submission import _course_progress, _load_pack
from app.core.database import get_db
from app.core.deps import CurrentUser, current_user
from app.services import learning as engine
from app.services.class_policy import pack_for_policy, policy_for_student
from app.services.llm import LLMUnavailable, get_llm

logger = logging.getLogger(__name__)
router = APIRouter()

CATEGORY_LABELS: Dict[str, str] = {
    "course": "课",
    "competition": "赛",
    "certificate": "证",
    "research": "研",
    "position": "岗",
}

CATEGORY_FOCUS: Dict[str, str] = {
    "course": "侧重「先修 / 后续课程」的衔接顺序，说明哪门课该先修、哪门课现在学正合适。",
    "competition": "侧重「参赛准备度」，说明以当前能力先冲哪几项、备赛要补哪些关卡。",
    "certificate": "侧重「考证门槛」，把缺口能力换算成先做哪几个任务，别给备考时间表。",
    "research": "侧重「课题方向的能力储备」，说明现有能力能支撑什么方向、还差哪块基础。",
    "position": "侧重「岗位能力匹配」，逐条对照能力分与门槛，别谈薪资和企业。",
}

SYSTEM_PROMPT = """你是当前这门课的学习路径顾问。请基于【学生实时学情】与【候选目标清单】，
用简体中文 Markdown 写一份简短、可执行、个性化的推荐。

硬性规则（必须遵守）：
1. 只能从【候选目标清单】里挑选目标，使用清单里的原名、描述、匹配度和任务编号；
   禁止虚构清单外的课程、竞赛、证书、课题、岗位，禁止编造机构、网址、报名时间、
   薪资、评分标准，也禁止把其它学科的内容混进来。
2. 挑 3~5 条。优先「差一点就能达成」的未解锁目标；已达成的最多提 1 条，用来肯定进展。
3. 每条必须写清楚三点：为什么推荐（引用该学生的真实能力分或匹配度）、
   还差什么（缺口能力 当前分 → 门槛分）、下一步先做哪几个任务
   （用补齐清单里的任务编号与任务名，不得杜撰任务）。
4. 结尾用一句话给出总路线（先补哪个能力、再冲哪一类目标）。
5. 用 Markdown（## / ### / 列表 / 加粗），不要输出 HTML 标签、不要复述以上规则、
   不要写「以下是根据规则生成」这类套话。控制在 500 字以内。
"""


class RecommendRequest(BaseModel):
    category: str = Field(..., description="course|competition|certificate|research|position")
    refresh: bool = Field(False, description="换一批：换一组目标与侧重点")
    no_llm: bool = Field(False, description="仅回归测试用：强制走本地降级，不调模型")


def _sse(content: str) -> str:
    """SSE 单帧。模型输出里的 `<` 一律转义：前端用 v-html 渲染 Markdown。"""
    safe = content.replace("<", "&lt;")
    return f"data: {json.dumps({'content': safe}, ensure_ascii=False)}\n\n"


def _dim_names(pack) -> Dict[str, str]:
    return {str(d.id): (d.name or str(d.id)) for d in pack.ability_dims}


def _task_names(pack) -> Dict[str, str]:
    return {str(t.id): (t.name or str(t.id)) for lv in pack.levels for t in lv.tasks}


def _build_context(pack, me, data: Dict[str, Any], items: List[Dict[str, Any]],
                   category: str, refresh: bool) -> Dict[str, Any]:
    """把学情与 5C 排名整理成一份给模型的白名单素材。"""
    dims = _dim_names(pack)
    task_names = _task_names(pack)
    all_tasks = [(str(t.id), t.name or str(t.id)) for lv in pack.levels for t in lv.tasks]
    completed = set(data.get("completed_tasks") or [])

    abilities = [
        {"id": k, "name": dims.get(k, k), "score": int(v)}
        for k, v in sorted((data.get("ability_raw") or {}).items(), key=lambda x: -int(x[1]))
    ]

    pending = [i for i in items if not i.get("unlocked")]
    done = [i for i in items if i.get("unlocked")]
    # 「换一批」往后错两位，并让模型换侧重点；数据仍是同一份真源
    offset = 2 if refresh and len(pending) > 3 else 0
    picked = pending[offset:offset + 5] + done[:1]

    def pack_item(i: Dict[str, Any]) -> Dict[str, Any]:
        plan = i.get("plan") or {}
        steps = [
            {
                "task_id": s.get("task_id"),
                "name": s.get("name") or task_names.get(str(s.get("task_id")), ""),
                "covers": [dims.get(d, d) for d in (s.get("covers") or [])],
            }
            for s in (plan.get("steps") or [])[:4]
        ]
        return {
            "title": i.get("title"),
            "desc": i.get("desc") or "",
            "meta": i.get("meta") or "",
            "matchScore": i.get("matchScore"),
            "unlocked": bool(i.get("unlocked")),
            "missing": [
                f"{dims.get(m['dim'], m['dim'])} {m['actual']}→{m['required']}（差 {m['gap']}）"
                for m in (i.get("missing") or [])
            ],
            "plan": steps,
            "plan_reachable": plan.get("reachable", None),
        }

    return {
        "course": pack.course.name if pack.course else "",
        "student": me.name,
        "category_label": CATEGORY_LABELS.get(category, category),
        "category_focus": CATEGORY_FOCUS.get(category, ""),
        "refresh": refresh,
        "abilities": abilities,
        "tasks_done": len(completed),
        "tasks_total": len(all_tasks),
        "tasks_pending": [{"id": tid, "name": name} for tid, name in all_tasks if tid not in completed][:12],
        "outcomes_total": len(items),
        "outcomes_unlocked": len(done),
        "candidates": [pack_item(i) for i in picked],
    }


def _context_text(ctx: Dict[str, Any]) -> str:
    lines = [
        f"【课程】{ctx['course']}",
        f"【学生】{ctx['student']}",
        f"【推荐分类】{ctx['category_label']}（共 {ctx['outcomes_total']} 项目标，已达成 {ctx['outcomes_unlocked']} 项）",
        f"【闯关进度】已完成 {ctx['tasks_done']} / {ctx['tasks_total']} 个任务",
        "【能力现状（0-100）】",
    ]
    lines += [f"- {a['name']}：{a['score']}" for a in ctx["abilities"]] or ["- 暂无能力数据"]
    if ctx["tasks_pending"]:
        lines.append("【未完成任务（节选）】")
        lines += [f"- {t['id']}「{t['name']}」" for t in ctx["tasks_pending"]]
    lines.append("【候选目标清单（只能使用以下条目）】")
    if not ctx["candidates"]:
        lines.append("（本分类暂无目标条目）")
    for idx, c in enumerate(ctx["candidates"], 1):
        state = "已达成" if c["unlocked"] else "未达成"
        lines.append(
            f"{idx}. {c['title']}｜匹配度 {c['matchScore']}%｜{state}"
            + (f"｜{c['meta']}" if c["meta"] else "")
        )
        if c["desc"]:
            lines.append(f"   说明：{c['desc']}")
        if c["missing"]:
            lines.append("   还差：" + "；".join(c["missing"]))
        if c["plan"]:
            lines.append(
                "   补齐清单：" + "、".join(f"{s['task_id']}「{s['name']}」" for s in c["plan"])
            )
        else:
            lines.append("   补齐清单：暂无可补的任务（不要编造任务）")
    lines.append(f"【本类侧重】{ctx['category_focus']}")
    return "\n".join(lines)


def _fallback_markdown(ctx: Dict[str, Any]) -> str:
    """LLM 不可用时的本地推荐：结构与模型输出一致，学生看到的东西不打折。"""
    label = ctx["category_label"]
    lines = [
        f"## 💡 为你推荐 · {label}",
        "",
        "> 模型暂时不可用，以下建议由你的真实学情与本课程 5C 目标直接生成。",
        "",
        f"已完成 **{ctx['tasks_done']} / {ctx['tasks_total']}** 个任务，"
        f"{label}类目标已达成 **{ctx['outcomes_unlocked']} / {ctx['outcomes_total']}** 项。",
        "",
        "### 你的能力现状",
        "",
    ]
    lines += [f"- **{a['name']}**：{a['score']} 分" for a in ctx["abilities"]] or ["- 还没有能力数据，先去闯关积累。"]
    lines += ["", "### 优先冲刺（差一点就能达成）", ""]
    if not ctx["candidates"]:
        lines.append(f"这门课的「{label}」还没有配置目标。请到建课工作台第 4 步「5C 专区」添加条目后再来看推荐。")
    for c in ctx["candidates"]:
        lines.append(f"#### {c['title']} · 匹配度 {c['matchScore']}%{' · 已达成 ✓' if c['unlocked'] else ''}")
        if c["desc"]:
            lines.append(f"\n{c['desc']}")
        if c["missing"]:
            lines.append("\n- **还差**：" + "；".join(c["missing"]))
        if c["plan"]:
            lines.append(
                "- **下一步**：" + "、".join(f"{s['task_id']}「{s['name']}」" for s in c["plan"])
            )
        lines.append("")
    lines += [
        "### 总路线",
        "",
        f"先按补齐清单把缺口能力补上，再回来冲「{label}」里匹配度最高的目标；每完成一个任务，能力分和匹配度都会实时更新。",
    ]
    return "\n".join(lines)


async def _stream(req: RecommendRequest, course_id: str, me: CurrentUser,
                  db: AsyncSession) -> AsyncGenerator[str, None]:
    pack = _load_pack(course_id)
    data = await _course_progress(db, me.id, course_id, pack, with_evidence=True)
    _, policy = await policy_for_student(db, me.id, course_id)
    live_pack = engine.pack_live(pack_for_policy(pack, policy))
    items = engine.rank_outcomes(
        live_pack, data["ability_raw"], req.category,
        task_scores=data["task_scores"], with_plan=True,
        evidence=data.get("_evidence"),
    )
    ctx = _build_context(live_pack, me, data, items, req.category, req.refresh)

    # 空分类 / 强制降级：不调模型，直接给可操作的本地文案
    if not ctx["candidates"] or req.no_llm or not get_llm().available:
        text = _fallback_markdown(ctx)
        for line in text.splitlines(keepends=True):
            yield _sse(line)
        yield "data: [DONE]\n\n"
        return

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n" + _context_text(ctx)},
        {
            "role": "user",
            "content": (
                f"请为我推荐「{ctx['category_label']}」类目标。"
                + ("这是「换一批」：请换一组目标与侧重点，措辞不要重复上一次。" if req.refresh else "")
                + "\n输出严格套用以下 Markdown 模板（不要竖线表格、不要 HTML、不要复述模板）：\n"
                f"## 为你推荐 · {ctx['category_label']}\n"
                "### 1. 目标名称\n"
                "- **推荐理由**：…\n- **能力缺口**：…\n- **下一步任务**：…\n"
                "（按同样格式再写 2~4 个目标）\n---\n**总路线**：…"
            ),
        },
    ]

    emitted = False
    try:
        async for chunk in get_llm().chat_stream(messages):
            emitted = True
            yield _sse(chunk)
    except LLMUnavailable as exc:
        logger.warning("智能推荐 LLM 不可用，降级本地规则：%s", exc)
    except Exception as exc:  # noqa: BLE001 - 流已经开了，不能抛 500
        logger.exception("智能推荐生成异常：%s", exc)
    if not emitted:
        for line in _fallback_markdown(ctx).splitlines(keepends=True):
            yield _sse(line)
    yield "data: [DONE]\n\n"


@router.post("/{course_id}", summary="5C 智能推荐（SSE 流式，基于课程包真源）")
async def recommend(
    course_id: str,
    req: RecommendRequest,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    if req.category not in CATEGORY_LABELS:
        raise HTTPException(status_code=422, detail=f"不支持的 5C 分类：{req.category}")
    # 流开始前先确认课程包存在，避免 200 之后才报错
    _load_pack(course_id)
    return StreamingResponse(
        _stream(req, course_id, me, db),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
