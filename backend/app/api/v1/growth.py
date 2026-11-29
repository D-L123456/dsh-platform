"""学生「能力成长」——把学习过程回放成一条曲线。

存在的理由：
现在的学情数据全在回答"你现在多差"，学生看不到"你涨了多少"。
这里按任务完成顺序重算每个能力节点在当时的掌握度，
前端就能播一段"能力从无到有长出来"的动画。

和教师端 `knowledge/mastery` 的区别：
- 那个算的是**全班此刻**的快照
- 这里算的是**这一个学生**随时间的变化序列
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser, current_user
from app.core.database import get_db
from app.models.learning import StageSubmission

router = APIRouter()


def _load_pack(course_id: str):
    from app.api.v1.admin import _load

    try:
        return _load(course_id)
    except Exception:
        raise HTTPException(status_code=404, detail=f"课程不存在：{course_id}")


@router.get("/{course_id}", summary="我的能力成长序列（用于成长动画）")
async def my_growth(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services.learning import compute_mastery, compute_node_mastery, item_evidence

    pack = _load_pack(course_id)

    # 1) 全部作答按时间排序。成长曲线是"逐题证据"的回放，
    #    与 /progress、图谱着色用的是同一个掌握度引擎，最后一步必须等于当前值。
    rows = (await db.execute(
        select(StageSubmission)
        .where(
            StageSubmission.user_id == me.id,
            StageSubmission.course_id == course_id,
        )
        .order_by(StageSubmission.created_at.asc())
    )).scalars().all()

    if not rows:
        return {
            "course_id": course_id,
            "steps": [],
            "current": {},
            "total_answered": 0,
            "message": "还没有作答记录",
        }

    # 2) 题目 → 所属任务
    task_items: Dict[str, List[str]] = {}
    for task_id, st_list in (pack.stages or {}).items():
        task_items[task_id] = [it.id for st in st_list for it in st.items]

    # 3) 按任务归并，保留首次作答时间用作步骤顺序
    by_task: Dict[str, Dict[str, Any]] = {}
    for s in rows:
        rec = by_task.setdefault(s.task_id, {"at": s.created_at, "rows": []})
        rec["rows"].append(s)
        if s.created_at and (rec["at"] is None or s.created_at < rec["at"]):
            rec["at"] = s.created_at

    order = sorted(by_task.items(), key=lambda kv: (kv[1]["at"] or 0))
    task_names = {t.id: t.name for t in pack.all_tasks()}

    # 4) 逐个任务累积证据，每一步都用同一套引擎重算：
    #    能力维度（雷达同口径）+ 知识点掌握（图谱同口径）。
    #    证据转换复用 item_evidence：草稿/已删/变式题不会污染成长曲线。
    evidence: List[Dict[str, Any]] = []
    steps: List[Dict[str, Any]] = []
    for idx, (tid, rec) in enumerate(order, start=1):
        evidence.extend(item_evidence(pack, rec["rows"]))
        dims = compute_mastery(pack, evidence)
        nodes_now = {
            nid: v["mastery"] for nid, v in compute_node_mastery(pack, evidence).items()
        }
        nodes_now.update(dims)
        steps.append({
            "step": idx,
            "task_id": tid,
            "label": task_names.get(tid, tid),
            "at": rec["at"].isoformat() if rec["at"] else None,
            "abilities": nodes_now,
        })

    current = steps[-1]["abilities"] if steps else {}

    # 5) 起点 → 现在的增量（前端可以直接显示 +57 这种）
    first = steps[0]["abilities"] if steps else {}
    deltas = {
        k: current[k] - first.get(k, 0)
        for k in current
        if not any(n.id == k and n.parent for n in pack.knowledge.nodes)
    }

    return {
        "course_id": course_id,
        "course_name": pack.course.name,
        "steps": steps,
        "current": current,
        "deltas": deltas,
        "total_answered": len(rows),
        "total_tasks": len(task_items),
    }


# --------------------------------------------------------------------------
# 学习导航仪：从"事后诊断"变成"事前预警"
#
# 现有学情都在回答"你已经弱在哪"（回溯），这里往前看一步：
# 接下来要做的任务，依赖的前置知识够不够？不够就提前说，别等卡住了再补。
# --------------------------------------------------------------------------

@router.get("/{course_id}/navigator", summary="学习导航：接下来会卡在哪")
async def my_navigator(
    course_id: str,
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select as _select

    from app.models.learning import TaskCompletion

    pack = _load_pack(course_id)

    # 1) 该学生已完成的任务
    done_rows = (await db.execute(
        _select(TaskCompletion.task_id).where(
            TaskCompletion.user_id == me.id,
            TaskCompletion.course_id == course_id,
        )
    )).all()
    done = {r[0] for r in done_rows}

    # 2) 按关卡顺序排全部任务，取接下来 3 个
    all_tasks = []
    for lv in pack.levels:
        for t in lv.tasks:
            all_tasks.append((lv.lv, lv.title, t.id, t.name))
    todo = [t for t in all_tasks if t[2] not in done][:3]

    # 3) 该学生的知识点掌握度（按作答正确率）
    sub_rows = (await db.execute(
        _select(StageSubmission.task_id, StageSubmission.item_id, StageSubmission.is_correct)
        .where(
            StageSubmission.user_id == me.id,
            StageSubmission.course_id == course_id,
        )
    )).all()

    task_items: Dict[str, List[str]] = {}
    for task_id, st_list in (pack.stages or {}).items():
        task_items[task_id] = [it.id for st in st_list for it in st.items]

    item_stat: Dict[str, Dict[str, int]] = {}
    for _tid, iid, ok in sub_rows:
        rec = item_stat.setdefault(iid, {"n": 0, "ok": 0})
        rec["n"] += 1
        rec["ok"] += 1 if ok else 0

    node_tasks: Dict[str, List[str]] = {}
    for task_id, nids in (pack.knowledge.task_node_map or {}).items():
        for nid in nids:
            node_tasks.setdefault(nid, []).append(task_id)

    mastery: Dict[str, int] = {}
    for node in pack.knowledge.nodes:
        ids = [i for t in node_tasks.get(node.id, []) for i in task_items.get(t, [])]
        n = sum(item_stat.get(i, {}).get("n", 0) for i in ids)
        ok = sum(item_stat.get(i, {}).get("ok", 0) for i in ids)
        if n:
            mastery[node.id] = int(round(ok / n * 100))

    # 4) 前置依赖：target → [source]
    prereq_of: Dict[str, List[str]] = {}
    for e in pack.knowledge.edges:
        if e.rel == "prerequisite":
            prereq_of.setdefault(e.target, []).append(e.source)

    node_name = {n.id: n.name for n in pack.knowledge.nodes}
    node_short = {n.id: (n.short or n.name[:6]) for n in pack.knowledge.nodes}
    short_task = {t.id: (t.name or t.id) for t in pack.all_tasks()}

    # 5) 逐个未完成任务检查前置是否够
    NEED = 60
    warnings: List[Dict[str, Any]] = []
    for lv_no, lv_title, tid, tname in todo:
        nodes = (pack.knowledge.task_node_map or {}).get(tid) or []
        gaps: List[Dict[str, Any]] = []
        for nid in nodes:
            for pre in prereq_of.get(nid, []):
                m = mastery.get(pre)
                if m is not None and m < NEED:
                    gaps.append({
                        "node": pre,
                        "name": node_name.get(pre, pre),
                        "short": node_short.get(pre, pre),
                        "mastery": m,
                        "need": NEED,
                        "blocking": node_short.get(nid, nid),
                    })
        # 去重
        seen, uniq = set(), []
        for g in gaps:
            if g["node"] in seen:
                continue
            seen.add(g["node"])
            uniq.append(g)
        if uniq:
            uniq.sort(key=lambda x: x["mastery"])
            worst = uniq[0]
            warnings.append({
                "level": lv_no,
                "level_title": lv_title,
                "task_id": tid,
                "task_name": tname,
                "gaps": uniq,
                "message": f"「{tname}」会卡住：它需要「{worst['name']}」，你现在 {worst['mastery']}%",
                "advice": f"先花 10 分钟补「{worst['name']}」，再进这一关",
            })

    # 6) 下一步该做什么：优先补预警里的前置，否则就是第一个待办
    next_action = None
    if warnings:
        w = warnings[0]
        g = w["gaps"][0]
        # 找教这个前置知识的任务
        teach_tasks = [t for t in node_tasks.get(g["node"], []) if t in done] or node_tasks.get(g["node"], [])
        next_action = {
            "type": "remedy",
            "title": f"补「{g['name']}」（当前 {g['mastery']}%）",
            "task_id": teach_tasks[0] if teach_tasks else None,
            "task_name": short_task.get(teach_tasks[0]) if teach_tasks else None,
        }
    elif todo:
        next_action = {
            "type": "continue",
            "title": f"继续「{todo[0][3]}」",
            "task_id": todo[0][2],
            "task_name": todo[0][3],
        }
    else:
        next_action = {"type": "done", "title": "所有任务已完成"}

    return {
        "course_id": course_id,
        "done_count": len(done),
        "total_tasks": len(all_tasks),
        "warnings": warnings,
        "next_action": next_action,
        "mastery": mastery,
    }


# --------------------------------------------------------------------------
# AI 学生（角色反转）：学生当老师，AI 当学生
#
# 教育学里叫 protégé effect —— 教别人是最好的学。
# 这里让 AI 分身"继承"这个学生在某个知识点上的错误模式，
# 学生必须把它讲明白，AI 才会"改对"。
#
# 关键：不是让 AI 出题，是让 AI **犯错**，且错得像这个学生自己。
# --------------------------------------------------------------------------

class AvatarChallengeBody(BaseModel):
    node_id: Optional[str] = None


class AvatarTeachBody(BaseModel):
    node_id: str
    avatar_answer: str
    explanation: str


@router.post("/{course_id}/avatar/challenge", summary="AI 学生：让分身在这个知识点上犯错")
async def avatar_challenge(
    course_id: str,
    body: AvatarChallengeBody = Body(default_factory=AvatarChallengeBody),
    me: CurrentUser = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.services.llm import LLMUnavailable, get_llm

    pack = _load_pack(course_id)

    # 找这个学生答错的题，优先用他真错过的（这样"分身像他"才成立）
    rows = (await db.execute(
        select(StageSubmission.task_id, StageSubmission.item_id, StageSubmission.is_correct)
        .where(
            StageSubmission.user_id == me.id,
            StageSubmission.course_id == course_id,
        )
    )).all()

    # 任务 → 知识点
    task_nodes: Dict[str, List[str]] = {}
    for task_id, nids in (pack.knowledge.task_node_map or {}).items():
        task_nodes[task_id] = list(nids or [])

    # 找出他错过的知识点（指定了就用指定的）
    wrong_nodes: List[str] = []
    if body.node_id:
        wrong_nodes = [body.node_id]
    else:
        wrong_tasks = {tid for tid, _iid, ok in rows if not ok}
        for tid in wrong_tasks:
            wrong_nodes.extend(task_nodes.get(tid, []))
        wrong_nodes = list(dict.fromkeys(wrong_nodes))

    if not wrong_nodes:
        raise HTTPException(status_code=422, detail="你还没有答错过题，暂时不需要教分身")

    node_id = wrong_nodes[0]
    node = next((n for n in pack.knowledge.nodes if n.id == node_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail=f"知识点不存在：{node_id}")

    # 找一道这个知识点下的题，作为"分身要答的那道"
    items = []
    for tid, nids in task_nodes.items():
        if node_id in (nids or []):
            for st in (pack.stages or {}).get(tid, []):
                for it in st.items:
                    if it.payload and (it.payload.get("stem") or it.payload.get("question")):
                        items.append(it)
    if not items:
        raise HTTPException(status_code=422, detail="这个知识点下还没有可用的题目")

    item = items[0]
    p = item.payload or {}
    stem = p.get("stem") or p.get("question") or ""
    options = p.get("options") or []
    answer = p.get("answer", p.get("answers", ""))
    explain = p.get("explain", "")

    prompt = f"""你在扮演一个学生，知识点是「{node.name}」。
