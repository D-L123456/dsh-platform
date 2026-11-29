"""智能体补「先修关系」：给学科包的知识点补 prerequisite 边。

老师只负责教学内容；"谁该先学谁"属于老师写不动、也不该手写的部分 —— 交给智能体，
但**必须带溯源**（Provenance），并且落盘前过三道校验：节点存在 / 无环 / 不与已有边重复。

用法::

    # 先看建议（默认 dry-run，不落盘）
    python tools/generate_prereqs.py --course database

    # 校验通过后写回 packs/{course}.yaml（PackStore.save 会自动留 .bak 并整体重校验）
    python tools/generate_prereqs.py --course database --apply

设计要点：
  * 只生成 rel="prerequisite" 的边（source 必须先于 target 掌握）；
  * 有向无环是硬约束 —— 逐个加边，加完发现成环就丢弃该边（先修关系成环等于没有先修）；
  * 同一条边已存在（任意 rel）就不重复添加；
  * 每条边写 provenance（agent / researched_at / confidence / evidence），与 5C 条目的规矩一致。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.pack import KnowledgeEdge, Provenance  # noqa: E402
from app.services.llm import LLMUnavailable, get_llm  # noqa: E402
from app.services.packs import PackStore  # noqa: E402

PACKS = ROOT / "packs"
AGENT_NAME = "prereq-agent"

SYSTEM = (
    "你是课程知识图谱专家。你的任务：判断知识点的**先修关系**（学 B 之前必须先掌握 A）。\n"
    "只输出 JSON，不要解释、不要 markdown 代码块。\n"
    "严格要求：\n"
    "1. 只给**真的存在依赖**的边，不要为了连线而连线；宁缺勿滥。\n"
    "2. source 必须先于 target 掌握；绝不能出现环（A→B 与 B→A 只能留一个方向）。\n"
    "3. 只用我给你的节点 id，不要编造 id。\n"
    "4. confidence：high=教科书级硬先修；medium=通常如此；low=弱相关（我会丢掉 low）。\n"
    "5. 清单里只有具体知识点（章节级汇总节点我已过滤掉），不要引用清单之外的 id。\n"
    "6. 课程是按关卡顺序教的：**后面的任务不能是前面任务的先修**；source 所在任务必须不晚于 target 所在任务。\n"
    "输出结构：{\"edges\":[{\"source\":\"1.2\",\"target\":\"1.4\",\"confidence\":\"high\",\"evidence\":\"一句话依据\"}]}"
)


def bootstrap_env() -> None:
    """没读到 LLM_API_KEY 时，显式加载 backend/.env（工具可能从任意 cwd 调用）。"""
    import os
    if os.environ.get("LLM_API_KEY"):
        return
    env = ROOT / "backend" / ".env"
    if not env.is_file():
        return
    for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def has_cycle(adj: Dict[str, Set[str]]) -> bool:
    """有向图判环（迭代式 DFS，颜色标记）。"""
    WHITE, GREY, BLACK = 0, 1, 2
    color: Dict[str, int] = {k: WHITE for k in adj}
    for start in list(adj):
        if color.get(start, WHITE) != WHITE:
            continue
        stack: List[Tuple[str, int]] = [(start, 0)]
        color[start] = GREY
        while stack:
            node, idx = stack.pop()
            outs = list(adj.get(node, ()))
            if idx < len(outs):
                stack.append((node, idx + 1))
                nxt = outs[idx]
                color.setdefault(nxt, WHITE)
                if color[nxt] == GREY:
                    return True
                if color[nxt] == WHITE:
                    color[nxt] = GREY
                    stack.append((nxt, 0))
            else:
                color[node] = BLACK
    return False


def container_nodes(pack: Any) -> Set[str]:
    """有 part_of 子节点的 = 章节级汇总节点，不适合当先修端点。"""
    parents: Set[str] = set()
    for e in pack.knowledge.edges:
        if e.rel == "part_of":
            parents.add(e.source)
    return parents


def task_order(pack: Any) -> Dict[str, int]:
    """任务在课程里的先后顺序（关卡顺序 × 关卡内顺序），用于挡掉"后面的先修前面的"。"""
    order: Dict[str, int] = {}
    i = 0
    for lv in pack.levels:
        for t in lv.tasks or []:
            order[t.id] = i
            i += 1
    return order


def build_prompt(pack: Any) -> str:
    kg = pack.knowledge
    teacher: Dict[str, str] = {}
    for task_id, node_ids in (kg.task_node_map or {}).items():
        for nid in node_ids or []:
            teacher.setdefault(nid, task_id)
    containers = container_nodes(pack)
    lines: List[str] = []
    # 只把"具体可教的知识点"喂给模型：章节级汇总节点干脆不出现在候选清单里，
    # 这样它想选也选不到（上一版只在提示里劝，模型照样选章节节点，落盘时被大批丢弃）。
    for n in kg.nodes:
        if n.id in containers:
            continue
        ctx = ""
        if getattr(n, "parent", None):
            ctx += " parent=" + str(n.parent)
        if getattr(n, "chapter", None):
            ctx += " chapter=" + str(n.chapter)
        t = teacher.get(n.id, "")
        if t:
            ctx += " 任务=" + t

        desc = (n.description or "").strip().replace("\n", " ")
        if len(desc) > 90:
            desc = desc[:90] + "…"
        lines.append("- " + n.id + " 《" + n.name + "》" + ctx + ("：" + desc if desc else ""))
    existing = [
        e.source + "->" + e.target + "(" + e.rel + ")"
        for e in kg.edges
        if e.rel == "prerequisite"
    ]
    return (
        "课程：" + pack.course.name + "（" + (pack.course.direction or "") + "）\n\n"
        "知识点清单（id 《名称》 上下文：说明）：\n" + "\n".join(lines) + "\n\n"
        + ("已有先修边（不要重复）：" + ", ".join(existing) + "\n\n" if existing else "")
        + "请给出先修边（最多 " + str(min(40, max(4, len(kg.nodes) // 2))) + " 条，宁少勿多）。"
    )


def sanitize(
    raw: Any,
    node_ids: Set[str],
    existing: Set[Tuple[str, str]],
    max_edges: int,
    containers: Set[str] | None = None,
    node_task: Dict[str, str] | None = None,
    order: Dict[str, int] | None = None,
    node_chapter: Dict[str, int] | None = None,
) -> Tuple[List[Dict[str, str]], List[str]]:
    """清洗 + 校验：id 合法、非自环、不重复、丢 low、挡章节节点、挡"倒着先修"、无环。"""
    containers = containers or set()
    node_task = node_task or {}
    order = order or {}
    kept: List[Dict[str, str]] = []
    dropped: List[str] = []
    adj: Dict[str, Set[str]] = {}
    for e in (raw.get("edges") or []) if isinstance(raw, dict) else []:
        if not isinstance(e, dict):
            dropped.append("非对象条目")
            continue
        s = str(e.get("source", "")).strip()
        t = str(e.get("target", "")).strip()
        conf = str(e.get("confidence", "medium")).strip().lower()
        ev = str(e.get("evidence", "")).strip().replace("\n", " ")
        tag = s + "->" + t
        if not s or not t:
            dropped.append(tag + "（缺 source/target）")
            continue
        if s == t:
            dropped.append(tag + "（自环）")
            continue
        if s not in node_ids or t not in node_ids:
            dropped.append(tag + "（节点不存在）")
            continue
        if (s, t) in existing:
            dropped.append(tag + "（已存在同名边）")
            continue
        if conf == "low":
            dropped.append(tag + "（confidence=low）")
            continue
        if s in containers or t in containers:
            dropped.append(tag + "（端点是章节级汇总节点）")
            continue
        # 方向检查：优先用章节号（覆盖面最广），章节相同再看任务顺序
        ca, cb = (node_chapter or {}).get(s), (node_chapter or {}).get(t)
        if ca is not None and cb is not None and ca > cb:
            dropped.append(tag + "（章节 " + str(ca) + " 先修章节 " + str(cb) + "，方向反了）")
            continue
        oa, ob = order.get(node_task.get(s, ""), -1), order.get(node_task.get(t, ""), -1)
        if oa >= 0 and ob >= 0 and oa > ob:
            dropped.append(tag + "（后面任务先修前面任务，方向反了）")
            continue
        if len(kept) >= max_edges:
            dropped.append(tag + "（超出上限）")
            continue
        nxt = dict(adj)
        nxt.setdefault(s, set()).add(t)
        if has_cycle(nxt):
            dropped.append(tag + "（会成环）")
            continue
        adj = nxt
        kept.append({"source": s, "target": t, "confidence": conf or "medium", "evidence": ev})
    return kept, dropped


def transitive_reduce(
    edges: List[Dict[str, str]], base: Set[Tuple[str, str]] | None = None
) -> Tuple[List[Dict[str, str]], List[str]]:
    """传递归约：A→B、B→C 都在时，A→C 是冗余的（学生按链子学自然就覆盖了）。
    不做的话会出现"一个基础节点连到十几处"的噪音图（第一版就是这样）。"""
    base = base or set()

    def reachable(src: str, dst: str, adj: Dict[str, Set[str]]) -> bool:
        seen: Set[str] = set()
        stack = [src]
        while stack:
            n = stack.pop()
            for m in adj.get(n, ()):
                if m == dst:
                    return True
                if m not in seen:
                    seen.add(m)
                    stack.append(m)
        return False

    adj: Dict[str, Set[str]] = {}
    for s, t in base:
        adj.setdefault(s, set()).add(t)
    for e in edges:
        adj.setdefault(e["source"], set()).add(e["target"])

    kept: List[Dict[str, str]] = []
    dropped: List[str] = []
    for e in edges:
        s, t = e["source"], e["target"]
        adj[s].discard(t)
        if reachable(s, t, adj):
            dropped.append(s + "->" + t + "（可由其它先修边推导，冗余）")
        else:
            adj[s].add(t)
            kept.append(e)
    return kept, dropped


async def run(args: argparse.Namespace) -> int:
    bootstrap_env()
    store = PackStore(PACKS)
    pack = store.load(args.course)
    kg = pack.knowledge
    node_ids = {n.id for n in kg.nodes}
    if args.reset:
        before = len(kg.edges)
        kg.edges = [
            e for e in kg.edges
            if not (e.rel == "prerequisite" and e.provenance and e.provenance.agent == AGENT_NAME)
        ]
        print("--reset：丢掉本工具生成的 " + str(before - len(kg.edges)) + " 条 prerequisite 边")
    existing = {(e.source, e.target) for e in kg.edges}
    names = {n.id: n.name for n in kg.nodes}

    print("课程 " + args.course + "：节点 " + str(len(kg.nodes)) + "，现有边 " + str(len(kg.edges))
          + "（prerequisite " + str(sum(1 for e in kg.edges if e.rel == "prerequisite")) + "）")

    llm = get_llm()
    if not llm.available:
        print("✗ 未配置 LLM_API_KEY，无法生成。")
        return 2

    prompt = build_prompt(pack)
    try:
        raw = await llm.chat_json(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=4096,
            retries=3,
        )
    except LLMUnavailable as e:
        print("✗ LLM 不可用：" + str(e))
        return 2
    except Exception as e:  # noqa: BLE001
        print("✗ LLM 调用失败：" + type(e).__name__ + " " + str(e)[:300])
        return 2

    node_task: Dict[str, str] = {}
    for task_id, node_ids_ in (kg.task_node_map or {}).items():
        for nid in node_ids_ or []:
            node_task.setdefault(nid, task_id)
    node_chapter: Dict[str, int] = {}
    for n in kg.nodes:
        if isinstance(getattr(n, "chapter", None), int):
            node_chapter[n.id] = n.chapter
    order = task_order(pack)
    kept, dropped = sanitize(
        raw, node_ids, existing, args.max_edges,
        containers=container_nodes(pack), node_task=node_task, order=order,
        node_chapter=node_chapter,
    )
    # 先做"就近"收敛：同一门课里，先修边应该落在相邻任务之间。
    # 不然模型很容易给出一颗"星形"图（一个基础节点连到二十几处），
    # 那样每个任务都被同一个前置卡住，推荐退化成纯线性，图谱也看不出结构。
    conf_rank = {"high": 0, "medium": 1}
    for e in kept:
        e["_dist"] = abs(
            order.get(node_task.get(e["source"], ""), 99) - order.get(node_task.get(e["target"], ""), 99)
        )
        e["_conf"] = conf_rank.get(e["confidence"], 1)
    kept.sort(key=lambda e: (e["_dist"], e["_conf"]))
    out_deg: Dict[str, int] = {}
    limited: List[Dict[str, str]] = []
    for e in kept:
        s = e["source"]
        if out_deg.get(s, 0) >= args.max_out_degree:
            dropped.append(s + "->" + e["target"] + "（同一先修节点的出边超过 "
                           + str(args.max_out_degree) + " 条，选更近的）")
            continue
        out_deg[s] = out_deg.get(s, 0) + 1
        limited.append(e)
    for e in limited:
        e.pop("_dist", None)
        e.pop("_conf", None)
    kept = limited

    kept, redundant = transitive_reduce(
        kept, {(e.source, e.target) for e in kg.edges if e.rel == "prerequisite"}
    )
    dropped.extend(redundant)
    print("\n建议先修边 " + str(len(kept)) + " 条：")
    for e in kept:
        print("  " + e["source"] + " 《" + names.get(e["source"], "?") + "》 -> "
              + e["target"] + " 《" + names.get(e["target"], "?") + "》  [" + e["confidence"] + "] " + e["evidence"][:60])
    if dropped:
        print("\n丢弃 " + str(len(dropped)) + " 条：" + "；".join(dropped[:10]) + ("…" if len(dropped) > 10 else ""))

    if not kept:
        print("\n没有可落盘的边，什么都不做。")
        return 0

    if not args.apply:
        print("\n（dry-run：没有写盘。加 --apply 才会写回 packs/" + args.course + ".yaml）")
        return 0

    today = date.today().isoformat()
    for e in kept:
        kg.edges.append(KnowledgeEdge(
            source=e["source"], target=e["target"], rel="prerequisite",
            provenance=Provenance(
                agent=AGENT_NAME, researched_at=today,
                evidence=e["evidence"], confidence=e["confidence"],
            ),
        ))
    path = store.save(pack, course_id=args.course)
    print("\n✓ 已写入 " + str(path) + "（新增 " + str(len(kept)) + " 条 prerequisite 边，已留 .bak）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="智能体补知识图谱先修关系（默认 dry-run）")
    ap.add_argument("--course", required=True, help="学科包 id，如 database")
    ap.add_argument("--apply", action="store_true", help="校验通过后写回 packs/{course}.yaml")
    ap.add_argument("--max-edges", type=int, default=40, help="最多新增多少条边")
    ap.add_argument("--max-out-degree", type=int, default=3,
                    help="同一个先修知识点最多连出几条边（防止星形图，默认 3）")
    ap.add_argument("--reset", action="store_true",
                    help="先丢掉本工具之前生成的 prerequisite 边（按 provenance.agent 识别）再重生成")
    args = ap.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
