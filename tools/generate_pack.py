"""智能体驱动的学科包生成器。

用法::

    python tools/generate_pack.py --course discrete-math \
        --name 离散数学 --desc "计算机专业基础课" \
        --outcomes packs/_discrete_math_outcomes.json

流程（每一步都有缓存，可中断续跑）::

    A 课程骨架   LLM 生成关卡 / 任务 / 知识点树
    B 能力维度   AbilityAgent 拆维度 + 生成任务权重矩阵   ← 老师写不动
    C 5C 目标    OutcomeAgent 导入调研结果 + 映射门槛权重  ← 老师写不动
    D 题目       ItemAgent 按题型批量出题                 ← 老师只改内容
    E 校验落盘   SubjectPack 校验通过后写 packs/{id}.yaml
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402

from app.schemas.pack import (  # noqa: E402
    AbilityDim,
    AgentConfig,
    CategoryMeta,
    CourseMeta,
    KnowledgeEdge,
    KnowledgeGraph,
    KnowledgeNode,
    OutcomeItem,
    PackLevel,
    PackTask,
    Provenance,
    QuestionItem,
    StageDef,
    SubjectPack,
    TaskReward,
    ThemeConfig,
)
from app.services.agents import AbilityAgent, ItemAgent, OutcomeAgent  # noqa: E402
from app.services.llm import LLMUnavailable, get_llm  # noqa: E402

CACHE = ROOT / "packs" / "_gen_cache"
PACKS = ROOT / "packs"

CATEGORY_META_DEFAULT = {
    "course": CategoryMeta(label="课程", icon="📚", color="#0891b2", desc="进阶课程与学分"),
    "competition": CategoryMeta(label="竞赛", icon="🏆", color="#F59E0B", desc="学科竞赛与获奖"),
    "certificate": CategoryMeta(label="证书", icon="🎖️", color="#A78BFA", desc="职业资格认证"),
    "research": CategoryMeta(label="科研", icon="🔬", color="#34D399", desc="科研项目与论文"),
    "position": CategoryMeta(label="岗位", icon="💼", color="#F87171", desc="岗位匹配与实习"),
}

SKELETON_SYSTEM = """你是一位课程设计专家。请为一门大学课程设计「闯关式」教学结构。
要求：
1. 分成 5 个关卡，体现由浅入深的能力递进。
2. 每个关卡 2~4 个任务，任务名要具体（如"命题符号化"，而不是"第一章"）。
3. 每个关卡要有一个**段位名**（4 字，富有成就感，如"初窥门径""登堂入室"）和一个 goal（一句话说清这一关学到什么）。
4. 知识点树 2~3 层，覆盖该课程的核心内容，节点 id 用 "1"、"1.1"、"1.1.1" 这种层级编号。
5. 每个任务关联 1~3 个知识点 id。
6. 只输出 JSON。"""


def cache_path(stage: str, course_id: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    return CACHE / f"{course_id}.{stage}.json"


def load_cache(stage: str, course_id: str) -> Any:
    p = cache_path(stage, course_id)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def save_cache(stage: str, course_id: str, data: Any) -> None:
    cache_path(stage, course_id).write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


# --------------------------------------------------------------------------
# A 课程骨架
# --------------------------------------------------------------------------

async def gen_skeleton(course_name: str, desc: str, force: bool, course_id: str) -> Dict[str, Any]:
    cached = None if force else load_cache("skeleton", course_id)
    if cached:
        print("  [A] 使用缓存")
        return cached
    llm = get_llm()
    user = f"""【课程】{course_name}
【课程说明】{desc}

请设计该课程的闯关结构。