这个学生在下面这道题上没答对，请你**模仿他会怎么答**，并且说出他的想法。

【题目】{stem}
【选项】{chr(10).join(f"{chr(65+i)}. {o}" for i, o in enumerate(options)) if options else "（无选项）"}
【正确答案】{answer}
【正确答案的解析】{explain}

要求：
1. 给出一个**听起来有道理但实际错误**的答案（模拟典型误解，不是随机乱选）
2. 用第一人称说出"为什么这么想"（1~2 句，要像学生说话，不要像老师讲解）
3. 不要暴露正确答案

输出 JSON：
{{"answer": "学生选的那个答案", "reasoning": "我之所以这么想，是因为……"}}"""

    try:
        llm = get_llm()
        data = await llm.chat_json(
            [{"role": "system", "content": "你在扮演一个理解有偏差的学生。输出严格 JSON。"},
             {"role": "user", "content": prompt}],
            temperature=0.8, max_tokens=800,
        )
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"智能体不可用：{exc}")

    return {
        "node_id": node.id,
        "node_name": node.name,
        "node_short": node.short or node.name[:6],
        "question": stem,
        "options": options,
        "avatar_answer": str((data or {}).get("answer") or ""),
        "avatar_reasoning": str((data or {}).get("reasoning") or ""),
        "reference_explain": explain,
    }


@router.post("/{course_id}/avatar/teach", summary="AI 学生：判断学生有没有把它讲明白")
async def avatar_teach(
    course_id: str,
    body: AvatarTeachBody = Body(...),
    me: CurrentUser = Depends(current_user),
):
    from app.services.llm import LLMUnavailable, get_llm

    pack = _load_pack(course_id)
    node = next((n for n in pack.knowledge.nodes if n.id == body.node_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail=f"知识点不存在：{body.node_id}")
    if not body.explanation.strip():
        raise HTTPException(status_code=422, detail="写点什么再让分身试试")

    prompt = f"""一个学生正在教 AI 学生，知识点是「{node.name}」。

【AI 学生原来的错误回答】{body.avatar_answer}
【学生给学生讲的解释】
{body.explanation}

请判断：这个解释有没有真正说到点上，让 AI 学生能改对？
判据（只看这三点，不要评判文笔）：
1. 是否指出了原答案**错在哪**
2. 是否给出了**正确的做法/结论**
3. 是否说清了**为什么**（不只是"记住要这样"）

输出 JSON：
{{"passed": true/false, "score": 0-100, "feedback": "给这个学生的一句反馈（像 AI 学生在说话）", "missing": ["还差哪一点"]}}"""

    try:
        llm = get_llm()
        data = await llm.chat_json(
            [{"role": "system", "content": "你是被教的那个学生。判断要严格但友好，输出严格 JSON。"},
             {"role": "user", "content": prompt}],
            temperature=0.3, max_tokens=700,
        )
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"智能体不可用：{exc}")

    d = data or {}
    return {
        "node_id": node.id,
        "node_name": node.name,
        "passed": bool(d.get("passed")),
        "score": int(d.get("score") or 0),
        "feedback": str(d.get("feedback") or ""),
        "missing": d.get("missing") or [],
    }
