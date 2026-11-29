"""补齐 shuxue（高中数学）与 suanfa（算法）两个学科包。

- shuxue：原只有 2 关 3 个占位任务（任务一/任务二/任务三），无知识点、无维度、无 5C、无题目。
  补成 4 关 8 任务，定位与 math-g1（必修一的集合与函数）错开，覆盖三角、数列、立体几何、概率统计。
- suanfa：已有 5 个能力维度和 1.1 的 7 道题，缺知识点和 5C，且 1.2 / 2.1 没有题目（永远无法通关）。
  保留原任务 id 与已有题目，补知识点、5C，并为每个任务补齐基础题，再扩 3 个进阶任务。

用法：python tools/fill_pack_math_algo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


# ==========================================================================
# shuxue
# ==========================================================================
SHUXUE_NODES = [
    ("k-trig", "三角函数", "正弦/余弦/正切的图像、周期与最值"),
    ("k-trig-id", "三角恒等变换", "和差角、二倍角、辅助角公式"),
    ("k-vector", "平面向量", "向量的线性运算、数量积与坐标表示"),
    ("k-seq", "等差与等比数列", "通项公式、前 n 项和、基本性质"),
    ("k-seq-sum", "数列求和与递推", "错位相减、裂项相消、递推转通项"),
    ("k-perm", "排列组合与二项式", "计数原理、排列组合、二项展开"),
    ("k-prob", "概率", "古典概型、条件概率、独立事件"),
    ("k-stat", "统计与数据推断", "抽样、频率分布、均值方差、回归"),
    ("k-solid", "空间几何体", "棱柱棱锥球的结构、表面积与体积"),
    ("k-line-plane", "空间点线面关系", "平行与垂直的判定和性质"),
    ("k-conic", "圆锥曲线", "椭圆/双曲线/抛物线的方程与性质"),
    ("k-inequality", "不等式", "一元二次、基本不等式及其应用"),
]

SHUXUE_LEVELS = [
    {
        "lv": 1, "title": "三角与向量", "stars": 1,
        "goal": "掌握三角函数的图像性质与向量的基本运算",
        "tasks": [
            ("1.1", "三角函数图像与性质", "周期、单调区间、最值点的求法", ["k-trig"]),
            ("1.2", "三角恒等变换与向量", "用公式化简求值，用坐标做向量运算", ["k-trig-id", "k-vector"]),
        ],
    },
    {
        "lv": 2, "title": "数列", "stars": 2,
        "goal": "能求通项与前 n 项和，处理常见递推",
        "tasks": [
            ("2.1", "等差与等比数列", "通项公式与前 n 项和公式的应用", ["k-seq"]),
            ("2.2", "数列求和与递推", "错位相减、裂项相消、递推转通项", ["k-seq-sum"]),
        ],
    },
    {
        "lv": 3, "title": "立体与解析几何", "stars": 3,
        "goal": "建立空间想象能力，掌握圆锥曲线的标准方程",
        "tasks": [
            ("3.1", "空间几何体与点线面", "体积表面积计算、平行垂直的判定", ["k-solid", "k-line-plane"]),
            ("3.2", "圆锥曲线", "椭圆、双曲线、抛物线的方程与几何性质", ["k-conic"]),
        ],
    },
    {
        "lv": 4, "title": "概率与统计", "stars": 4,
        "goal": "用计数与概率模型描述随机现象，读懂数据",
        "tasks": [
            ("4.1", "排列组合与概率", "计数原理、古典概型、独立事件", ["k-perm", "k-prob"]),
            ("4.2", "统计与不等式", "用统计量描述数据，用不等式求最值", ["k-stat", "k-inequality"]),
        ],
    },
]

SHUXUE_DIMS = [
    {"id": "compute", "name": "运算能力", "desc": "公式变形与数值计算的准确性", "color": "#0E7490"},
    {"id": "reason", "name": "推理论证", "desc": "能写出完整的证明与推导链条", "color": "#14B8A6"},
    {"id": "space", "name": "空间想象", "desc": "能在脑内还原立体图形与位置关系", "color": "#E8A317"},
    {"id": "model", "name": "数学建模", "desc": "把实际问题抽象为函数/数列/概率模型", "color": "#7C6CF6"},
    {"id": "data", "name": "数据分析", "desc": "读懂统计图表并做出合理推断", "color": "#059669"},
]

SHUXUE_OUTCOMES = [
    ("c-1", "course", "完成高中数学核心模块的学习",
     "能独立解决三角、数列、立体几何、概率统计的常规题",
     "高中数学课程标准", {"compute": 60, "reason": 60}),
    ("c-2", "competition", "具备数学竞赛的基础解题能力",
     "能处理联赛一试难度的三角与数列问题",
     "全国高中数学联赛（一试）", {"reason": 60, "model": 50}),
    ("c-3", "certificate", "覆盖高考数学的主干考点",
     "在模拟卷中稳定拿到主干题型的分数",
     "高考数学", {"compute": 65, "space": 55}),
    ("c-4", "research", "理解数学建模的基本流程",
     "能把现实问题转化为可求解的数学模型并说明假设",
     "数学建模入门", {"model": 65}),
    ("c-5", "position", "满足数据分析相关岗位的数学基础",
     "能读懂统计口径并用数据支持结论",
     "数据分析 / 量化研究", {"data": 60, "compute": 50}),
]

SHUXUE_QUESTIONS = {
    "1.1": ("函数 y = sin x 的最小正周期是：",
            ["π/2", "π", "2π", "4π"], 2,
            "sin x 的周期是 2π；图像上相邻两个最高点之间的距离就是一个周期。",
            {"compute": 0.6, "reason": 0.4}),
    "1.2": ("已知向量 a=(1,2)，b=(3,4)，则 a·b 等于：",
            ["7", "10", "11", "14"], 2,
            "数量积按坐标计算：1×3 + 2×4 = 3 + 8 = 11。",
            {"compute": 0.7, "reason": 0.3}),
    "2.1": ("等差数列首项为 2、公差为 3，则第 10 项是：",
            ["27", "29", "30", "32"], 1,
            "a₁₀ = a₁ + 9d = 2 + 27 = 29。",
            {"compute": 0.7, "reason": 0.3}),
    "2.2": ("等比数列 1, 2, 4, 8, … 的前 5 项和是：",
            ["15", "16", "31", "32"], 2,
            "S₅ = (1×(1−2⁵))/(1−2) = 31。",
            {"compute": 0.6, "reason": 0.4}),
    "3.1": ("半径为 2 的球的体积是：",
            ["8π/3", "16π/3", "32π/3", "64π/3"], 2,
            "球体积 V = 4/3·πr³ = 4/3·π·8 = 32π/3。",
            {"space": 0.6, "compute": 0.4}),
    "3.2": ("椭圆 x²/9 + y²/4 = 1 的焦距为：",
            ["2√5", "√5", "5", "2√13"], 0,
            "a²=9，b²=4，c²=a²−b²=5，c=√5，焦距 2c=2√5。",
            {"compute": 0.6, "reason": 0.4}),
    "4.1": ("从 5 人中选 2 人组成一组，共有多少种选法？",
            ["10", "20", "25", "5"], 0,
            "组合数 C(5,2) = 5×4/2 = 10；选人不讲顺序，所以用组合不用排列。",
            {"compute": 0.6, "model": 0.4}),
    "4.2": ("一组数据的方差越大，说明：",
            ["平均水平越高", "数据越集中", "数据越分散", "样本量越大"], 2,
            "方差衡量离散程度，越大说明偏离均值越远、数据越分散。",
            {"data": 0.8, "reason": 0.2}),
}


# ==========================================================================
# suanfa
# ==========================================================================
SUANFA_NODES = [
    ("k-complexity", "复杂度分析", "大 O 表示、常见量级的增长速度"),
    ("k-recursion", "递归", "递归三要素：终止条件、递推关系、规模缩小"),
    ("k-divide", "分治", "分解、解决、合并，典型如归并排序"),
    ("k-greedy", "贪心", "局部最优的选择依据与正确性条件"),
    ("k-dp", "动态规划", "状态定义、状态转移、边界与遍历顺序"),
    ("k-backtrack", "回溯", "搜索树、剪枝、排列组合类问题"),
    ("k-graph-algo", "图算法", "最短路、最小生成树、拓扑排序"),
    ("k-sort-algo", "排序算法", "比较排序与非比较排序的取舍"),
    ("k-search", "查找算法", "二分查找的前提与边界处理"),
    ("k-string-algo", "字符串算法", "模式匹配与哈希思想"),
]

SUANFA_LEVELS = [
    {
        "lv": 1, "title": "算法基础", "stars": 1,
        "goal": "会用大 O 描述算法，能写出正确的递归",
        "tasks": [
            ("1.1", "复杂度与排序入门", "分析常见排序的复杂度", ["k-complexity", "k-sort-algo"]),
            ("1.2", "递归与分治", "把问题拆成同构的子问题", ["k-recursion", "k-divide"]),
        ],
    },
    {
        "lv": 2, "title": "查找与贪心", "stars": 2,
        "goal": "掌握二分查找的边界，能判断贪心是否可用",
        "tasks": [
            ("2.1", "二分查找与字符串匹配", "二分的循环不变量与边界", ["k-search", "k-string-algo"]),
        ],
    },
    {
        "lv": 3, "title": "动态规划与图", "stars": 3,
        "goal": "能定义状态并写出转移方程，会跑基本图算法",
        "tasks": [
            ("3.1", "动态规划", "状态设计与转移方程", ["k-dp"]),
            ("3.2", "图算法", "最短路、最小生成树、拓扑排序", ["k-graph-algo"]),
        ],
    },
    {
        "lv": 4, "title": "综合", "stars": 4,
        "goal": "面对新问题能说出思路、复杂度与边界",
        "tasks": [
            ("4.1", "贪心与回溯", "选择依据与搜索剪枝", ["k-greedy", "k-backtrack"]),
        ],
    },
]

SUANFA_OUTCOMES = [
    ("c-1", "course", "掌握算法设计与分析的基本方法",
     "能对常见问题给出可行算法并分析复杂度",
     "算法设计与分析课程", {"algorithm_analysis": 60, "problem_solving": 60}),
    ("c-2", "competition", "具备算法竞赛的入门战斗力",
     "能在 2 小时内完成 2~3 道入门级题目",
     "蓝桥杯 / ACM 入门", {"problem_solving": 65, "code_implementation": 55}),
    ("c-3", "certificate", "覆盖软考与等级考试的算法考点",
     "能应对排序、查找、复杂度的客观题",
     "软考 / 计算机等级考试", {"algorithm_analysis": 60, "complexity_comparison": 55}),
    ("c-4", "research", "理解复杂度分析与算法正确性证明",
     "能证明贪心或 DP 的正确性并给出反例",
     "算法理论入门", {"algorithm_analysis": 70}),
    ("c-5", "position", "满足后端与算法岗的面试要求",
     "能在白板上写出可运行的解法并说明取舍",
     "后端开发 / 算法工程岗", {"code_implementation": 60, "problem_solving": 55}),
]

SUANFA_QUESTIONS = {
    "1.2": ("递归函数必须具备的关键要素是：",
            ["循环变量", "终止条件与向终止推进的递推", "全局变量", "指针"],
            1, "缺少终止条件就会无限递归；每次调用还必须让问题规模变小。",
            {"problem_solving": 0.6, "code_implementation": 0.4}),
    "2.1": ("二分查找能使用的必要前提是：",
            ["数据量很大", "数据已有序", "数据是整数", "数据无重复"],
            1, "二分依赖有序性来判断目标落在哪一半；无序数据无法二分。",
            {"problem_solving": 0.7, "algorithm_analysis": 0.3}),
    "3.1": ("动态规划与分治最关键的区别是：",
            ["DP 一定更快", "DP 的子问题会重叠，需要记忆化或表格",
             "分治不能递归", "DP 只能求最值"],
            1, "分治的子问题互相独立；DP 的子问题重复出现，所以要存表避免重复计算。",
            {"problem_solving": 0.6, "algorithm_analysis": 0.4}),
    "3.2": ("求单源最短路径且边权非负，通常用：",
            ["Dijkstra", "Kruskal", "拓扑排序", "并查集"],
            0, "Kruskal 求最小生成树，拓扑排序处理依赖顺序，Dijkstra 才是单源最短路。",
            {"problem_solving": 0.6, "code_implementation": 0.4}),
    "4.1": ("贪心算法能得到最优解的前提通常是：",
            ["问题规模小", "具备贪心选择性质与最优子结构",
             "数据已排序", "没有约束条件"],
            1, "只有能证明每一步的局部最优都通往全局最优时，贪心才正确。",
            {"problem_solving": 0.7, "algorithm_analysis": 0.3}),
}


def build_choice(task_id: str, q: tuple) -> dict:
    stem, options, answer, explain, _w = q
    return {
        "stage": 0, "title": "基础", "description": "",
        "items": [{
            "id": task_id + "-0-1", "type": "choice", "title": "单选题", "points": 100,
            "payload": {"stem": stem, "options": options, "answer": answer, "explain": explain},
            "tags": [], "draft": False,
        }],
    }


def fill(course_id: str, name: str, direction: str, desc: str, tags: list[str],
         nodes: list, levels: list, dims: list, outcomes: list, questions: dict,
         keep_existing_items: bool = False) -> None:
    path = ROOT / "packs" / f"{course_id}.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    raw["course"].update({"name": name, "direction": direction, "description": desc,
                          "term": "", "tags": tags})
    raw["knowledge"]["nodes"] = [
        {"id": nid, "name": n, "description": d, "level": 1, "stars": 2,
         "prerequisite": None, "content": "", "goal": "", "resources": []}
        for nid, n, d in nodes
    ]
    raw["knowledge"]["task_node_map"] = {
        t: ns for lv in levels for (t, _n, _d, ns) in lv["tasks"]
    }
    raw["levels"] = [
        {
            "lv": lv["lv"], "title": lv["title"], "stars": lv["stars"], "bg": "",
            "goal": lv["goal"],
            "tasks": [
                {"id": t, "name": tn, "description": td,
                 "reward": {"base": 100 + (lv["lv"] - 1) * 20, "bonus": 0},
                 "estimate_minutes": 12 + lv["lv"] * 3, "knowledge_nodes": ns}
                for (t, tn, td, ns) in lv["tasks"]
            ],
        }
        for lv in levels
    ]
    raw["ability_dims"] = dims
    raw["outcomes"] = [
        {"id": oid, "category": cat, "title": t, "desc": d, "meta": m,
         "requirements": req, "weights": {}}
        for oid, cat, t, d, m, req in outcomes
    ]

    stages = raw.get("stages") or {}
    for t, q in questions.items():
        if keep_existing_items and stages.get(t):
            continue  # 已有题目保留（如 suanfa 的 1.1）
        stages[t] = q if isinstance(q, list) else [build_choice(t, q)]
    # 确保每个任务都有阶段，否则任务永远无法完成
    for lv in levels:
        for (t, _n, _d, _ns) in lv["tasks"]:
            stages.setdefault(t, [build_choice(t, (f"{_n}：请回顾本任务要点。",
                                                   ["选项 A", "选项 B"], 0, "", {}))])
    raw["stages"] = stages

    # task_ability：已有权重的保留，缺的给均分
    ta = raw.get("task_ability") or {}
    dim_ids = [d["id"] for d in dims]
    for lv in levels:
        for (t, _n, _d, _ns) in lv["tasks"]:
            if t not in ta and dim_ids:
                w = round(1 / len(dim_ids), 2)
                ta[t] = {d: w for d in dim_ids}
    raw["task_ability"] = ta

    header = (f"# 学科包：{name}（{course_id}）\n"
              "# 由 DSH 学科通用平台管理；可视化编辑请使用老师后台，勿手工破坏结构。\n\n")
    path.write_text(header + yaml.safe_dump(raw, allow_unicode=True, sort_keys=False, width=120),
                    encoding="utf-8")

    from app.schemas.pack import SubjectPack

    pack = SubjectPack.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    items = sum(len(s.items) for v in pack.stages.values() for s in v)
    print(f"{course_id} 已写入：关卡 {len(pack.levels)} / 任务 {len(pack.all_tasks())} / "
          f"知识点 {len(pack.knowledge.nodes)} / 维度 {len(pack.ability_dims)} / "
          f"5C {len(pack.outcomes)} / 题目 {items}")


def main() -> int:
    fill("shuxue", "高中数学", "数学",
         "覆盖三角与向量、数列、立体与解析几何、概率统计四大模块，与必修一的集合/函数内容错开。",
         ["高中数学", "三角", "数列", "概率统计"],
         SHUXUE_NODES, SHUXUE_LEVELS, SHUXUE_DIMS, SHUXUE_OUTCOMES, SHUXUE_QUESTIONS)

    fill("suanfa", "算法设计与分析", "计算机",
         "从复杂度与递归出发，覆盖分治、贪心、动态规划、图算法与查找，训练算法设计与取舍能力。",
         ["算法", "动态规划", "图算法"],
         SUANFA_NODES, SUANFA_LEVELS,
         yaml.safe_load((ROOT / "packs" / "suanfa.yaml").read_text(encoding="utf-8"))["ability_dims"],
         SUANFA_OUTCOMES, SUANFA_QUESTIONS, keep_existing_items=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