输出 JSON：
{{
  "levels": [
    {{
      "lv": 1,
      "title": "初窥门径",
      "stars": 1,
      "bg": "linear-gradient(135deg,#0052FF 0%,#4D7CFF 100%)",
      "goal": "一句话说明本关的能力目标",
      "tasks": [{{"id": "1.1", "name": "任务名", "description": "任务说明", "knowledge_nodes": ["1.1"]}}]
    }}
  ],
  "knowledge": {{
    "center": "课程名",
    "branches": [
      {{"id": "1", "name": "能力域名称（动词化）", "children": [
        {{"id": "1.1", "name": "知识点", "children": [{{"id": "1.1.1", "name": "子知识点"}}]}}
      ]}}
    ]
  }},
  "env_templates": [
    {{"id": "none", "kind": "none", "description": "纯理论课，无需实验环境"}}
  ],
  "suggested_item_types": ["choice", "multi_choice", "judge", "fill_blank", "short_answer", "order", "line_match"]
}}"""
    data = await llm.chat_json(
        [{"role": "system", "content": SKELETON_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.4,
        max_tokens=8192,
    )
    save_cache("skeleton", course_id, data)
    return data


# --------------------------------------------------------------------------
# D 题目
# --------------------------------------------------------------------------

async def gen_items_for_task(
    course_name: str,
    task: Dict[str, Any],
    level: Dict[str, Any],
    knowledge_nodes: List[Dict[str, Any]],
    types: List[str],
    per_task: int,
    force: bool,
    course_id: str,
) -> List[Dict[str, Any]]:
    key = f"items.{task['id']}"
    cached = None if force else load_cache(key, course_id)
    if cached:
        print(f"  [D] {task['id']} {task['name']} —— 使用缓存（{len(cached)} 题）")
        return cached

    agent = ItemAgent()
    node_ids = task.get("knowledge_nodes") or []
    by_id = {n["id"]: n for n in knowledge_nodes}
    kp_names = [by_id[i]["name"] for i in node_ids if i in by_id] or [task["name"]]
    kp = "、".join(kp_names)
    kp_desc = "；".join(by_id[i].get("description", "") for i in node_ids if i in by_id and by_id[i].get("description"))

    collected: List[Dict[str, Any]] = []
    # 轮转使用不同题型，让每个任务有多种交互
    for i in range(per_task):
        t = types[i % len(types)]
        try:
            res = await agent.generate_and_validate(
                course_name=course_name,
                knowledge_point=kp,
                knowledge_desc=kp_desc,
                type_id=t,
                count=1,
                difficulty=min(5, max(1, level.get("stars", 3))),
                background=f"本任务属于关卡「{level.get('title')}」，关卡目标：{level.get('goal')}",
                existing_stems=[c.get("title", "") for c in collected],
                extra_hint=f"任务名：{task['name']}。任务说明：{task.get('description','')}",
            )
            for it in res["items"]:
                collected.append(it)
            if res["rejected"]:
                print(f"      ! {t}: {len(res['rejected'])} 题未通过校验，已丢弃")
        except LLMUnavailable as exc:
            print(f"      ! {t} 出题失败：{str(exc)[:120]}")
        except Exception as exc:  # noqa: BLE001
            print(f"      ! {t} 出题异常：{str(exc)[:120]}")

    if collected:
        save_cache(key, course_id, collected)
    print(f"  [D] {task['id']} {task['name']} —— 生成 {len(collected)} 题")
    return collected


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------

async def generate(args) -> int:
    course_id = args.course
    print(f"=== 生成学科包：{args.name}（{course_id}）===\n")

    # A 骨架
    print("[A] 生成课程骨架（关卡 / 任务 / 知识点树）…")
    sk = gen_skeleton(args.name, args.desc, args.force, course_id)
    sk = await sk
    print(f"    关卡 {len(sk.get('levels', []))} 个，知识点分支 {len(sk.get('knowledge', {}).get('branches', []))} 个")

    # 知识点扁平化
    knowledge_nodes: List[Dict[str, Any]] = []
    edges: List[KnowledgeEdge] = []

    def walk(n, parent, chapter):
        knowledge_nodes.append(
            {"id": n["id"], "name": n["name"], "parent": parent, "chapter": chapter}
        )
        if parent:
            edges.append(KnowledgeEdge(source=parent, target=n["id"], rel="part_of"))
        for c in n.get("children") or []:
            walk(c, n["id"], chapter)

    for i, br in enumerate(sk.get("knowledge", {}).get("branches", []), 1):
        walk(br, None, i)
    print(f"    知识点 {len(knowledge_nodes)} 个")

    levels_raw = sk.get("levels", [])
    tasks_flat = [
        {**t, "level_title": lv.get("goal", "")} for lv in levels_raw for t in lv.get("tasks", [])
    ]

    # B 能力维度
    print("\n[B] 能力维度拆分 + 任务权重矩阵（智能体）…")
    dims_raw = None if args.force else load_cache("dims", course_id)
    if dims_raw:
        print("    使用缓存")
    else:
        agent = AbilityAgent()
        # 需要 stages 以生成有信息量的权重 —— 此时还没有题目，用任务描述代替
        pseudo_stages = {
            t["id"]: [{"items": [{"payload": {"stem": f"{t['name']}：{t.get('description','')}"}}]}]
            for t in tasks_flat
        }
        dims_raw = await agent.split_dims(
            args.name, args.desc, knowledge_nodes, tasks_flat, pseudo_stages,
            max_dims=args.max_dims,
        )
        save_cache("dims", course_id, dims_raw)
    print(f"    能力维度 {len(dims_raw)} 个：")
    for d in dims_raw:
        print(f"      - {d['id']:<16} {d['name']}")

    # C 5C 目标
    print("\n[C] 5C（课赛证研岗）目标库…")
    outcomes_raw = None if args.force else load_cache("outcomes", course_id)
    if outcomes_raw:
        print("    使用缓存")
    else:
        oagent = OutcomeAgent()
        src = Path(args.outcomes) if args.outcomes else None
        if src and src.exists():
            payload = json.loads(src.read_text(encoding="utf-8"))
            imported = oagent.import_items(
                args.name, payload.get("items", []), allowed_dims=[d["id"] for d in dims_raw]
            )
            print(f"    导入 {len(imported['items'])} 条（丢弃 {len(imported['dropped'])} 条）")
            for d in imported["dropped"][:5]:
                print(f"      ! 丢弃：{d['title']} — {d['reason']}")
            items = imported["items"]
        else:
            print("    未提供调研文件，改为联网探查…")
            res = await oagent.research(
                args.name, dims=dims_raw, audience=args.audience,
                min_per_category=args.min_per_category,
            )
            items = res["items"]
            print(f"    探查到 {len(items)} 条")

        print("    映射能力门槛与权重（智能体）…")
        # 理论上限：所有任务满分时各维度都是 100，所以上限即 100
        max_dim = {d["id"]: 100 for d in dims_raw}
        mapped = await oagent.map_requirements(args.name, items, dims_raw, max_dim_score=max_dim)
        report = oagent.validate_outcomes(mapped, max_dim, dims_raw)
        if not report["ok"]:
            print(f"    ! 校验问题：死条目 {len(report['dead_items'])}，不可达 {len(report['unreachable'])}")
            for u in report["unreachable"][:5]:
                print(f"      - {u['title']} 需要 {u['dim_name']}>={u['required']}，但上限 {u['max_reachable']}")
        outcomes_raw = mapped
        save_cache("outcomes", course_id, outcomes_raw)
    from collections import Counter

    print(f"    5C 条目 {len(outcomes_raw)} 条：{dict(Counter(o['category'] for o in outcomes_raw))}")

    # D 题目
    print("\n[D] 逐任务出题（智能体）…")
    types = args.item_types.split(",") if args.item_types else sk.get("suggested_item_types") or ["choice"]
    stages: Dict[str, List[StageDef]] = {}
    total_items = 0
    for lv in levels_raw:
        for t in lv.get("tasks", []):
            items_raw = await gen_items_for_task(
                args.name, t, lv, knowledge_nodes, types, args.items_per_task,
                args.force, course_id,
            )
            if not items_raw:
                continue
            qitems = []
            for k, it in enumerate(items_raw):
                qitems.append(
                    QuestionItem(
                        id=f"{t['id']}-0-{k + 1}",
                        type=it["type"],
                        title=it.get("title", ""),
                        payload=it.get("payload") or {},
                        generated_by="item-agent",
                    )
                )
            stages[t["id"]] = [StageDef(stage=0, title=f"{t['name']} 练习", items=qitems)]
            total_items += len(qitems)
    print(f"    共生成 {total_items} 道题，覆盖 {len(stages)} 个任务")

    # E 组装与落盘
    print("\n[E] 校验并落盘…")
    levels = []
    for lv in levels_raw:
        tasks = [
            PackTask(
                id=t["id"],
                name=t["name"],
                description=t.get("description", ""),
                reward=TaskReward(base=100, bonus=20),
                knowledge_nodes=t.get("knowledge_nodes") or [],
            )
            for t in lv.get("tasks", [])
        ]
        levels.append(
            PackLevel(
                lv=lv["lv"], title=lv.get("title", f"第{lv['lv']}关"),
                stars=lv.get("stars", lv["lv"]), bg=lv.get("bg", ""),
                goal=lv.get("goal", ""), tasks=tasks,
            )
        )

    dims = [AbilityDim(**{k: v for k, v in d.items() if k in {"id", "name", "desc", "generated_by"}}) for d in dims_raw]

    # 任务权重：用真实题目再算一次（信息更充分）
    print("    用真实题目重新生成任务权重…")
    weights_path = cache_path("weights", course_id)
    real_stages = {tid: [s.model_dump() for s in sts] for tid, sts in stages.items()}
    if weights_path.exists() and not args.force:
        task_ability = json.loads(weights_path.read_text(encoding="utf-8"))
        print("    使用缓存")
    else:
        agent = AbilityAgent()
        task_ability = await agent.assign_weights(args.name, dims_raw, tasks_flat, real_stages)
        save_cache("weights", course_id, task_ability)
    print(f"    覆盖 {len(task_ability)}/{len(tasks_flat)} 个任务")

    outcomes = []
    for o in outcomes_raw:
        outcomes.append(
            OutcomeItem(
                id=o["id"], category=o["category"], title=o["title"],
                desc=o.get("desc", ""), meta=o.get("meta", ""),
                requirements=o.get("requirements") or {},
                weights=o.get("weights") or {},
                provenance=Provenance(
                    agent="outcome-agent",
                    researched_at=o.get("research_date", ""),
                    source_urls=o.get("source_urls") or [],
                    evidence=o.get("evidence", ""),
                    confidence=o.get("confidence", "medium"),
                ),
            )
        )

    env_templates_raw = sk.get("env_templates") or [{"id": "none", "kind": "none"}]
    from app.schemas.pack import EnvTemplate

    envs = []
    for e in env_templates_raw:
        envs.append(
            EnvTemplate(
                id=e.get("id", "none"),
                kind=e.get("kind", "none"),
                image=e.get("image", ""),
                language=e.get("language", ""),
                schema_sql=e.get("schema_sql"),
                seed_sql=e.get("seed_sql"),
                packages=e.get("packages") or [],
                description=e.get("description", ""),
            )
        )

    pack = SubjectPack(
        pack_version=1,
        course=CourseMeta(
            id=course_id, name=args.name, direction=args.direction or "",
            description=args.desc, theme=ThemeConfig(),
            tags=[args.name, "智能体生成"],
        ),
        levels=levels,
        ability_dims=dims,
        task_ability=task_ability,
        outcomes=outcomes,
        categories=CATEGORY_META_DEFAULT,
        knowledge=KnowledgeGraph(nodes=[KnowledgeNode(**n) for n in knowledge_nodes], edges=edges,
                                 task_node_map={t["id"]: t.get("knowledge_nodes") or [] for t in tasks_flat}),
        stages=stages,
        env_templates=envs,
        agents=AgentConfig(min_outcomes_per_category=args.min_per_category, audience=args.audience),
    )

    out = PACKS / f"{course_id}.yaml"
    data = pack.model_dump(mode="json", exclude_none=True)
    header = (
        f"# 学科包：{args.name}（{course_id}）\n"
        "# 由 tools/generate_pack.py 通过智能体自动生成：\n"
        "#   关卡/任务/知识点 ← LLM 生成\n"
        "#   能力维度、任务权重 ← AbilityAgent\n"
        "#   5C 目标库（含来源 URL） ← OutcomeAgent\n"
        "#   题目 ← ItemAgent\n"
        "# 老师可在可视化后台审核与修改，无需改代码。\n\n"
    )
    out.write_text(header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")

    print(f"\n✅ 已生成 {out}（{out.stat().st_size / 1024:.1f} KB）")
    for k, v in pack.stats().items():
        print(f"   {k:<20}: {v}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--course", required=True, help="学科包 id（ascii）")
    ap.add_argument("--name", required=True, help="课程名")
    ap.add_argument("--desc", default="", help="课程说明")
    ap.add_argument("--direction", default="", help="专业方向")
    ap.add_argument("--outcomes", default="", help="已调研好的 5C JSON 文件（不提供则联网探查）")
    ap.add_argument("--item-types", default="", help="出题使用的题型，逗号分隔")
    ap.add_argument("--items-per-task", type=int, default=3)
    ap.add_argument("--max-dims", type=int, default=6)
    ap.add_argument("--min-per-category", type=int, default=4)
    ap.add_argument("--audience", default="本科生")
    ap.add_argument("--force", action="store_true", help="忽略缓存全部重跑")
    args = ap.parse_args()
    return asyncio.run(generate(args))


if __name__ == "__main__":
    raise SystemExit(main())
