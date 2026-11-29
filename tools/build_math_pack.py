"""生成"高一数学（必修一）"完整学科包。

产出：packs/math-g1.yaml
结构：5 关（3/2/2/4/2 个子任务），每个子任务 3 个阶段（基础 / 进阶 / 挑战），
      覆盖 choice / multi_choice / judge / fill_blank / order / line_match /
      short_answer / sql_exec / code_run 九种题型，含层级知识图谱与 5C 目标。

用法（项目根）：python tools/build_math_pack.py
之所以用脚本生成而不是手写 YAML：SubjectPack 有一致性校验，用模型构造能一次过，
手写几百行 YAML 很容易在 id 引用、权重归一化上出错。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.pack import (  # noqa: E402
    AbilityDim, CategoryMeta, CourseMeta, EnvTemplate, KnowledgeEdge, KnowledgeGraph,
    KnowledgeNode, OutcomeItem, PackLevel, PackTask, StageDef, SubjectPack, QuestionItem,
    ThemeConfig,
)
from app.services.packs import get_store  # noqa: E402

COURSE_ID = "math-g1"


# --------------------------------------------------------------------------
# 题型构造器（payload 按各题型的 editor_schema 组装）
# --------------------------------------------------------------------------

def choice(stem, options, answer, explain=""):
    return "choice", {"stem": stem, "options": options, "answer": answer, "explain": explain}


def multi(stem, options, answers, explain=""):
    return "multi_choice", {"stem": stem, "options": options, "answers": answers, "explain": explain}


def judge(stem, answer, explain=""):
    return "judge", {"stem": stem, "answer": answer, "explain": explain}


def fill(stem, blanks, explain=""):
    return "fill_blank", {"stem": stem, "blanks": [{"accept": b} for b in blanks], "explain": explain}


def order(stem, items):
    return "order", {"stem": stem, "items": items}


def match(stem, pairs):
    return "line_match", {"stem": stem, "pairs": [{"left": l, "right": r} for l, r in pairs]}


def short(stem, rubric, reference=""):
    return "short_answer", {
        "stem": stem,
        "rubric": [{"point": p, "score": s} for p, s in rubric],
        "reference": reference,
    }


def codepy(stem, fn, scaffold, solution, cases):
    return "code_run", {
        "stem": stem,
        "language": "python",
        "judge_mode": "return",
        "function_name": fn,
        "scaffold": scaffold,
        "solution": solution,
        "testcases": cases,
        "time_limit_ms": 5000,
    }


def sqlq(stem, expected_sql, scaffold="-- 在此写出你的查询\n", env="math-stats"):
    return "sql_exec", {
        "stem": stem,
        "scaffold": scaffold,
        "expected_sql": expected_sql,
        "assert_mode": "result_set",
        "env_id": env,
    }


# --------------------------------------------------------------------------
# 能力维度 / 5C
# --------------------------------------------------------------------------

ABILITY = [
    AbilityDim(id="logic", name="逻辑推理", desc="集合关系与命题判断", color="#6366f1"),
    AbilityDim(id="calc", name="数学运算", desc="指数对数与代数变形", color="#0ea5e9"),
    AbilityDim(id="visual", name="直观想象", desc="函数图像与几何直观", color="#f59e0b"),
    AbilityDim(id="model", name="数学建模", desc="把实际问题抽象为函数", color="#10b981"),
    AbilityDim(id="data", name="数据分析", desc="用数据表与统计量看问题", color="#ef4444"),
]

CATEGORIES = {
    "course": CategoryMeta(label="课程目标", icon="📘", color="#6366f1", desc="必修一核心素养"),
    "competition": CategoryMeta(label="竞赛通道", icon="🏆", color="#f59e0b", desc="数学联赛/建模竞赛"),
    "certificate": CategoryMeta(label="证书", icon="🎖️", color="#10b981", desc="学业水平与竞赛证书"),
    "research": CategoryMeta(label="科研", icon="🔬", color="#0ea5e9", desc="课题与论文方向"),
    "position": CategoryMeta(label="岗位", icon="💼", color="#ef4444", desc="数据分析相关岗位"),
}

OUTCOMES = [
    OutcomeItem(id="c-1", category="course", title="掌握集合与函数的基本语言",
                desc="能正确使用集合符号、函数记号描述问题", meta="必修一 第一章~第三章",
                requirements={"logic": 60, "calc": 55}),
    OutcomeItem(id="c-2", category="course", title="形成函数观点",
                desc="能用函数刻画变化规律并解释图像", meta="必修一 第四章",
                requirements={"visual": 60, "model": 55}),
    OutcomeItem(id="k-1", category="competition", title="参加数学建模竞赛",
                desc="完成一次完整的建模论文", meta="校级/省级",
                requirements={"model": 70, "data": 60, "calc": 65}),
    OutcomeItem(id="k-2", category="competition", title="数学联赛初赛",
                desc="具备代数变形与逻辑推理基础", meta="省级",
                requirements={"calc": 75, "logic": 70}),
    OutcomeItem(id="z-1", category="certificate", title="高中学业水平合格考",
                desc="达到合格要求", meta="省级统考",
                requirements={"calc": 50, "logic": 50}),
    OutcomeItem(id="z-2", category="certificate", title="建模能力认证",
                desc="提交建模报告并通过评审", meta="校级",
                requirements={"model": 65}),
    OutcomeItem(id="r-1", category="research", title="函数拟合小课题",
                desc="用真实数据做一次函数拟合", meta="可立项",
                requirements={"model": 70, "data": 70}),
    OutcomeItem(id="r-2", category="research", title="教学数据挖掘",
                desc="分析成绩数据中的规律", meta="可立项",
                requirements={"data": 75, "calc": 60}),
    OutcomeItem(id="p-1", category="position", title="数据分析助理",
                desc="能用 SQL 与表格工具做基础统计", meta="实习",
                requirements={"data": 65, "logic": 55}),
    OutcomeItem(id="p-2", category="position", title="教研助理",
                desc="能整理题目与学情数据", meta="实习",
                requirements={"logic": 60, "data": 50}),
]

# --------------------------------------------------------------------------
# 知识图谱（两层：章节主题 → 知识点）
# --------------------------------------------------------------------------

NODES = [
    ("k-set", "集合", 1, None, "集合的含义、表示与分类", "能判断元素与集合的关系"),
    ("k-set-rep", "集合的表示法", 1, "k-set", "列举法与描述法", "能根据对象选择合适表示法"),
    ("k-set-rel", "集合间的基本关系", 1, "k-set", "子集、真子集、相等", "能判断两个集合的关系"),
    ("k-set-op", "集合的基本运算", 1, "k-set", "交集、并集、补集", "能熟练求交并补"),
    ("k-logic", "常用逻辑用语", 1, None, "命题、量词与条件关系", "能判断命题真假"),
    ("k-cond", "充分条件与必要条件", 1, "k-logic", "p⇒q 与 q⇒p 的四种情形", "能判断条件的充分必要性"),
    ("k-func", "函数的概念", 2, None, "定义域、值域、对应关系", "能判断两个函数是否相同"),
    ("k-func-domain", "定义域与值域", 2, "k-func", "常见函数的定义域求法", "能求出给定函数的定义域"),
    ("k-func-expr", "解析式与分段函数", 2, "k-func", "待定系数法与分段表示", "能写出分段函数的解析式"),
    ("k-prop", "函数的基本性质", 2, None, "单调性、奇偶性、最值", "能判断并证明单调性"),
    ("k-mono", "单调性", 2, "k-prop", "定义法证明单调性", "能用定义证明单调性"),
    ("k-parity", "奇偶性", 2, "k-prop", "f(-x)=±f(x)", "能判断函数奇偶性"),
    ("k-exp", "指数函数", 3, None, "指数运算与图像性质", "能比较指数式大小"),
    ("k-log", "对数函数", 3, None, "对数概念与图像性质", "能比较对数式大小"),
    ("k-log-law", "对数运算法则", 3, "k-log", "积商幂的对数", "能化简对数式"),
    ("k-zero", "函数的零点", 4, None, "零点存在定理与二分法", "能用二分法求近似解"),
    ("k-model", "函数建模", 4, None, "从实际情境抽象函数", "能建立并检验模型"),
    ("k-data", "数据分析", 4, None, "用表格与 SQL 做统计", "能写出分组统计查询"),
    ("k-algo", "算法与程序实现", 4, None, "查找与排序的算法思想", "能实现并分析复杂度"),
]

TASK_NODES = {
    "1.1": ["k-set", "k-set-rep"],
    "1.2": ["k-set-rel", "k-set-op"],
    "1.3": ["k-logic", "k-cond"],
    "2.1": ["k-func", "k-func-domain"],
    "2.2": ["k-mono", "k-parity"],
    "3.1": ["k-exp"],
    "3.2": ["k-log", "k-log-law"],
    "4.1": ["k-zero"],
    "4.2": ["k-model", "k-func-expr"],
    "4.3": ["k-data"],
    "4.4": ["k-algo"],
    "5.1": ["k-model", "k-func-expr"],
    "5.2": ["k-func", "k-prop", "k-mono"],
}

# --------------------------------------------------------------------------
# 关卡与任务（3 / 2 / 2 / 4 / 2）
# --------------------------------------------------------------------------

LEVELS = [
    (1, "初窥门径", 1, "建立集合与逻辑的语言，学会用符号精确表达",
     [("1.1", "集合的含义与表示", "识别集合、元素，掌握列举法与描述法"),
      ("1.2", "集合间的关系与运算", "子集、交集、并集、补集"),
      ("1.3", "充分条件与必要条件", "判断 p 是 q 的什么条件")]),
    (2, "渐入佳境", 2, "理解函数是刻画变化的基本工具",
     [("2.1", "函数的概念与三要素", "定义域、值域、对应关系"),
      ("2.2", "函数的单调性与奇偶性", "用定义证明性质")]),
    (3, "登堂入室", 3, "掌握两类基本初等函数",
     [("3.1", "指数运算与指数函数", "指数幂运算与图像"),
      ("3.2", "对数运算与对数函数", "对数法则与图像")]),
    (4, "融会贯通", 4, "把函数用于方程、实际情境与数据",
     [("4.1", "函数零点与二分法", "零点存在定理与近似解"),
      ("4.2", "实际问题的函数建模", "从情境到解析式"),
      ("4.3", "成绩数据的统计查询", "用 SQL 做分组统计"),
      ("4.4", "查找与排序的算法实现", "二分查找与冒泡排序")]),
    (5, "炉火纯青", 5, "综合运用，完成一次小型建模",
     [("5.1", "分段函数建模", "阶梯计价类问题"),
      ("5.2", "函数性质综合探究", "单调性、奇偶性、图像综合")]),
]

#: task_id -> 三个阶段各自的题目列表
STAGES = {
    # ---------------- 第 1 关 ----------------
    "1.1": [
        [choice("下列各组对象中，能构成集合的是：",
                ["接近 1 的所有实数", "本校高一年级的所有男生", "著名的数学家", "很大的正整数"],
                1, "集合的元素必须具有确定性：'接近''著名''很大'都不确定。"),
         judge("集合 {1, 2, 2, 3} 与 {1, 2, 3} 是同一个集合。", True,
               "集合元素具有互异性，重复元素只算一次。")],
        [fill("用列举法表示方程 x² - 3x + 2 = 0 的解集：{____}。", [["1,2", "{1,2}", "1，2"]]),
         multi("下列关于集合的说法，正确的有：",
               ["空集是任何集合的子集", "0 与 {0} 表示同一个集合",
                "集合 {a,b} 与 {b,a} 相等", "无限集不能用列举法表示"],
               [0, 2], "0 是元素，{0} 是含一个元素的集合；无限集在理论上也可以用列举法描述规律。")],
        [short("请用描述法表示'所有被 3 除余 1 的整数'构成的集合，并说明你为什么这样写。",
               [("使用描述法并写出代表元素", 40), ("正确写出整除条件 x=3k+1", 40), ("说明选择该表示法的理由", 20)],
               "解：{x | x = 3k + 1, k ∈ Z}。因为'被 3 除余 1'等价于存在整数 k 使 x = 3k + 1。")],
    ],
    "1.2": [
        [choice("已知 A = {1,2,3}，B = {2,3,4}，则 A ∩ B =",
                ["{1,2,3,4}", "{2,3}", "{1,4}", "∅"], 1,
                "交集取公共元素：2 和 3。"),
         judge("若 A ⊆ B 且 B ⊆ A，则 A = B。", True, "这是集合相等的基本判定。")],
        [fill("已知 A = {x | x < 3}，B = {x | x > 1}，则 A ∩ B = {x | ____}（填不等式）。",
              [["1<x<3", "1 < x < 3", "(1,3)"]]),
         order("把求 'A ∪ B 中元素个数' 的推理步骤按正确顺序排列：",
               ["明确 A、B 各自的元素", "求 A ∩ B 的元素", "求 A、B 元素个数之和",
                "用 |A|+|B|-|A∩B| 得到结果"])],
        [short("设 A = {x | -1 ≤ x ≤ 3}，B = {x | x > a}。若 A ⊆ B，求 a 的取值范围，并说明理由。",
               [("写出 A⊆B 的等价条件", 40), ("得出 a < -1", 40), ("说明端点取舍", 20)],
               "解：需 A 中每个元素都大于 a，即 a < -1（a = -1 时 -1 ∉ B，不满足）。")],
    ],
    "1.3": [
        [choice("'x > 2' 是 'x > 1' 的：",
                ["充分不必要条件", "必要不充分条件", "充要条件", "既不充分也不必要"], 0,
                "x>2 ⇒ x>1 成立，反之不成立。"),
         judge("若 p 是 q 的充分条件，则 q 是 p 的必要条件。", True,
               "充分与必要是同一蕴含关系的两个说法。")],
        [match("把左侧条件与右侧结论的正确关系配对：",
               [("x = 0", "x² = 0"), ("x > 3", "x > 1"), ("x² = 1", "x = 1 或 x = -1")]),
         multi("下列命题为真的有：",
               ["两个无理数的和一定是无理数", "若 a > b 则 a² > b²",
                "若 x² = 1 则 x = ±1", "空集是任何集合的子集"],
               [2, 3], "前两个都可以举反例。")],
        [short("证明：对于实数 x，'x² - 4 = 0' 是 'x = 2' 的必要不充分条件。",
               [("证明必要性：x=2 ⇒ x²-4=0", 40), ("举反例说明不充分：x=-2", 40), ("结论表述完整", 20)],
               "必要性显然；x=-2 时 x²-4=0 但 x≠2，故不充分。")],
    ],
    # ---------------- 第 2 关 ----------------
    "2.1": [
        [choice("函数 f(x) = 1/(x-2) 的定义域是：",
                ["R", "{x | x ≠ 2}", "{x | x > 2}", "{x | x ≥ 2}"], 1, "分母不能为 0。"),
         judge("两个函数只要对应关系相同，就是同一个函数。", False,
               "还需定义域相同。")],
        [fill("函数 f(x) = √(x-1) 的定义域是 {x | x ____}（填不等式）。", [["≥1", ">=1", "≥ 1"]]),
         order("求函数定义域的步骤，按正确顺序排列：",
               ["找出使式子有意义的限制条件", "分别解出每个条件的范围", "取各范围的交集", "写成集合或区间形式"])],
        [short("已知 f(x) = x² - 2x + 3，求 f(x) 在区间 [0, 3] 上的值域，并说明你如何得到。",
               [("配方或求对称轴", 40), ("比较端点与顶点函数值", 40), ("给出正确值域 [2,6]", 20)],
               "f(x)=(x-1)²+2，顶点 x=1 取最小值 2，端点 f(0)=3、f(3)=6，故值域 [2,6]。")],
    ],
    "2.2": [
        [choice("函数 f(x) = -2x + 1 在 R 上是：",
                ["增函数", "减函数", "先增后减", "不具单调性"], 1, "一次项系数为负。"),
         judge("奇函数的图像关于 y 轴对称。", False, "奇函数关于原点对称，偶函数才关于 y 轴对称。")],
        [multi("下列函数中是偶函数的有：",
               ["f(x) = x²", "f(x) = x³", "f(x) = |x|", "f(x) = x² + 1"],
               [0, 2, 3], "x³ 是奇函数。"),
         fill("若 f(x) 是定义在 R 上的奇函数，则 f(0) = ____。", [["0"]])],
        [short("用定义证明：f(x) = x² + 1 在 [0, +∞) 上是增函数。",
               [("设 0 ≤ x1 < x2", 25), ("作差 f(x2)-f(x1)", 30), ("因式分解并判断符号", 30), ("结论", 15)],
               "f(x2)-f(x1)=(x2-x1)(x2+x1)>0，故为增函数。")],
    ],
    # ---------------- 第 3 关 ----------------
    "3.1": [
        [choice("计算 2³ × 2⁻¹ =",
                ["4", "8", "16", "1/4"], 0, "同底数幂相乘，指数相加：2²=4。"),
         judge("指数函数 y = aˣ（a>0 且 a≠1）的图像恒过点 (0,1)。", True, "a⁰=1。")],
        [fill("化简 (a^(1/2))² · a⁻¹ = ____（a>0）。", [["1", "a^0"]]),
         order("比较 2^0.3 与 2^0.5 大小的推理步骤：",
               ["确认底数 2 > 1", "说明函数单调递增", "比较指数 0.3 < 0.5", "得出 2^0.3 < 2^0.5"])],
        [short("比较 0.8^(-0.1) 与 0.8^(-0.2) 的大小，并说明理由。",
               [("指出底数在 (0,1) 内", 40), ("说明函数单调递减", 40), ("得出正确结论", 20)],
               "底数 0.8 ∈ (0,1)，函数递减；-0.1 > -0.2，故 0.8^(-0.1) < 0.8^(-0.2)。")],
    ],
    "3.2": [
        [choice("log₂8 =",
                ["2", "3", "4", "8"], 1, "2³=8。"),
         judge("对数函数 y = log_a x 的定义域是 (0, +∞)。", True, "真数必须为正。")],
        [match("把对数式与化简结果配对：",
               [("log₂4", "2"), ("log₃9", "2"), ("lg100", "2")]),
         fill("log₂(4×8) = ____。", [["5"]])],
        [short("已知 a > 0 且 a ≠ 1，证明 log_a (M·N) = log_a M + log_a N（M,N>0）。",
               [("设 log_a M = m, log_a N = n", 30), ("转化为指数式", 30), ("用同底数幂相乘", 25), ("回代得出结论", 15)],
               "M=a^m, N=a^n, MN=a^(m+n)，取对数得 log_a(MN)=m+n。")],
    ],
    # ---------------- 第 4 关 ----------------
    "4.1": [
        [choice("函数 f(x) = x² - 3x + 2 的零点是：",
                ["1 和 2", "-1 和 -2", "0 和 3", "只有一个零点"], 0, "因式分解 (x-1)(x-2)。"),
         judge("若 f(a)·f(b) < 0，则 f(x) 在 (a,b) 内一定有零点。", True,
               "零点存在定理，前提是函数在 [a,b] 上连续。")],
        [fill("用二分法求 f(x)=x³-x-1 在 [1,2] 内的零点，第一次取中点 x₁ = ____。",
              [["1.5"]]),
         order("二分法求近似零点的步骤，按正确顺序排列：",
               ["确认区间端点函数值异号", "取区间中点", "判断零点所在半区间", "缩小区间直到满足精度"])],
        [short("说明为什么用二分法求零点前必须先确认 f(a)·f(b) < 0，并举一个反例说明不满足时的后果。",
               [("说明定理前提", 40), ("给出反例", 40), ("结论清晰", 20)],
               "例如 f(x)=1/x 在 [-1,1] 上端点异号但不连续，区间内无零点。")],
    ],
    "4.2": [
        [choice("用函数解决实际问题时，第一步通常是：",
                ["求导", "设变量并写出函数关系", "画图", "代入数值"], 1, "先抽象出变量与关系。"),
         judge("建模得到的函数只要算得出结果，就不需要回到实际情境检验。", False,
               "模型必须回到实际检验合理性。")],
        [order("函数建模的一般流程：",
               ["理解实际情境", "设变量、写出函数解析式", "求解数学问题", "回到实际检验并修正"]),
         multi("下列属于'分段函数'实际情境的有：",
               ["出租车阶梯计价", "阶梯水价", "匀速直线运动路程", "快递按重量分段收费"],
               [0, 1, 3], "匀速运动是正比例函数。")],
        [short("某停车场收费：前 2 小时每小时 5 元，超过 2 小时的部分每小时 3 元（不足 1 小时按 1 小时计）。"
               "设停车 x 小时，写出收费 f(x) 的解析式并说明定义域。",
               [("写出 0<x≤2 段解析式", 35), ("写出 x>2 段解析式", 35), ("定义域与取整说明", 30)],
               "f(x)=5x (0<x≤2)；f(x)=10+3(x-2) (x>2)，x 为整数小时。")],
    ],
    "4.3": [
        [choice("在 SQL 中，求某列平均值应使用：",
                ["SUM()", "AVG()", "COUNT()", "MAX()"], 1, "AVG 求平均。"),
         judge("GROUP BY 之后，SELECT 中出现的非聚合列应当出现在 GROUP BY 中。", True,
               "否则结果不确定（标准 SQL 要求）。")],
        [sqlq("表 students(sid, name, class_name) 与 scores(sid, subject, score, exam_no) 已就绪。"
              "请查询高一(1)班数学成绩的平均分（列名为 avg_score）。",
              "SELECT AVG(sc.score) AS avg_score FROM scores sc "
              "JOIN students st ON st.sid = sc.sid "
              "WHERE st.class_name = '高一(1)班' AND sc.subject = '数学'",
              "-- 提示：需要 JOIN 两张表并按班级、科目过滤\n")],
        [sqlq("请按班级统计每个班的数学参考人数与平均分，输出 class_name、cnt、avg_score，按班级名排序。",
              "SELECT st.class_name, COUNT(*) AS cnt, AVG(sc.score) AS avg_score "
              "FROM scores sc JOIN students st ON st.sid = sc.sid "
              "WHERE sc.subject = '数学' GROUP BY st.class_name ORDER BY st.class_name",
              "-- 提示：GROUP BY 班级\n")],
    ],
    "4.4": [
        [choice("二分查找的平均时间复杂度是：",
                ["O(n)", "O(log n)", "O(n log n)", "O(n²)"], 1, "每次折半。"),
         judge("冒泡排序是稳定排序。", True, "相等元素不会交换相对次序。")],
        [codepy("实现二分查找：在升序列表 nums 中查找 target，返回其下标，找不到返回 -1。只需实现函数。",
                "binary_search",
                "def binary_search(nums, target):\n    # 在此实现\n    pass\n",
                "def binary_search(nums, target):\n"
                "    lo, hi = 0, len(nums) - 1\n"
                "    while lo <= hi:\n"
                "        mid = (lo + hi) // 2\n"
                "        if nums[mid] == target:\n"
                "            return mid\n"
                "        if nums[mid] < target:\n"
                "            lo = mid + 1\n"
                "        else:\n"
                "            hi = mid - 1\n"
                "    return -1\n",
                [{"input": "[[1, 3, 5, 7, 9], 7]", "expected": "3", "hidden": False, "weight": 1},
                 {"input": "[[1, 3, 5], 4]", "expected": "-1", "hidden": True, "weight": 1},
                 {"input": "[[], 1]", "expected": "-1", "hidden": True, "weight": 1},
                 {"input": "[[2, 2, 2], 2]", "expected": "1", "hidden": True, "weight": 1}])],
        [codepy("实现冒泡排序：返回升序排序后的列表（可以原地排序后返回）。",
                "bubble_sort",
                "def bubble_sort(arr):\n    # 在此实现\n    pass\n",
                "def bubble_sort(arr):\n"
                "    for i in range(len(arr)):\n"
                "        swapped = False\n"
                "        for j in range(len(arr) - i - 1):\n"
                "            if arr[j] > arr[j + 1]:\n"
                "                arr[j], arr[j + 1] = arr[j + 1], arr[j]\n"
                "                swapped = True\n"
                "        if not swapped:\n"
                "            break\n"
                "    return arr\n",
                [{"input": "[[5, 2, 9, 1, 3]]", "expected": "[1, 2, 3, 5, 9]", "hidden": False, "weight": 1},
                 {"input": "[[]]", "expected": "[]", "hidden": True, "weight": 1},
                 {"input": "[[3, 3, 2, 1]]", "expected": "[1, 2, 3, 3]", "hidden": True, "weight": 1}])],
    ],
    # ---------------- 第 5 关 ----------------
    "5.1": [
        [choice("某城市水价：不超过 10 吨每吨 3 元，超过部分每吨 5 元。用水 15 吨应缴费：",
                ["45 元", "55 元", "65 元", "75 元"], 1, "10×3 + 5×5 = 55。"),
         judge("分段函数的各段定义域可以不连续。", True, "各段定义域只需互不重叠。")],
        [fill("上题中，用水 x 吨（x>10）的费用 f(x) = ____（用 x 表示）。", [["30+5(x-10)", "5x-20", "30 + 5(x - 10)"]]),
         order("写出分段函数解析式的步骤：",
               ["确定分段点", "对每段分别建立关系", "标明每段的自变量范围", "合并写出分段表达式"])],
        [short("设计一个出租车计价方案：起步价 10 元含 3 公里，之后每公里 2 元，超过 10 公里的部分每公里 3 元。"
               "写出费用 f(x) 的分段解析式，并说明为什么在 x=10 处不会出现跳变。",
               [("写出三段解析式", 45), ("标注各段定义域", 25), ("解释分段点连续性", 30)],
               "f(x)=10 (0<x≤3)；10+2(x-3) (3<x≤10)；24+3(x-10) (x>10)。x=10 处左极限 24 与右段取值一致。")],
    ],
    "5.2": [
        [choice("若 f(x) 是偶函数且在 (0,+∞) 上单调递增，则 f(-2) 与 f(1) 的大小关系是：",
                ["f(-2) > f(1)", "f(-2) < f(1)", "相等", "无法确定"], 0,
                "偶函数 f(-2)=f(2)，2>1 且递增。"),
         judge("奇函数在对称区间上的单调性相同。", True, "奇函数图像关于原点对称，单调性一致。")],
        [multi("关于函数 f(x) = x³，下列说法正确的有：",
               ["是奇函数", "在 R 上单调递增", "是偶函数", "图像过原点"], [0, 1, 3]),
         fill("若 f(x) 为奇函数且 f(3) = 5，则 f(-3) = ____。", [["-5"]])],
        [short("已知 f(x) 是定义在 R 上的奇函数，当 x > 0 时 f(x) = x² - 2x。"
               "求 x < 0 时的解析式，并判断 f(x) 在 R 上的零点个数。",
               [("设 x<0 则 -x>0", 25), ("利用 f(-x)=-f(x) 求解析式", 35), ("补上 f(0)=0", 20), ("零点个数 3 个", 20)],
               "x<0 时 f(x) = -x² - 2x；零点为 -2, 0, 2 共 3 个。")],
    ],
}

TASK_ABILITY = {
    "1.1": {"logic": 0.7, "calc": 0.3},
    "1.2": {"logic": 0.8, "calc": 0.2},
    "1.3": {"logic": 1.0},
    "2.1": {"calc": 0.6, "visual": 0.4},
    "2.2": {"logic": 0.5, "calc": 0.5},
    "3.1": {"calc": 0.7, "visual": 0.3},
    "3.2": {"calc": 0.8, "logic": 0.2},
    "4.1": {"calc": 0.6, "visual": 0.4},
    "4.2": {"model": 0.7, "calc": 0.3},
    "4.3": {"data": 0.8, "logic": 0.2},
    "4.4": {"logic": 0.4, "calc": 0.3, "data": 0.3},
    "5.1": {"model": 0.6, "calc": 0.4},
    "5.2": {"logic": 0.4, "visual": 0.3, "calc": 0.3},
}


#: 题型 → 中文标签。用作题卡标题。
#: 不要用题干当标题 —— 前端会同时渲染 qt-title 和 qt-stem，
#: 标题取题干前 N 字会出现"同一句话显示两遍"的观感问题。
TYPE_LABEL = {
    "choice": "单选题",
    "multi_choice": "多选题",
    "judge": "判断题",
    "fill_blank": "填空题",
    "order": "排序题",
    "line_match": "连线题",
    "short_answer": "简答题",
    "sql_exec": "SQL 实验题",
    "code_run": "编程题",
}


def build() -> SubjectPack:
    levels = []
    for lv, title, stars, goal, tasks in LEVELS:
        levels.append(PackLevel(
            lv=lv, title=title, stars=stars, goal=goal,
            tasks=[PackTask(id=tid, name=name, description=desc,
                            knowledge_nodes=TASK_NODES.get(tid, []))
                   for tid, name, desc in tasks],
        ))

    stages = {}
    for tid, per_stage in STAGES.items():
        defs = []
        for idx, (sname, items) in enumerate(zip(["基础", "进阶", "挑战"], per_stage)):
            qitems = []
            for k, (qtype, payload) in enumerate(items, 1):
                qitems.append(QuestionItem(id=f"{tid}-{idx}-{k}", type=qtype,
                                           title=TYPE_LABEL.get(qtype, qtype), payload=payload))
            defs.append(StageDef(stage=idx, title=sname, items=qitems))
        stages[tid] = defs

    nodes = [KnowledgeNode(id=nid, name=name, chapter=ch, parent=parent,
                           description=desc, goal=goal)
             for nid, name, ch, parent, desc, goal in NODES]
    edges = [KnowledgeEdge(source=parent, target=nid, relation="包含")
             for nid, _, _, parent, _, _ in NODES if parent]

    return SubjectPack(
        pack_version=1,
        course=CourseMeta(
            id=COURSE_ID,
            name="高一数学（必修一）",
            direction="数学",
            description="集合与常用逻辑用语、函数概念与性质、指数对数函数、函数的应用、综合建模。",
            institution="通用模板示例",
            term="高一上学期",
            # 显式声明主题：不写会吃 schema 默认值，容易和整站浅色风格打架
            theme=ThemeConfig(
                primary="#0052FF",
                secondary="#4D7CFF",
                accent="#F59E0B",
                background="#F7FBFC",
            ),
            tags=["数学", "必修一", "函数", "集合"],
        ),
        levels=levels,
        ability_dims=ABILITY,
        task_ability=TASK_ABILITY,
        outcomes=OUTCOMES,
        categories=CATEGORIES,
        knowledge=KnowledgeGraph(nodes=nodes, edges=edges, task_node_map=TASK_NODES),
        stages=stages,
        env_templates=[EnvTemplate(
            id="math-stats", kind="database", language="sql",
            schema_sql="database/math_stats_schema.sql",
            seed_sql="database/math_stats_seed.sql",
            description="成绩统计示例库（students / scores）",
        )],
    )


def main() -> int:
    pack = build()
    path = get_store().save(pack)
    total_tasks = len(pack.all_tasks())
    total_items = sum(len(st.items) for sts in pack.stages.values() for st in sts)
    print(f"已生成：{path}")
    print(f"关卡 {len(pack.levels)} 个，任务 {total_tasks} 个，阶段 {sum(len(v) for v in pack.stages.values())} 个，题目 {total_items} 道")
    print("各关卡任务数：" + ", ".join(f"L{lv.lv}={len(lv.tasks)}" for lv in pack.levels))
    types = sorted({it.type for sts in pack.stages.values() for st in sts for it in st.items})
    print("涉及题型：" + ", ".join(types))
    return 0


if __name__ == "__main__":
    sys.exit(main())
