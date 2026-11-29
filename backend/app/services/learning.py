"""学习引擎：能力向量聚合、5C 匹配、进度计算。

算法与旧系统保持一致（已验证可用），但**数据全部来自学科包**，不再有硬编码：

    任务得分 ──(task_ability 权重矩阵)──▶ 能力向量(0-100)
    能力向量 ──(outcome requirements/weights)──▶ 课赛证研岗匹配度 + 是否解锁
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.schemas.pack import OutcomeItem, PackTask, SubjectPack# --------------------------------------------------------------------------
# 能力向量
# --------------------------------------------------------------------------


def effective_task_ability(pack: SubjectPack) -> Dict[str, Dict[str, float]]:
    """任务 → 能力维度的权重矩阵（学生端 / 教师端共用的唯一口径）。

    优先级：**按知识点推导** > 存量 `task_ability` 矩阵。

    为什么要推导：`task_ability` 是旧后台手工维护的权重表，很多学科包根本没填
    （db-demo / asa / c-ovfsm5 / sad-demo 全是空表）。空表时 `compute_abilities`
    会把每个维度都算成 0 —— 学生端能力雷达变成空心点、5C 目标全部不可解锁；
    而教师端学情看板早就改成"按任务挂的知识点归属哪个一级节点"动态推算，
    于是同一份数据在两个页面给出相反结论。

    为什么还要回退：`database` / `biology-g1` 这类包的任务上没有 `knowledge_nodes`，
    推导不出任何权重，必须退回存量矩阵，否则会把本来算得出来的课直接清零。
    所以是**任务级回退**，不是整包二选一。
    """
    stored = pack.task_ability or {}
    dim_ids = {d.id for d in pack.ability_dims}
    parent_of = {n.id: (n.parent or "") for n in pack.knowledge.nodes}

    # ---- 知识点对所属能力的贡献权重 ----
    # 一个能力通常由多个知识点支撑，但各自分量不同：老师在图谱里给每条
    # 「能力 → 知识点」的连线填了权重（同一能力下和为 100%）。
    # 没填时按兄弟节点均分，所以老数据行为不变。
    by_parent: Dict[str, list] = {}
    for n in pack.knowledge.nodes:
        if n.parent:
            by_parent.setdefault(n.parent, []).append(n)
    rel_w: Dict[str, float] = {}
    for _pid, sibs in by_parent.items():
        explicit = [x for x in sibs if getattr(x, "weight", None) is not None]
        if explicit:
            tot = sum(float(x.weight or 0) for x in sibs)
            for x in sibs:
                rel_w[x.id] = (float(x.weight or 0) / tot) if tot > 0 else 1.0 / len(sibs)
        else:
            for x in sibs:
                rel_w[x.id] = 1.0 / len(sibs)

    def root_of(nid: str) -> str:
        """沿 parent 上溯到一级节点；环或断链时退回自身。"""
        cur, seen = nid, set()
        while parent_of.get(cur) and cur not in seen:
            seen.add(cur)
            cur = parent_of[cur]
        return cur

    def contrib_of(nid: str) -> float:
        """这道题挂的知识点，最终能给所属能力贡献多少（0~1）。

        逐级相乘：知识点占能力 40% × 子知识点占父知识点 50% = 20%。
        这样两层以上的图谱也能正确分摊。
        """
        acc, cur, seen = 1.0, nid, set()
        while parent_of.get(cur) and cur not in seen:
            seen.add(cur)
            acc *= rel_w.get(cur, 1.0)
            cur = parent_of[cur]
        return acc

    out: Dict[str, Dict[str, float]] = {}
    for task in pack.all_tasks():
        hit: Dict[str, float] = {}
        for nid in (task.knowledge_nodes or []):
            root = root_of(nid)
            if root in dim_ids:
                hit[root] = hit.get(root, 0.0) + contrib_of(nid)
        if hit:
            total = sum(hit.values())
            if total > 0:
                out[task.id] = {k: v / total for k, v in hit.items()}
            else:
                # 权重全 0（知识点 weight=0 / 未填权重兄弟 rel_w=0）：均分兜底，避免除零。
                share = 1.0 / len(hit)
                out[task.id] = {k: share for k in hit}
        elif stored.get(task.id):
            # 没有知识点映射的任务，退回手工矩阵（顺手过滤掉已删除的维度）
            row = {k: float(v) for k, v in (stored.get(task.id) or {}).items() if k in dim_ids}
            if row:
                out[task.id] = row
    return out


def compute_abilities(
    pack: SubjectPack,
    task_scores: Dict[str, float],
    *,
    extra_perfect: Optional[Iterable[str]] = None,
) -> Dict[str, int]:
    """把任务得分聚合成各能力维度的 0-100 分。

    - 只用**已完成**任务计分（未完成的任务强制为 0，与旧系统一致）。
    - 某个维度下所有相关任务的权重和为分母，保证满分时该维度为 100。
    - 权重走 `effective_task_ability`，不再直接读可能为空的 `pack.task_ability`。
    - `extra_perfect`：把列出的任务当成"满分通过"一起算（**只用于估算**"补做这几关能不能达标"，
      不参与真实计分），这样预估与真实计分共用同一套权重算法，不会两处口径漂移。
    """
    extra = set(extra_perfect or ())
    weights = effective_task_ability(pack)
    scores: Dict[str, int] = {}
    for dim in pack.ability_dims:
        related = [
            (tid, float(w[dim.id]))
            for tid, w in weights.items()
            if dim.id in w
        ]
        total_weight = sum(w for _, w in related)
        if not related or total_weight <= 0:
            scores[dim.id] = 0
            continue
        earned = 0.0
        for tid, w in related:
            raw = task_scores.get(tid)
            if raw is None:
                if tid not in extra:
                    continue  # 未完成
                rate = 1.0  # 估算：假定满分
            else:
                rate = min(float(raw), 100.0) / 100.0
            earned += rate * w
        scores[dim.id] = min(100, int(round(earned / total_weight * 100)))
    return scores


# --------------------------------------------------------------------------
# 能力引擎 v2：贝叶斯知识追踪（BKT-lite）
#
# 为什么要第二套：compute_abilities 是"加权平均分"，四个科学性缺陷——
#   ① 蒙对也算会（四选一蒙对率 25%、判断题 50%，全对≠掌握）；
#   ② 没有证据量概念（4 题全对和 40 题全对都是 100）；
#   ③ 题目难度/题型信息全部丢失（答对难题和送分题涨分一样）；
#   ④ 重复刷题不衰减（理论上能刷满）。
#
# 这里的思路：每个知识节点维护一个"掌握概率"，每次作答是一次贝叶斯证据更新，
# 能力分 = 掌握概率沿图谱树的加权聚合。教学测量里叫 Knowledge Tracing，
# 是可解释的自适应评估的标准做法（无需大规模数据训练，冷启动即可用）。
# --------------------------------------------------------------------------

#: 「不会也蒙对」的先验概率，按题型信息量定：越封闭的题型蒙对率越高。
GUESS_BY_TYPE: Dict[str, float] = {
    "judge": 0.50,        # 二选一
    "choice": 0.25,       # 常规四选一
    "multi_choice": 0.10, # 多选组合，蒙对率低
    "line_match": 0.10,   # 连线
    "fill_blank": 0.05,   # 填空基本蒙不对
    "short_answer": 0.02, # 主观题按 rubric 判分
    "code_run": 0.0,      # 代码跑不过就是不会
}


def _node_dim_contrib(pack: SubjectPack) -> Dict[str, Dict[str, float]]:
    """每个图谱节点对每个能力维度的传导权重（连线权重逐级相乘）。

    与 effective_task_ability 同一口径，但按**节点**给权重——
    知识追踪的证据落在任务挂的知识节点上，聚合时再用它折算到能力。
    """
    parent_of = {n.id: (n.parent or "") for n in pack.knowledge.nodes}
    by_parent: Dict[str, list] = {}
    for n in pack.knowledge.nodes:
        if n.parent:
            by_parent.setdefault(n.parent, []).append(n)
    rel_w: Dict[str, float] = {}
    for _pid, sibs in by_parent.items():
        explicit = [x for x in sibs if getattr(x, "weight", None) is not None]
        tot = sum(float(x.weight or 0) for x in sibs)
        for x in sibs:
            rel_w[x.id] = (
                (float(x.weight or 0) / tot) if (explicit and tot > 0) else 1.0 / len(sibs)
            )
    out: Dict[str, Dict[str, float]] = {}
    for n in pack.knowledge.nodes:
        acc, cur, seen = 1.0, n.id, set()
        while parent_of.get(cur) and cur not in seen:
            seen.add(cur)
            acc *= rel_w.get(cur, 1.0)
            cur = parent_of[cur]
        if cur != n.id:  # 能力根节点本身不作证据载体
            out[n.id] = {cur: acc}
    return out


def _evidence_weight(attempts: int, age_days: float, attempt_penalty: float) -> float:
    """一条证据的强度：重做越多次越不值钱（见过题了），隔了太久自然衰减。"""
    w = 1.0 / (1.0 + attempt_penalty * (attempts - 1))
    if age_days <= 7:
        f = 1.0
    elif age_days <= 14:
        f = 0.85
    elif age_days <= 30:
        f = 0.6
    else:
        f = 0.4
    return w * f


def _posterior_by_node(
    evidence: Iterable[Dict[str, Any]],
    *,
    prior: float = 0.10,
    prior_weight: float = 2.0,
    attempt_penalty: float = 0.5,
) -> Tuple[Dict[str, float], Dict[str, int]]:
    """逐节点算 Beta 后验掌握概率（0~1）与证据条数。

    能力分、图谱着色、成长回放都必须走这一份实现，否则同一个学生会
    在不同页面看到不同的"掌握度"。
    """
    a0 = prior * prior_weight
    b0 = (1.0 - prior) * prior_weight

    per_node: Dict[str, List[Dict[str, Any]]] = {}
    for ev in evidence or []:
        for nid in ev.get("node_ids") or []:
            per_node.setdefault(str(nid), []).append(ev)

    post: Dict[str, float] = {}
    counts: Dict[str, int] = {}
    for nid, evs in per_node.items():
        hits = 0.0
        n_eff = 0.0
        for ev in evs:
            g = GUESS_BY_TYPE.get(str(ev.get("item_type") or ""), 0.05)
            attempts = max(1, int(ev.get("attempt_count") or 1))
            age = float(ev.get("age_days") or 0.0)
            w = _evidence_weight(attempts, age, attempt_penalty)
            corrected = (float(bool(ev.get("correct"))) - g) / (1.0 - g) if g < 1.0 else 0.0
            hits += w * corrected
            n_eff += w
        post[nid] = min(1.0, max(0.0, (a0 + hits) / (a0 + b0 + n_eff)))
        counts[nid] = len(evs)
    return post, counts


def compute_node_mastery(
    pack: SubjectPack,
    evidence: Iterable[Dict[str, Any]],
    *,
    prior: float = 0.10,
    prior_weight: float = 2.0,
    attempt_penalty: float = 0.5,
) -> Dict[str, Dict[str, Any]]:
    """每个知识节点的掌握度（0-100）与作答条数，用于图谱着色。

    只返回**有证据**的节点；没有作答的节点由调用方决定显示"未评估"，
    不拿先验 10 去染整张图（否则学生会以为全书都只掌握了 10%）。
    """
    post, counts = _posterior_by_node(
        evidence,
        prior=prior,
        prior_weight=prior_weight,
        attempt_penalty=attempt_penalty,
    )
    return {
        nid: {"mastery": min(100, max(0, int(round(p * 100)))), "answered": counts[nid]}
        for nid, p in post.items()
    }


def compute_mastery_states(
    pack: SubjectPack,
    evidence: Iterable[Dict[str, Any]],
    *,
    prior: float = 0.10,
    prior_weight: float = 2.0,
    attempt_penalty: float = 0.5,
) -> Dict[str, Dict[str, Any]]:
    """能力分三态：每个维度返回 value / assessed / evidence_nodes。

    assessed=False 表示这个维度**没有任何真实作答证据**，value=None。
    前端必须显示「未测评」而不是 0 或 10 —— 把"没测"当成分数，
    既冤枉学生（看起来很差），也误导老师（以为是学会了）。

    有证据的维度仍沿用原聚合口径（未覆盖节点按 prior 补足分母），
    保证与历史数据、成长曲线、推荐规划的数值连续。
    """
    node_map = pack.knowledge.task_node_map or {}
    mastery, _counts = _posterior_by_node(
        evidence,
        prior=prior,
        prior_weight=prior_weight,
        attempt_penalty=attempt_penalty,
    )
    # 关键：在 prior 填充之前记下"真实有证据的节点"。判定 assessed 只看这些。
    real_nodes = set(mastery.keys())

    acc: Dict[str, float] = {}
    tot: Dict[str, float] = {}
    dim_hits: Dict[str, int] = {}
    dim_ids = {d.id for d in pack.ability_dims}

    covered: set = set()
    for t in pack.all_tasks():
        covered.update(node_map.get(t.id) or [])
    for nid, wmap in _node_dim_contrib(pack).items():
        if nid not in covered:
            continue
        for d in wmap:
            if d in dim_ids and nid in real_nodes:
                dim_hits[d] = dim_hits.get(d, 0) + 1
        if nid not in mastery:
            mastery[nid] = prior  # 有证据维度内，未作答节点仍按先验补分母
        for d, w in wmap.items():
            if d not in dim_ids:
                continue
            acc[d] = acc.get(d, 0.0) + mastery[nid] * w
            tot[d] = tot.get(d, 0.0) + w

    # 任务级回退：能力维度是空根、知识点挂在另一套树下时（c-xjp59n），
    # 用 effective_task_ability 的权威口径补分母，并同样记录真实证据数。
    task_dim = effective_task_ability(pack)
    fb_acc: Dict[str, float] = {}
    fb_tot: Dict[str, float] = {}
    if task_dim:
        for tid, wmap in task_dim.items():
            hits = [nid for nid in (node_map.get(tid) or []) if nid in real_nodes]
            val = sum(mastery[n] for n in hits) / len(hits) if hits else prior
            for d, w in wmap.items():
                if d not in dim_ids or not w:
                    continue
                if hits:
                    dim_hits[d] = dim_hits.get(d, 0) + len(hits)
                fb_acc[d] = fb_acc.get(d, 0.0) + val * float(w)
                fb_tot[d] = fb_tot.get(d, 0.0) + float(w)

    states: Dict[str, Dict[str, Any]] = {}
    for d in pack.ability_dims:
        if tot.get(d.id, 0.0) > 0:
            score = min(100, int(round(acc[d.id] / tot[d.id] * 100)))
        elif fb_tot.get(d.id, 0.0) > 0:
            score = min(100, int(round(fb_acc[d.id] / fb_tot[d.id] * 100)))
        else:
            score = 0
        n = int(dim_hits.get(d.id, 0))
        states[d.id] = {
            "id": d.id,
            "name": d.name,
            "value": int(score) if n > 0 else None,
            "assessed": n > 0,
            "evidence_nodes": n,
        }
    return states


def compute_mastery(
    pack: SubjectPack,
    evidence: Iterable[Dict[str, Any]],
    *,
    prior: float = 0.10,
    prior_weight: float = 2.0,
    attempt_penalty: float = 0.5,
) -> Dict[str, int]:
    """兼容入口：返回 Dict[str, int]（历史调用方都按整数做算术）。

    P1 起未测评维度返回 0 而不是 prior 10 —— 0 只是占位，前端必须
    改用 compute_mastery_states 的 assessed 显示「未测评」，不能拿这个
    0 当结论。新代码一律优先用 states 版本。
    """
    states = compute_mastery_states(
        pack, evidence, prior=prior,
        prior_weight=prior_weight, attempt_penalty=attempt_penalty,
    )
    return {k: (v["value"] if v["value"] is not None else 0) for k, v in states.items()}


def task_is_live(pack: SubjectPack, task_id: str) -> bool:
    """任务是否还有学生能做的题（至少一道非草稿、非变式题）。"""
    return any(
        not it.hidden
        for st in (pack.stages.get(task_id) or [])
        for it in (st.items or [])
    )


def pack_live(pack: SubjectPack) -> SubjectPack:
    """只保留"当前有题可做"的任务。

    老师刚建好任务、还没出题（或 AI 出的题全是草稿）时，这个任务在清单里
    就是一段点进去没有题、也永远完不成的空壳：学生端显示「本阶段暂无题目」，
    进度分母却算上它，顺序解锁的班级还会被它卡死。
    统一在 Pack 层裁掉，清单 / 进度 / 学情分母自动一致。
    """
    keep = {t.id for t in pack.all_tasks() if task_is_live(pack, t.id)}
    levels = []
    for lv in pack.levels:
        tasks = [t for t in lv.tasks if t.id in keep]
        if tasks:
            levels.append(lv.model_copy(update={"tasks": tasks}))
    return pack.model_copy(
        update={
            "levels": levels,
            "stages": {tid: sts for tid, sts in (pack.stages or {}).items() if tid in keep},
        }
    )


def item_evidence(pack: SubjectPack, subs: Iterable[Any]) -> List[Dict[str, Any]]:
    """把 StageSubmission 行转成知识追踪证据。

    只认在册任务的非隐藏题（草稿题/已删题的历史作答不污染评估）；
    重做次数与作答时间转成证据强度。
    """
    from datetime import datetime

    live_tasks = {t.id for t in pack.all_tasks()}
    live_items = {
        it.id
        for sts in (pack.stages or {}).values()
        for s in (sts or [])
        for it in (s.items or [])
        if not it.hidden
    }
    node_map = pack.knowledge.task_node_map or {}
    now = datetime.utcnow()
    out: List[Dict[str, Any]] = []
    for r in subs or []:
        if getattr(r, "task_id", None) not in live_tasks:
            continue
        if getattr(r, "item_id", None) not in live_items:
            continue
        node_ids = node_map.get(r.task_id) or []
        if not node_ids:
            continue
        ts = getattr(r, "updated_at", None) or getattr(r, "created_at", None) or now
        age = max(0.0, (now - ts).total_seconds() / 86400.0)
        out.append(
            {
                "node_ids": list(node_ids),
                "correct": bool(getattr(r, "is_correct", False)),
                "item_type": getattr(r, "item_type", "") or "",
                "attempt_count": int(getattr(r, "attempt_count", 1) or 1),
                "age_days": age,
            }
        )
    return out


# --------------------------------------------------------------------------
# 5C 匹配
# --------------------------------------------------------------------------


def _weight_of(item: OutcomeItem, dim: str) -> float:
    w = item.weights or {}
    v = w.get(dim)
    return float(v) if v is not None else 1.0


def compute_match_score(item: OutcomeItem, abilities: Dict[str, int]) -> int:
    """匹配度 0-100：能力越接近门槛越高；超过门槛不再加分（避免刷分）。"""
    reqs = [(d, float(t)) for d, t in item.requirements.items() if t is not None]
    if not reqs:
        return 0
    total = 0.0
    achieved = 0.0
    for dim, threshold in reqs:
        w = _weight_of(item, dim)
        total += threshold * w
        achieved += min(float(abilities.get(dim, 0)), threshold) * w
    if total <= 0:
        return 0
    return int(round(achieved / total * 100))


def compute_match_detail(item: OutcomeItem, abilities: Dict[str, int]) -> List[Dict[str, Any]]:
    out = []
    for dim, threshold in item.requirements.items():
        if threshold is None:
            continue
        w = _weight_of(item, dim)
        actual = abilities.get(dim, 0)
        weighted_actual = min(actual, threshold) * w
        weighted_required = threshold * w
        percent = int(round(weighted_actual / weighted_required * 100)) if weighted_required > 0 else 0
        out.append(
            {
                "dim": dim,
                "actual": actual,
                "required": int(threshold),
                "percent": percent,
                "weight": w,
                "gap": max(0, int(threshold) - actual),
            }
        )
    return out


def is_unlocked(item: OutcomeItem, abilities: Dict[str, int]) -> bool:
    return all(
        t is not None and abilities.get(d, 0) >= int(t)
        for d, t in item.requirements.items()
    )


# --------------------------------------------------------------------------
# 5C 缺口 → 学习路径（"还差 2 个维度"到底该补哪几关）
# --------------------------------------------------------------------------


def _task_order(pack: SubjectPack) -> Dict[str, int]:
    """任务在课程里的先后（关卡顺序 × 关卡内顺序）。"""
    order: Dict[str, int] = {}
    i = 0
    for lv in pack.levels:
        for t in lv.tasks or []:
            order[t.id] = i
            i += 1
    return order


def _task_meta(pack: SubjectPack) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for lv in pack.levels:
        for t in lv.tasks or []:
            out[t.id] = {"name": t.name or t.id, "level": lv.lv, "level_title": lv.title or ""}
    return out


def _dim_total_weight(pack: SubjectPack) -> Dict[str, float]:
    # 必须用与 compute_abilities 相同的有效权重：很多学科包 task_ability 是空表，
    # 能力实际由「任务→知识点→能力」三层树推导；读空表会让补齐清单永远算不出来。
    out: Dict[str, float] = {}
    for w in effective_task_ability(pack).values():
        for d, v in w.items():
            out[d] = out.get(d, 0.0) + float(v)
    return out


def _prereq_maps(pack: SubjectPack) -> tuple:
    """(node -> 直接前置 node, node -> 覆盖它的任务)"""
    pre: Dict[str, List[str]] = {}
    node_tasks: Dict[str, List[str]] = {}
    known = {n.id for n in pack.knowledge.nodes}
    for e in pack.knowledge.edges:
        if e.rel == "prerequisite" and e.source in known and e.target in known:
            pre.setdefault(e.target, []).append(e.source)
    for tid, ids in (pack.knowledge.task_node_map or {}).items():
        for nid in ids or []:
            node_tasks.setdefault(nid, []).append(tid)
    return pre, node_tasks


def _node_mastered(node_id: str, node_tasks: Dict[str, List[str]], done: set) -> bool:
    ts = node_tasks.get(node_id) or []
    return bool(ts) and all(t in done for t in ts)


def task_blocking_prereqs(pack: SubjectPack, task_id: str, done: Iterable[str]) -> List[str]:
    """这个任务"还没掌握的前置"由哪些任务教（同任务内的前置不算）。

    与前端 useGraphGuidance 同一套规则：只认"可动作"的前置 ——
    没挂到任何任务上的章节级节点不算，否则会算出一个学生根本做不到的依赖。
    """
    pre, node_tasks = _prereq_maps(pack)
    done_set = set(done)
    out: List[str] = []
    for nid in (pack.knowledge.task_node_map or {}).get(task_id, []) or []:
        for pid in pre.get(nid, []):
            if pid == nid or _node_mastered(pid, node_tasks, done_set):
                continue
            for t in node_tasks.get(pid, []):
                if t != task_id and t not in out:
                    out.append(t)
    return out


def _order_steps(pack: SubjectPack, steps: List[Dict[str, Any]], done: set) -> List[Dict[str, Any]]:
    """把清单排成"照着做就行"的顺序：谁是谁的先修，谁就排前面。

    贪心只决定"选哪些关、谁更值"，不保证顺序（它会为了补某个维度先挑后面的关）。
    这里按先修关系做一次稳定拓扑排序；万一数据成环，退回贪心顺序，绝不丢步骤。
    """
    ids = [s["task_id"] for s in steps]
    if len(ids) < 2:
        return steps
    need: Dict[str, List[str]] = {t: [] for t in ids}
    for t in ids:
        for p in task_blocking_prereqs(pack, t, done):
            if p in need and p not in need[t]:
                need[t].append(p)
    ordered: List[str] = []
    remaining = list(ids)
    while remaining:
        ready = [t for t in remaining if not [x for x in need[t] if x in remaining]]
        pick = ready[0] if ready else remaining[0]  # 成环时不卡死
        ordered.append(pick)
        remaining.remove(pick)
    by_id = {s["task_id"]: s for s in steps}
    return [by_id[t] for t in ordered]


def _meaningful_gain(g: Dict[str, float], remaining: Dict[str, float], min_gain: float) -> float:
    """这个任务对当前缺口"真正有用"的增量合计（只算补得动的维度）。"""
    total = 0.0
    for d, rem in remaining.items():
        if rem <= 0:
            continue
        c = min(g.get(d, 0.0), rem)
        if c >= min_gain:
            total += c
    return total


def _perfect_evidence(pack: SubjectPack, task_id: str) -> List[Dict[str, Any]]:
    """假定这个任务**满分完成**时，会新增哪些证据（每题一条全对）。"""
    nodes = (pack.knowledge.task_node_map or {}).get(task_id) or []
    if not nodes:
        return []
    out: List[Dict[str, Any]] = []
    for st in (pack.stages or {}).get(task_id) or []:
        for it in st.items or []:
            if it.hidden:
                continue
            out.append(
                {
                    "node_ids": list(nodes),
                    "correct": True,
                    "item_type": it.type,
                    "attempt_count": 1,
                    "age_days": 0.0,
                }
            )
    return out


def _plan_with_evidence(
    pack: SubjectPack,
    item: OutcomeItem,
    evidence: List[Dict[str, Any]],
    max_steps: int,
    min_gain: float,
    done: set,
) -> Dict[str, Any]:
    """用同一套掌握度引擎模拟"再做哪几关、能不能达标"。

    旧实现按 `100×权重/权重和` 估算增量，那是加权平均的口径；新能力分是
    逐题证据的 Beta 后验，同一份清单会被算得过于乐观（或悲观）。这里直接
    把"满分完成某任务"翻译成一批全对证据，喂回 compute_mastery 看实际涨分，
    每一步都用更新后的掌握度再算下一步。
    """
    sim = list(evidence)
    current = compute_mastery(pack, sim)
    pool = [t.id for t in pack.all_tasks() if t.id not in done]
    order = _task_order(pack)
    meta = _task_meta(pack)
    steps: List[Dict[str, Any]] = []

    for _ in range(max_steps):
        gaps = {
            d: int(t) - int(current.get(d, 0))
            for d, t in item.requirements.items()
            if t is not None and int(t) - int(current.get(d, 0)) > 0
        }
        if not gaps:
            break
        best: Optional[str] = None
        best_gain: Dict[str, float] = {}
        best_useful = 0.0
        best_key: tuple = ()
        for tid in pool:
            add = _perfect_evidence(pack, tid)
            if not add:
                continue
            proj = compute_mastery(pack, sim + add)
            gain = {
                d: float(proj.get(d, 0) - current.get(d, 0))
                for d in gaps
                if proj.get(d, 0) > current.get(d, 0)
            }
            useful = sum(min(gain[d], gaps[d]) for d in gain if gain[d] >= min_gain)
            if useful < min_gain:
                continue
            blocking = task_blocking_prereqs(pack, tid, done | set(s["task_id"] for s in steps))
            key = (round(useful, 3), 1 if not blocking else 0, -order.get(tid, 9999))
            if best is None or key > best_key:
                best, best_key, best_gain, best_useful = tid, key, gain, useful
        if best is None:
            break
        contrib = {
            d: round(min(g, gaps[d]), 2)
            for d, g in best_gain.items()
            if g >= min_gain and gaps[d] > 0
        }
        steps.append(
            {
                "task_id": best,
                "name": meta.get(best, {}).get("name", best),
                "level": meta.get(best, {}).get("level"),
                "level_title": meta.get(best, {}).get("level_title", ""),
                "gain": contrib,
                "covers": list(contrib),
                "prereq_missing": task_blocking_prereqs(
                    pack, best, done | set(s["task_id"] for s in steps)
                ),
            }
        )
        sim.extend(_perfect_evidence(pack, best))
        current = compute_mastery(pack, sim)
        pool.remove(best)

    # 清单要"照着做就行"：按先修关系重排，并重算每一步当时还缺的前置
    steps = _order_steps(pack, steps, done)
    planned: set = set()
    for step in steps:
        step["prereq_missing"] = task_blocking_prereqs(
            pack, step["task_id"], done | planned
        )
        planned.add(step["task_id"])

    base = compute_mastery(pack, evidence)
    unmet_after = [
        {
            "dim": d,
            "actual": int(current.get(d, 0)),
            "required": int(t),
            "gap": max(0, int(t) - int(current.get(d, 0))),
        }
        for d, t in item.requirements.items()
        if t is not None and int(current.get(d, 0)) < int(t)
    ]
    return {
        "outcome_id": item.id,
        "steps": steps,
        "projected": current,
        "unmet_after": unmet_after,
        "reachable": not unmet_after,
        "missing_before": [
            {
                "dim": d,
                "actual": int(base.get(d, 0)),
                "required": int(t),
                "gap": max(0, int(t) - int(base.get(d, 0))),
            }
            for d, t in item.requirements.items()
            if t is not None
        ],
        "assume": "满分通过",
    }


def plan_for_outcome(
    pack: SubjectPack,
    item: OutcomeItem,
    abilities: Dict[str, int],
    task_scores: Optional[Dict[str, float]] = None,
    *,
    max_steps: int = 6,
    min_gain: float = 0.1,
    evidence: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """把"还差几分"翻译成"再做哪几关"。

    口径：
      * 有逐题证据时，用与学生端同一个掌握度引擎**模拟**"满分做完这一关"能涨几分
        （见 `_plan_with_evidence`）；没有证据时才退回旧的权重估算；
      * 贪心：每轮挑"对缺口贡献最大"的未完成任务；贡献相同则优先"前置已满足"的、再优先靠前的关卡；
      * `min_gain`：单个维度上少于这个增量（默认 0.1 分）的贡献**不算数** ——
        否则清单里会混进"做了也几乎不涨分"的关，学生白费时间；代价是有些目标会诚实地变成
        `reachable=False`（"现有任务补不上这个缺口"），这比给个假清单好；
      * 估算假定满分，所以 `reachable` 只代表"路走得通"，不代表必然拿满分。
    """
    task_scores = task_scores or {}
    done = set(task_scores)
    if evidence is not None:
        return _plan_with_evidence(pack, item, evidence, max_steps, min_gain, done)
    eff = effective_task_ability(pack)
    total_w = _dim_total_weight(pack)
    order = _task_order(pack)
    meta = _task_meta(pack)

    gains: Dict[str, Dict[str, float]] = {}
    for tid, w in eff.items():
        g: Dict[str, float] = {}
        for d, v in w.items():
            tw = total_w.get(d, 0.0)
            if tw > 0:
                g[d] = 100.0 * float(v) / tw
        if g:
            gains[tid] = g

    remaining: Dict[str, float] = {}
    for d, threshold in item.requirements.items():
        if threshold is None:
            continue
        gap = int(threshold) - int(abilities.get(d, 0))
        if gap > 0:
            remaining[d] = float(gap)

    steps: List[Dict[str, Any]] = []
    if remaining:
        pool = [tid for tid in eff if tid not in task_scores]
        for _ in range(max_steps):
            best: Optional[str] = None
            best_key: tuple = ()
            for tid in pool:
                g = gains.get(tid, {})
                useful = _meaningful_gain(g, remaining, min_gain)
                if useful < min_gain:
                    continue
                blocking = task_blocking_prereqs(pack, tid, done)
                key = (round(useful, 4), 1 if not blocking else 0, -order.get(tid, 9999))
                if best is None or key > best_key:
                    best, best_key = tid, key
            if best is None:
                break
            pool.remove(best)
            g = gains.get(best, {})
            # 只认"这一步还能补上、且补得动"的维度：
            # 已经补满的维度不能记到后面某一步头上；少于 min_gain 的增量不值得让学生专门去做。
            contrib = {
                d: round(min(g.get(d, 0.0), remaining[d]), 2)
                for d in remaining
                if remaining[d] > 0 and min(g.get(d, 0.0), remaining[d]) >= min_gain
            }
            covers = list(contrib)
            for d in covers:
                remaining[d] = max(0.0, remaining[d] - g.get(d, 0.0))
            steps.append(
                {
                    "task_id": best,
                    "name": meta.get(best, {}).get("name", best),
                    "level": meta.get(best, {}).get("level"),
                    "level_title": meta.get(best, {}).get("level_title", ""),
                    "gain": contrib,
                    "covers": covers,
                    "prereq_missing": task_blocking_prereqs(pack, best, done),
                }
            )

    # 清单要"照着做就行"：先按先修关系排序，再按"已完成 + 前面几步"累计算依赖提示
    steps = _order_steps(pack, steps, done)
    planned: List[str] = []
    for step in steps:
        step["prereq_missing"] = task_blocking_prereqs(pack, step["task_id"], done | set(planned))
        planned.append(step["task_id"])

    step_ids = [s["task_id"] for s in steps]
    projected = compute_abilities(pack, task_scores, extra_perfect=step_ids)
    unmet_after = [
        {"dim": d, "actual": projected.get(d, 0), "required": int(t), "gap": max(0, int(t) - projected.get(d, 0))}
        for d, t in item.requirements.items()
        if t is not None and projected.get(d, 0) < int(t)
    ]
    return {
        "outcome_id": item.id,
        "steps": steps,
        "projected": projected,
        "unmet_after": unmet_after,
        "reachable": not unmet_after,
        "missing_before": [
            {"dim": d, "actual": int(abilities.get(d, 0)), "required": int(t), "gap": max(0, int(t) - int(abilities.get(d, 0)))}
            for d, t in item.requirements.items()
            if t is not None and int(abilities.get(d, 0)) < int(t)
        ],
        "assume": "满分通过",  # 估算口径：假定补做的任务都满分
    }


def rank_outcomes(
    pack: SubjectPack,
    abilities: Dict[str, int],
    category: Optional[str] = None,
    *,
    only_unlocked: bool = False,
    limit: Optional[int] = None,
    task_scores: Optional[Dict[str, float]] = None,
    with_plan: bool = True,
    max_steps: int = 6,
    min_gain: float = 0.1,
    evidence: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """按匹配度排序的 5C 目标列表。"""
    items: Iterable[OutcomeItem] = pack.outcomes
    if category:
        items = [o for o in items if o.category == category]

    scored = []
    for o in items:
        detail = compute_match_detail(o, abilities)
        unlocked = all(x["gap"] == 0 for x in detail)
        if only_unlocked and not unlocked:
            continue
        scored.append(
            {
                "id": o.id,
                "category": o.category,
                "title": o.title,
                "desc": o.desc,
                "meta": o.meta,
                "matchScore": compute_match_score(o, abilities),
                "matchDetail": detail,
                "unlocked": unlocked,
                "missing": [
                    {"dim": x["dim"], "actual": x["actual"], "required": x["required"], "gap": x["gap"]}
                    for x in detail
                    if x["gap"] > 0
                ],
                "provenance": o.provenance.model_dump() if o.provenance else None,
                # 未解锁的 5C 目标顺带给出"补做哪几关"的清单（已解锁的不需要，省带宽）
                "plan": (
                    plan_for_outcome(pack, o, abilities, task_scores,
                                     max_steps=max_steps, min_gain=min_gain,
                                     evidence=evidence)
                    if (with_plan and task_scores is not None and not unlocked)
                    else None
                ),
            }
        )
    scored.sort(key=lambda x: (x["unlocked"], x["matchScore"]), reverse=True)
    return scored[:limit] if limit else scored


def category_progress(pack: SubjectPack, abilities: Dict[str, int], category: str) -> Dict[str, Any]:
    items = [o for o in pack.outcomes if o.category == category]
    if not items:
        return {"total": 0, "unlocked": 0, "percent": 0}
    n = sum(1 for o in items if is_unlocked(o, abilities))
    return {"total": len(items), "unlocked": n, "percent": int(round(n / len(items) * 100))}


def ability_summary(pack: SubjectPack, abilities: Dict[str, int]) -> List[Dict[str, Any]]:
    return [
        {
            "id": d.id,
            "name": d.name,
            "desc": d.desc,
            "score": abilities.get(d.id, 0),
        }
        for d in pack.ability_dims
    ]


# --------------------------------------------------------------------------
# 进度
# --------------------------------------------------------------------------


def stage_score(verdicts: List[Dict[str, Any]]) -> int:
    """一个阶段的得分 = 该阶段各题得分的平均（0-100）。"""
    if not verdicts:
        return 0
    return int(round(sum(int(v.get("score", 0)) for v in verdicts) / len(verdicts)))


def task_score(stage_scores: Dict[int, int], total_stages) -> int:
    """任务得分 = 各阶段得分的平均；缺失阶段按 0 计。

    `total_stages` 可以是**阶段号列表**（推荐）或旧的阶段个数。
    阶段号不连续时（比如中间那段全是草稿，被过滤掉了 => 0,2），
    按个数取 range(n) 会把 stage 2 的分直接丢掉。
    """
    if isinstance(total_stages, int):
        stage_ids = list(range(total_stages))
    else:
        stage_ids = list(total_stages)
    if not stage_ids:
        return 0
    total = sum(int(stage_scores.get(i, 0)) for i in stage_ids)
    return int(round(total / len(stage_ids)))


def stars_for_score(score: int, max_stars: int) -> int:
    """按得分折算星级。"""
    if max_stars <= 0 or score <= 0:
        return 0
    ratio = min(100, max(0, score)) / 100.0
    return max(1, int(round(ratio * max_stars)))


# --------------------------------------------------------------------------
# 解锁引擎：及格线、通过口径与阶段/关卡阶梯（R1/R2/R3）
# --------------------------------------------------------------------------


#: 任务"通过"的分数门槛。做完不算过：任务总分 ≥ PASS_SCORE 才算通过。
PASS_SCORE: int = 60


def is_task_passed(score: Optional[int]) -> bool:
    """通过口径（派生语义，不落库）：score >= PASS_SCORE。

    None（没有完成记录）一律视为未通过；历史低分记录不迁移，
    自然落入"未通过需重做"。"完成"口径（作答完就算 completed）
    仍由 TaskCompletion 记录本身表达，两者并存、互不覆盖。
    """
    if score is None:
        return False
    return int(score) >= PASS_SCORE


def stage_scores_by_task(pack, subs) -> Dict[str, Dict[int, int]]:
    """把已存作答按 task_id 聚合成 {task_id: {stage_no: score}}。

    每阶段得分的口径与 submission.py::_stage_scores_from 一致：
    - 题目按**当前题库**归段：已被删除 / 转草稿 / 移段的题，历史作答不计分，
      同一道题的多行作答只算一次；
    - 分母是该阶段**未 hidden** 的题数，未作答/答错的题按 0 计入，防止只做一题拿满分。

    输出含每个任务**全部保留（live）阶段**的键（整段没做过的阶段得 0 分）：
    关卡/阶段解锁判定和"未通过 0/60"展示都依赖这份完整性——
    缺键会让"基础还没做"被误当成"基础已通过"。
    """
    # 题目 id → (task_id, 当前阶段号)，以及各 live 阶段的题数
    stage_of: Dict[str, Tuple[str, int]] = {}
    counts: Dict[str, Dict[int, int]] = {}
    for tid, sts in (pack.stages or {}).items():
        for st in sts or []:
            live_items = [it for it in (st.items or []) if not it.hidden]
            if not live_items:
                continue  # 整段草稿：不算保留阶段，不进输出
            counts.setdefault(tid, {})[st.stage] = len(live_items)
            for it in live_items:
                stage_of[it.id] = (tid, st.stage)

    got: Dict[str, Dict[int, Dict[str, int]]] = {}
    for s in subs or []:
        loc = stage_of.get(getattr(s, "item_id", None))
        if loc is None:
            continue
        tid, stage = loc
        got.setdefault(tid, {}).setdefault(stage, {})[s.item_id] = int(
            getattr(s, "score", 0) or 0
        )

    out: Dict[str, Dict[int, int]] = {}
    for tid, per_stage in counts.items():
        answered = got.get(tid) or {}
        out[tid] = {
            stage: int(round(sum((answered.get(stage) or {}).values()) / n))
            for stage, n in per_stage.items()
        }
    return out


def stage_locks(pack, stage_scores: Dict[int, int]) -> List[int]:
    """某任务被锁定的阶段号列表（R3 阶段阶梯解锁的判定核心）。

    `stage_scores` 须为该任务**全部保留（live）阶段**的得分表
    （未作答阶段计 0 分，即 stage_scores_by_task 输出的单任务行口径）。

    规则逐级传递：第一个保留阶段（"基础"）永不锁；其后每个阶段，
    只要它之前最近的**未锁**保留阶段得分 < PASS_SCORE 就被锁——
    基础没过则进阶、挑战全锁，不会因为中间某段恰好高分而跳级解锁。
    `pack` 参数保留以对齐解锁引擎签名（判定本身只依赖阶段得分表）。
    """
    locked: List[int] = []
    prev_score: Optional[int] = None  # 之前最近的未锁保留阶段得分
    for no in sorted(stage_scores or {}):
        if prev_score is not None and prev_score < PASS_SCORE:
            locked.append(no)
        else:
            prev_score = int(stage_scores.get(no, 0) or 0)
    return locked


def level_progress(pack: SubjectPack, completed: Iterable[str]) -> Dict[str, Any]:
    done = set(completed)
    levels = []
    for lv in pack.levels:
        ids = [t.id for t in lv.tasks]
        n = sum(1 for i in ids if i in done)
        levels.append(
            {
                "lv": lv.lv,
                "title": lv.title,
                "goal": lv.goal,
                "total": len(ids),
                "completed": n,
                "percent": int(round(n / len(ids) * 100)) if ids else 0,
                "unlocked": n == len(ids),
            }
        )
    total_tasks = len(pack.all_tasks())
    done_all = len([t for t in pack.all_tasks() if t.id in done])
    return {
        "levels": levels,
        "tasks_total": total_tasks,
        "tasks_completed": done_all,
        "percent": int(round(done_all / total_tasks * 100)) if total_tasks else 0,
    }


def total_stars(pack: SubjectPack, completed: Iterable[str], task_scores: Dict[str, float]) -> int:
    """已获得的**星级**合计（每任务按得分折算，上限为该关星级）。

    注意与 `total_reward_score` 区分：
    - 本函数是游戏化展示用的"星"
    - `total_reward_score` 是排行榜用的累计积分
    """
    done = set(completed)
    stars = 0
    for t in pack.all_tasks():
        if t.id not in done:
            continue
        lv = pack.level_of(t.id)
        max_stars = lv.stars if lv else 1
        stars += stars_for_score(int(task_scores.get(t.id, 0)), max_stars)
    return stars


def max_stars(pack: SubjectPack) -> int:
    """全部任务拿满时的星级合计。"""
    return sum((pack.level_of(t.id).stars if pack.level_of(t.id) else 1) for t in pack.all_tasks())


def total_reward_score(
    pack: SubjectPack, completed: Iterable[str], task_scores: Dict[str, float]
) -> int:
    """累计积分（排行榜口径，与原系统 user.stars 一致）。

    任务得分 × 该任务奖励总分 / 100，四舍五入。
    """
    done = set(completed)
    score = 0.0
    for t in pack.all_tasks():
        if t.id not in done:
            continue
        rate = min(float(task_scores.get(t.id, 0)), 100.0) / 100.0
        score += rate * t.reward.total
    return int(round(score))
