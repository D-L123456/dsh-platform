"""把从旧系统提取的 JSON 内容，转换成学科包 YAML。

用法::

    python tools/build_database_pack.py

输入： packs/_extracted.json         （tools/extract_pack.mjs 产出）
可选： packs/_stages_extra.json      （从 Vue 组件提取的 stage 0/1，由子智能体产出）
输出： packs/database.yaml
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402

from app.schemas.pack import (  # noqa: E402
    AbilityDim,
    CategoryMeta,
    CourseMeta,
    EnvTemplate,
    KnowledgeEdge,
    KnowledgeGraph,
    KnowledgeNode,
    KnowledgeResource,
    OutcomeItem,
    PackLevel,
    PackTask,
    Provenance,
    QuestionItem,
    StageDef,
    SubjectPack,
    TaskReward,
    ThemeConfig,
    AgentConfig,
)

PACKS = ROOT / "packs"

# 旧系统用中文 '封装' 当维度 id，违反 ascii 规范 —— 迁移时改名
DIM_ID_MAP = {"封装": "encapsulation"}

CATEGORY_ORDER = ["course", "competition", "certificate", "research", "position"]


def map_dim(dim_id: str) -> str:
    return DIM_ID_MAP.get(dim_id, dim_id)


def remap_keys(d: Dict[str, Any]) -> Dict[str, Any]:
    return {map_dim(k): v for k, v in (d or {}).items()}


def main() -> int:
    ex = json.loads((PACKS / "_extracted.json").read_text(encoding="utf-8"))
    exp = ex["expData.ts"]
    career = ex["careerData.ts"]
    answers = ex["challengeAnswers.ts"]
    mmd = ex["mindmap.ts"]["MMD"]
    badges = ex["badges.ts"]["BADGES"]
    abilities_3d = ex["knowledgeGraph.ts"]["ABILITIES"]
    task_detail = ex["taskDetail.ts"]["TASK_DETAIL"]
    node_info = ex["nodeInfo.ts"]["NODE_INFO"]

    # ---------- 课程 ----------
    course = CourseMeta(
        id="database",
        name="数据库原理与应用",
        direction="数据库开发",
        description="以银行业务系统为主线，从建库建表到性能调优的数据库闯关实训",
        theme=ThemeConfig(primary="#0052FF", secondary="#4D7CFF", accent="#F59E0B", background="#050912"),
        tags=["数据库", "openGauss", "SQL", "银行实训"],
    )

    # ---------- 关卡 ----------
    rewards = exp["TASK_REWARDS"]
    detail_map = task_detail
    levels: List[PackLevel] = []
    badge_by_lv = {1: "badge1.jpg", 2: "badge2.jpg", 3: "badge3.jpg", 4: "badge4.jpg", 5: "badge5.jpg"}
    for lv in exp["EXP_DATA"]:
        tasks = []
        for t in lv["tasks"]:
            rw = rewards.get(t["id"], {"base": 100, "bonus": 0})
            d = detail_map.get(t["id"], {}) or {}
            tasks.append(
                PackTask(
                    id=t["id"],
                    name=t["name"],
                    description=d.get("desc", ""),
                    reward=TaskReward(base=int(rw.get("base", 100)), bonus=int(rw.get("bonus", 0))),
                )
            )
        levels.append(
            PackLevel(
                lv=lv["lv"],
                title=lv["title"],
                stars=lv["stars"],
                bg=lv["bg"],
                goal=lv["goal"],
                badge=f"/assets/badges/{badge_by_lv.get(lv['lv'], '')}",
                tasks=tasks,
            )
        )

    # ---------- 能力维度 ----------
    dims = [
        AbilityDim(id=map_dim(d["id"]), name=d["name"], desc="")
        for d in exp["RADAR_DIMS"]
    ]
    # 用 nodeInfo 里的能力描述补全 desc（MMD 的 8 个 branch 与 RADAR_DIMS 不完全对应，用 3D 星系的 label 兜底）
    for d in dims:
        for a in abilities_3d:
            if a.get("label") and d.name in ("业务封装",) and "封装" in a["label"]:
                d.desc = a["label"]
                break

    # ---------- 任务 × 能力权重 ----------
    task_ability = {tid: remap_keys(w) for tid, w in exp["TASK_DIM_WEIGHTS"].items()}

    # ---------- 5C 目标库 ----------
    cat_meta: Dict[str, CategoryMeta] = {}
    for k, v in career["CATEGORY_INFO"].items():
        cat_meta[k] = CategoryMeta(label=v["label"], icon=v["icon"], color=v["color"], desc=v["desc"])

    outcomes = []
    for it in career["CAREER_ITEMS"]:
        outcomes.append(
            OutcomeItem(
                id=it["id"],
                category=it["category"],
                title=it["title"],
                desc=it.get("desc", ""),
                meta=it.get("meta", ""),
                requirements={map_dim(k): int(v) for k, v in (it.get("requirements") or {}).items()},
                weights={map_dim(k): float(v) for k, v in (it.get("weights") or {}).items()},
                provenance=Provenance(
                    agent="legacy-import",
                    evidence="由原系统 careerData.ts 迁移",
                    confidence="high",
                ),
            )
        )

    # ---------- 知识图谱 ----------
    nodes: List[KnowledgeNode] = []
    edges: List[KnowledgeEdge] = []

    def walk(n: Dict[str, Any], parent: str | None = None, chapter: int | None = None):
        info = node_info.get(n["id"], {}) or {}
        nodes.append(
            KnowledgeNode(
                id=n["id"],
                name=n["name"],
                parent=parent,
                chapter=chapter,
                description=info.get("desc", ""),
                goal=info.get("goal", ""),
            )
        )
        if parent:
            edges.append(KnowledgeEdge(source=parent, target=n["id"], rel="part_of"))
        for c in n.get("children") or []:
            walk(c, n["id"], chapter)

    for i, br in enumerate(mmd["branches"], start=1):
        walk(br, None, i)

    task_node_map = {tid: ids for tid, ids in exp["TASK_SKILL_MAP"].items()}

    # 教材资源（PDF/视频挂到知识点）—— 从原站 /media 路径迁移，只保留结构
    knowledge = KnowledgeGraph(nodes=nodes, edges=edges, task_node_map=task_node_map)

    # ---------- 阶段与题目 ----------
    stages: Dict[str, List[StageDef]] = {}

    # stage 2：引导式 SQL 补全（来自 challengeAnswers.ts）
    for a in answers["CHALLENGE_ANSWERS"]:
        tid = a["taskId"]
        stages.setdefault(tid, []).append(
            StageDef(
                stage=2,
                title=a["title"],
                description="补全 SQL 语句",
                items=[
                    QuestionItem(
                        id=f"{tid}-2-1",
                        type="sql_guide",
                        title=a["title"],
                        payload={
                            "task_title": a["title"],
                            "guide": a["guide"],
                            "answers": [" ".join(a["answer"])] if len(a["answer"]) > 1 else a["answer"],
                            "match_mode": "normalized",
                        },
                    )
                ],
            )
        )

    # stage 0 / 1：从 Vue 组件提取（可选）
    # 支持两种形态：
    #   1) 单题： {stage, title, type, payload}
    #   2) 多题： {stage, title, items: [{id, type, title, payload}, ...]}
    extra_path = PACKS / "_stages_extra.json"
    extra_stats = 0
    extra_items = 0
    if extra_path.exists():
        extra = json.loads(extra_path.read_text(encoding="utf-8"))
        for tid, sts in extra.items():
            for st in sts:
                idx = int(st.get("stage", 0))
                if any(s.stage == idx for s in stages.get(tid, [])):
                    continue  # 已有（如 stage 2）不覆盖

                raw_items = st.get("items")
                if raw_items:
                    items = [
                        QuestionItem(
                            id=it.get("id") or f"{tid}-{idx}-{k + 1}",
                            type=it["type"],
                            title=it.get("title", ""),
                            payload=it.get("payload") or {},
                        )
                        for k, it in enumerate(raw_items)
                    ]
                    extra_items += len(items)
                else:
                    items = [
                        QuestionItem(
                            id=f"{tid}-{idx}-1",
                            type=st["type"],
                            title=st.get("title", ""),
                            payload=st.get("payload") or {},
                        )
                    ]
                    extra_items += 1

                stages.setdefault(tid, []).append(
                    StageDef(
                        stage=idx,
                        title=st.get("title", ""),
                        description=st.get("description", ""),
                        items=items,
                    )
                )
                extra_stats += 1

    # 阶段排序
    for tid in stages:
        stages[tid].sort(key=lambda s: s.stage)

    # ---------- 环境模板 ----------
    env_templates = [
        EnvTemplate(
            id="pg-bank",
            kind="database",
            image="postgres:15",
            language="sql",
            schema_sql="database/bank_schema.sql",
            seed_sql="database/bank_seed.sql",
            description="银行业务示例库（原 bank_schema）",
        )
    ]

    pack = SubjectPack(
        pack_version=1,
        course=course,
        levels=levels,
        ability_dims=dims,
        task_ability=task_ability,
        outcomes=outcomes,
        categories=cat_meta,
        knowledge=knowledge,
        stages=stages,
        env_templates=env_templates,
        agents=AgentConfig(),
    )

    # ---------- 输出 ----------
    out = PACKS / "database.yaml"
    data = pack.model_dump(mode="json", exclude_none=True)
    header = (
        "# 学科包：数据库原理与应用\n"
        "# 由 tools/build_database_pack.py 从旧系统硬编码内容自动迁移生成。\n"
        "# 这是学科通用平台的「学科包」示例 —— 老师可在可视化后台编辑，无需改代码。\n\n"
    )
    out.write_text(
        header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )

    stats = pack.stats()
    print("学科包构建完成 ->", out)
    print(f"  size            : {out.stat().st_size / 1024:.1f} KB")
    for k, v in stats.items():
        print(f"  {k:<20}: {v}")
    print(f"  extra stages    : {extra_stats} (来自 Vue 组件)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
