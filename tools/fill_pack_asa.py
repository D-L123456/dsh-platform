"""补齐 asa（数据结构）学科包内容。

原来是个空骨架：0 关卡、0 知识点、0 维度、0 5C、0 题目，学生选了进去什么都看不到。
这里补成「可教学的最小完整课程」：5 关 10 任务、12 知识点、5 个能力维度、5 条 5C 目标、
每个任务 1 道基础单选题（保证能通关，老师后续可继续加题）。

用法：python tools/fill_pack_asa.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

PACK = ROOT / "packs" / "asa.yaml"

NODES = [
    ("k-array", "数组与顺序存储", "用连续内存存放同类型元素，支持 O(1) 随机访问"),
    ("k-linked-list", "链表与链式存储", "节点通过指针相连，插入删除 O(1)、查找 O(n)"),
    ("k-stack", "栈", "后进先出（LIFO），用于括号匹配、表达式求值、函数调用"),
    ("k-queue", "队列", "先进先出（FIFO），用于任务调度、广度优先搜索"),
    ("k-string", "字符串", "字符序列，模式匹配是核心问题"),
    ("k-tree", "树的基本概念", "层次结构：根、叶子、深度、度"),
    ("k-binary-tree", "二叉树与遍历", "前序 / 中序 / 后序 / 层序遍历"),
    ("k-bst", "二叉搜索树", "左小右大，平均查找 O(log n)"),
    ("k-heap", "堆与优先队列", "完全二叉树，堆顶最值，插入与取顶 O(log n)"),
    ("k-graph", "图与图的遍历", "邻接矩阵 / 邻接表，DFS 与 BFS"),
    ("k-hash", "哈希表", "键映射到桶，平均 O(1) 查找，需处理冲突"),
    ("k-complexity", "复杂度分析", "时间与空间复杂度的大 O 表示及常见量级"),
]

LEVELS = [
    {
        "lv": 1, "title": "线性结构", "stars": 1,
        "goal": "理解顺序存储与链式存储的差别，能按场景选型",
        "tasks": [
            ("1.1", "数组与随机访问", "掌握下标访问、越界判断与插入删除的代价", ["k-array"]),
            ("1.2", "链表与指针操作", "画出插入删除的指针变化，理解为何查找是 O(n)", ["k-linked-list"]),
        ],
    },
    {
        "lv": 2, "title": "栈与队列", "stars": 2,
        "goal": "用受限的线性结构解决实际问题",
        "tasks": [
            ("2.1", "栈及其应用", "括号匹配、后缀表达式求值、递归转迭代", ["k-stack"]),
            ("2.2", "队列与循环队列", "先进先出、循环队列的队满判断", ["k-queue"]),
        ],
    },
    {
        "lv": 3, "title": "树结构", "stars": 3,
        "goal": "掌握二叉树的遍历与有序结构的维护",
        "tasks": [
            ("3.1", "二叉树与四种遍历", "前序 / 中序 / 后序 / 层序的访问顺序", ["k-tree", "k-binary-tree"]),
            ("3.2", "二叉搜索树与堆", "有序查找与优先队列的实现思路", ["k-bst", "k-heap"]),
        ],
    },
    {
        "lv": 4, "title": "图与查找", "stars": 4,
        "goal": "能表示图并做遍历，理解哈希的均摊代价",
        "tasks": [
            ("4.1", "图的存储与遍历", "邻接矩阵 vs 邻接表，DFS 与 BFS 的适用场景", ["k-graph"]),
            ("4.2", "哈希表与冲突处理", "哈希函数、开放寻址、链地址法", ["k-hash"]),
        ],
    },
    {
        "lv": 5, "title": "综合与选型", "stars": 5,
        "goal": "面对实际问题能说清用什么结构、为什么、代价多少",
        "tasks": [
            ("5.1", "排序算法比较", "比较插入 / 归并 / 快排的时间、空间与稳定性", ["k-array", "k-complexity"]),
            ("5.2", "复杂度分析与结构选型", "用大 O 估算并据此选型", ["k-complexity"]),
        ],
    },
]

DIMS = [
    {"id": "storage", "name": "存储结构理解", "desc": "能说清顺序 / 链式 / 树 / 图的物理组织方式", "color": "#0E7490"},
    {"id": "operation", "name": "操作实现", "desc": "能手写插入、删除、遍历的核心步骤", "color": "#14B8A6"},
    {"id": "complexity", "name": "复杂度分析", "desc": "能给出时间 / 空间复杂度并解释来源", "color": "#E8A317"},
    {"id": "design", "name": "结构选型", "desc": "能根据读写比例与数据规模选择结构", "color": "#7C6CF6"},
    {"id": "robustness", "name": "边界与健壮性", "desc": "处理空结构、越界、重复键等边界情况", "color": "#059669"},
]

OUTCOMES = [
    ("c-1", "course", "掌握常用数据结构的原理与实现",
     "能说明线性表、栈、队列、树、图的组织方式与典型操作",
     "数据结构课程核心", {"storage": 60, "operation": 60}),
    ("c-2", "competition", "具备程序设计竞赛的基础能力",
     "能在限时内选用合适结构完成入门级算法题",
     "蓝桥杯 / ACM 入门", {"complexity": 55, "design": 50}),
    ("c-3", "certificate", "覆盖计算机等级考试与软考的数据结构考点",
     "能应对线性表、树、查找、排序的客观题与简答题",
     "全国计算机等级考试二级", {"storage": 55, "complexity": 55}),
    ("c-4", "research", "理解算法复杂度的分析范式",
     "能对给定代码做复杂度估算并指出瓶颈",
     "算法分析基础", {"complexity": 65}),
    ("c-5", "position", "满足后端与算法岗位的基础要求",
     "能在面试中讲清哈希、树、排序的取舍",
     "后端开发 / 算法工程岗", {"design": 55, "robustness": 50}),
]

QUESTIONS = {
    "1.1": ("数组按下标访问的时间复杂度是：",
            ["O(1)", "O(log n)", "O(n)", "O(n log n)"], 0,
            "数组元素在内存中连续存放，地址可由首地址加下标乘元素大小直接算出。",
            {"storage": 0.6, "complexity": 0.4}),
    "1.2": ("单链表中查找某个值的时间复杂度是：",
            ["O(1)", "O(log n)", "O(n)", "O(n²)"], 2,
            "链表不支持随机访问，必须从头结点逐个比较，最坏要走完整个链表。",
            {"storage": 0.5, "operation": 0.5}),
    "2.1": ("以下场景最适合用栈的是：",
            ["任务排队等待处理", "括号匹配检查", "按优先级取最小元素", "图的广度优先遍历"], 1,
            "括号匹配要求最近打开的括号最先闭合，正好是后进先出。",
            {"operation": 0.6, "design": 0.4}),
    "2.2": ("循环队列中判断队满通常需要：",
            ["只比较 front 与 rear 是否相等", "牺牲一个空位或额外记录元素个数",
             "每次入队都重新分配空间", "用链表代替数组"], 1,
            "front 等于 rear 同时表示空和满，所以要牺牲一个位置或用计数器区分。",
            {"operation": 0.5, "robustness": 0.5}),
    "3.1": ("对二叉搜索树做中序遍历，得到的序列是：",
            ["随机的", "递增有序的", "递减有序的", "层次有序的"], 1,
            "中序是左-根-右，而二叉搜索树满足左小右大，因此输出递增。",
            {"storage": 0.5, "operation": 0.5}),
    "3.2": ("堆这种结构最适合解决的问题是：",
            ["快速查找任意元素", "反复取出最大或最小元素", "范围查询", "字符串匹配"], 1,
            "堆只保证堆顶是最值，取顶 O(1)、调整 O(log n)，正适合优先队列。",
            {"design": 0.6, "complexity": 0.4}),
    "4.1": ("稀疏图更适合用哪种方式存储？",
            ["邻接矩阵", "邻接表", "完全二叉树", "哈希表"], 1,
            "邻接矩阵的空间是 O(n²)，稀疏图边少，用邻接表只需 O(n+e)。",
            {"storage": 0.6, "design": 0.4}),
    "4.2": ("哈希表在理想情况下查找的时间复杂度是：",
            ["O(1)", "O(log n)", "O(n)", "O(n log n)"], 0,
            "哈希函数直接把键映射到桶，冲突不严重时均摊 O(1)。",
            {"complexity": 0.6, "storage": 0.4}),
    "5.1": ("关于快速排序，下列说法正确的是：",
            ["是稳定排序", "最坏时间复杂度 O(n²)", "空间复杂度 O(n)", "只能排整数"], 1,
            "快排在近乎有序且基准选得差时退化为 O(n²)；它不稳定，平均额外空间 O(log n)。",
            {"complexity": 0.6, "design": 0.4}),
    "5.2": ("需要频繁插入删除、且很少随机访问时，优先选择：",
            ["数组", "链表", "静态哈希表", "邻接矩阵"], 1,
            "链表插入删除只需改指针 O(1)，代价是不支持 O(1) 随机访问。",
            {"design": 0.7, "storage": 0.3}),
}


def build_stage(task_id: str) -> dict:
    stem, options, answer, explain, _w = QUESTIONS[task_id]
    return {
        "stage": 0,
        "title": "基础",
        "description": "",
        "items": [{
            "id": task_id + "-0-1",
            "type": "choice",
            "title": "单选题",
            "points": 100,
            "payload": {"stem": stem, "options": options, "answer": answer, "explain": explain},
            "tags": [],
            "draft": False,
        }],
    }


def main() -> int:
    raw = yaml.safe_load(PACK.read_text(encoding="utf-8"))

    raw["course"]["direction"] = "计算机"
    raw["course"]["description"] = (
        "从线性表到树、图与哈希，讲清每种数据结构的存储方式、典型操作与复杂度代价，"
        "并训练面对问题如何选型的判断力。"
    )
    raw["course"]["term"] = "大一下学期"
    raw["course"]["tags"] = ["数据结构", "算法基础", "计算机"]

    raw["knowledge"]["nodes"] = [
        {"id": nid, "name": name, "description": desc,
         "level": 1, "stars": 2, "prerequisite": None,
         "content": "", "goal": "", "resources": []}
        for nid, name, desc in NODES
    ]
    raw["knowledge"]["edges"] = []
    raw["knowledge"]["task_node_map"] = {
        t_id: nodes for lv in LEVELS for (t_id, _n, _d, nodes) in lv["tasks"]
    }

    raw["levels"] = [
        {
            "lv": lv["lv"], "title": lv["title"], "stars": lv["stars"],
            "bg": "", "goal": lv["goal"],
            "tasks": [
                {
                    "id": tid, "name": tname, "description": tdesc,
                    "reward": {"base": 100 + (lv["lv"] - 1) * 20, "bonus": 0},
                    "estimate_minutes": 12 + lv["lv"] * 3,
                    "knowledge_nodes": nodes,
                }
                for (tid, tname, tdesc, nodes) in lv["tasks"]
            ],
        }
        for lv in LEVELS
    ]

    raw["ability_dims"] = DIMS
    raw["task_ability"] = {t: w for t, (_s, _o, _a, _e, w) in QUESTIONS.items()}
    raw["outcomes"] = [
        {"id": oid, "category": cat, "title": title, "desc": desc,
         "meta": meta, "requirements": req, "weights": {}}
        for oid, cat, title, desc, meta, req in OUTCOMES
    ]
    raw["stages"] = {t: [build_stage(t)] for t in QUESTIONS}

    header = (
        "# 学科包：数据结构（asa）\n"
        "# 由 DSH 学科通用平台管理；可视化编辑请使用老师后台，勿手工破坏结构。\n\n"
    )
    PACK.write_text(header + yaml.safe_dump(raw, allow_unicode=True, sort_keys=False, width=120),
                    encoding="utf-8")

    from app.schemas.pack import SubjectPack

    pack = SubjectPack.model_validate(yaml.safe_load(PACK.read_text(encoding="utf-8")))
    items = sum(len(s.items) for v in pack.stages.values() for s in v)
    print(f"asa 已写入：关卡 {len(pack.levels)} / 任务 {len(pack.all_tasks())} / "
          f"知识点 {len(pack.knowledge.nodes)} / 维度 {len(pack.ability_dims)} / "
          f"5C {len(pack.outcomes)} / 题目 {items}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
