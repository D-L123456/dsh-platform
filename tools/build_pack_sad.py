"""构建「系统分析与设计」学科包（从零生成可导入的 packs/sad.yaml）。

设计取向：
- 按真实课程主线组织：软件过程 → 需求工程 → 建模（结构化 + 面向对象）→ 设计 → 测试与交付
- 题目不只考名词，大量放在「给场景做判断」上（选架构、判原则违反、排建模步骤、设计表结构）
- 每个任务两个阶段：stage0 客观题打基础，stage1 应用/主观题练判断
- 20 个知识点带正文摘要，可直接配合 docs/系统分析与设计-讲义.md 导入

用法::

    python tools/build_pack_sad.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

PACK = ROOT / "packs" / "sad.yaml"
COURSE_ID = "sad"

# ==========================================================================
# 课程元信息
# ==========================================================================
COURSE = {
    "id": COURSE_ID,
    "name": "系统分析与设计",
    "direction": "软件工程",
    "description": (
        "从软件过程、需求工程、结构化与面向对象建模，到架构风格、模块化设计、数据库设计，"
        "最后落到测试与交付。重点不是背概念，而是面对一个真实场景时，能判断该建什么模型、"
        "该选哪种架构、该在哪个环节拦住风险。"
    ),
    "institution": "计算机学院",
    "term": "大三上学期",
    "theme": {
        "primary": "#1E4E8C",
        "secondary": "#2F80ED",
        "accent": "#E8A317",
        "background": "#F7F9FC",
    },
    "tags": ["软件工程", "需求分析", "UML", "架构设计", "系统分析"],
}

# ==========================================================================
# 知识点（20 个）
# ==========================================================================
NODES = [
    ("k-lifecycle", "软件生命周期", "从可行性研究到退役的全过程，以及各阶段交付物"),
    ("k-process", "软件过程模型", "瀑布、增量、螺旋、原型的适用边界与代价"),
    ("k-agile", "敏捷与迭代", "迭代增量、用户故事、持续交付与响应变化"),
    ("k-req-type", "需求分类", "功能需求、非功能需求、约束与业务规则的区分"),
    ("k-elicit", "需求获取", "访谈、观察、文档分析、原型与工作坊"),
    ("k-usecase", "用例建模", "参与者、用例、包含/扩展/泛化关系、用例规约"),
    ("k-srs", "需求规格说明", "SRS 的结构、可验证性、需求追踪矩阵"),
    ("k-dfd", "数据流图", "分层 DFD：外部实体、处理、数据存储、数据流与平衡原则"),
    ("k-dict", "数据字典", "对 DFD 中每个数据元素、流、存储的精确定义"),
    ("k-class", "类图与关系", "类、属性、方法、关联/聚合/组合/继承/依赖与多重性"),
    ("k-behavior", "行为建模", "时序图、活动图、状态机的分工与选用"),
    ("k-arch", "架构风格", "分层、管道过滤、C/S、MVC、SOA、微服务、事件驱动"),
    ("k-layer", "分层与边界", "表现层/应用层/领域层/基础设施层的职责划分"),
    ("k-module", "模块化设计", "高内聚低耦合、信息隐藏、抽象与逐步细化"),
    ("k-solid", "面向对象设计原则", "SOLID 五原则与常见违反形态"),
    ("k-er", "实体关系建模", "实体、属性、联系、基数与 ER 图到关系模式的转换"),
    ("k-normal", "关系模式与范式", "1NF/2NF/3NF、函数依赖与反范式权衡"),
    ("k-test", "测试层次与策略", "单元/集成/系统/验收，黑盒白盒，V 模型对应关系"),
    ("k-quality", "质量属性", "性能、可用性、安全性、可维护性及其设计手段"),
    ("k-estimate", "估算与风险管理", "三点估算、故事点、风险识别与应对"),
]

# ==========================================================================
# 能力维度（5 个）
# ==========================================================================
DIMS = [
    {"id": "req", "name": "需求建模", "desc": "能把模糊诉求转成可验证的功能与非功能需求", "color": "#1E4E8C"},
    {"id": "model", "name": "抽象建模", "desc": "能用 DFD / UML 正确表达结构与行为", "color": "#2F80ED"},
    {"id": "arch", "name": "架构权衡", "desc": "能根据约束在多种架构风格间做取舍", "color": "#E8A317"},
    {"id": "doc", "name": "文档表达", "desc": "写出的规格与设计文档别人能照着实现", "color": "#7C6CF6"},
    {"id": "verify", "name": "验证与质量", "desc": "能设计测试策略并识别质量风险", "color": "#059669"},
]

# ==========================================================================
# 5C 目标
# ==========================================================================
OUTCOMES = [
    ("c-1", "course", "掌握系统分析与设计的主线方法",
     "能从需求到设计产出一套自洽的模型与文档",
     "软件工程核心课", {"req": 60, "model": 60}),
    ("c-2", "competition", "具备软件设计类竞赛的方案能力",
     "能在限定时间内给出可辩护的架构方案与原型设计",
     "软件创新大赛 / 服务外包竞赛", {"arch": 60, "doc": 55}),
    ("c-3", "certificate", "覆盖软考系统分析师/系统架构设计师考点",
     "能应对需求分析、UML、架构风格、测试策略的客观题与案例题",
     "软考 系统分析师", {"req": 55, "arch": 55, "verify": 50}),
    ("c-4", "research", "理解建模方法论与设计决策的可追溯性",
     "能说明某个设计决策背后的质量属性权衡依据",
     "研究方法论 / 设计科学", {"arch": 60, "doc": 55}),
    ("c-5", "position", "满足系统分析师/产品经理岗位的能力要求",
     "能把业务方的话翻译成研发能落地的需求与接口",
     "系统分析师 / 产品经理", {"req": 65, "doc": 55}),
]


# ==========================================================================
# 任务与题目
# 每题：type + payload（严格对应各题型的 editor_schema）
# ==========================================================================
TASKS: list[dict] = [
    # ---------------------------------------------------------------- L1
    {
        "id": "1.1", "name": "软件生命周期与交付物", "level": 1,
        "desc": "理清每个阶段产出什么、谁负责、什么算完成",
        "nodes": ["k-lifecycle", "k-process"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "在软件生命周期中，可行性研究的核心产出是：",
             "options": ["详细设计说明书", "是否值得做的结论与候选方案",
                         "可运行的系统原型", "完整的测试用例集"],
             "answer": 1,
             "explain": "可行性研究回答「做不做、怎么做划算」，输出可行性分析报告与候选方案，不产出实现细节。"},
            {"stage": 0, "type": "judge",
             "stem": "需求分析阶段结束时，需求规格说明一旦评审通过就不能再变更。",
             "answer": False,
             "explain": "需求变更是常态。要做的是变更受控（记录、评估影响、走审批），而不是禁止变更。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "以下哪些属于「非功能需求」？",
             "options": ["下单接口在 200ms 内返回", "用户可以按订单号查询物流",
                         "系统需支持 5000 并发在线", "订单金额保留两位小数并做校验",
                         "系统年可用率不低于 99.9%"],
             "answers": [0, 2, 4],
             "explain": "非功能需求描述「做得怎么样」（性能、容量、可靠性）；按订单号查物流是功能需求，金额格式更接近业务规则。"},
            {"stage": 1, "type": "order",
             "stem": "把瀑布模型的主要阶段按正确顺序排列：",
             "items": ["可行性研究与计划", "需求分析", "概要设计", "详细设计", "编码实现", "测试", "运行与维护"]},
            {"stage": 1, "type": "short_answer",
             "stem": "某教务系统需求在开发中期发生重大变更（增加「跨专业辅修」）。请说明在瀑布与迭代两种过程模型下，这个变更分别会造成什么后果，并给出你的选择理由。",
             "rubric": [
                 {"point": "指出瀑布模型下返工成本高、前期文档需大范围修改", "score": 30},
                 {"point": "指出迭代模型可通过调整待办列表吸收变更", "score": 30},
                 {"point": "结合场景给出选型结论并说明前提（需求稳定性、交付节奏）", "score": 40},
             ],
             "reference": "瀑布要求阶段间强顺序，变更发生在中期会波及需求、设计与已编码模块，返工与文档修订成本高。"
                          "迭代模型把变更纳入下个迭代的待办，代价被限制在单次迭代范围内。"
                          "若该教务系统需求方不稳定、需尽早可用，选迭代并约定变更窗口；若为强合规、需求已冻结的项目，瀑布仍有价值。"},
        ],
    },
    {
        "id": "1.2", "name": "过程模型的选型", "level": 1,
        "desc": "按项目特征选择过程模型，而不是背定义",
        "nodes": ["k-process", "k-agile"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "需求极不明确、需要边做边确认的项目，最适合的过程模型是：",
             "options": ["瀑布模型", "原型模型", "V 模型", "净室模型"],
             "answer": 1,
             "explain": "原型模型通过可运行的原型逼出真实需求，适合需求模糊、用户也说不清的场景。"},
            {"stage": 0, "type": "line_match",
             "stem": "把过程模型与其最适用的场景连线：",
             "pairs": [
                 {"left": "瀑布模型", "right": "需求稳定、合同约束强的项目"},
                 {"left": "螺旋模型", "right": "高风险、需要逐轮评估风险的大型项目"},
                 {"left": "敏捷迭代", "right": "需求持续变化、需要快速交付可用增量"},
                 {"left": "V 模型", "right": "质量与验证要求极高、测试与开发严格对应"},
             ]},
            {"stage": 0, "type": "judge",
             "stem": "敏捷开发意味着不需要文档。",
             "answer": False,
             "explain": "敏捷提倡「可工作的软件重于详尽的文档」，不是不要文档，而是按需产出、避免为文档而文档。"},
            {"stage": 1, "type": "short_answer",
             "stem": "一个面向医院的手术排程系统，涉及医疗合规审计，需求方明确但验收极严。你会选哪种过程模型？说明理由，并指出该模型在本项目中的最大风险。",
             "rubric": [
                 {"point": "选择 V 模型或带强验证环节的迭代模型，并说明与「合规 + 严验收」匹配", "score": 40},
                 {"point": "指出该模型的风险（如前期需求冻结导致后期变更代价大 / 文档负担重）", "score": 30},
                 {"point": "给出风险应对（需求基线管理、早期原型验证、自动化回归）", "score": 30},
             ],
             "reference": "推荐 V 模型：需求与验收测试严格对应，满足合规审计对可追溯性的要求。"
                          "最大风险是需求一旦基线化，后期变更波及设计与测试用例，返工面积大；应对方式是建立需求追踪矩阵、"
                          "关键风险点先做原型验证、把回归测试自动化。"},
        ],
    },
    # ---------------------------------------------------------------- L2
    {
        "id": "2.1", "name": "需求获取与分类", "level": 2,
        "desc": "把业务方的话翻译成可验证的需求条目",
        "nodes": ["k-req-type", "k-elicit"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "「系统应友好易用」这条需求最主要的问题是：",
             "options": ["它属于非功能需求", "它不可验证", "它超出了项目范围", "它没有指定优先级"],
             "answer": 1,
             "explain": "「友好易用」无法判定是否达成。要拆成可度量的指标，如「新用户 3 分钟内完成首次下单，成功率 ≥ 90%」。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "下列哪些做法有助于获取真实需求？",
             "options": ["观察用户在实际岗位上的操作流程", "只让部门负责人填写需求问卷",
                         "用低保真原型让用户提前试用", "分析现有系统的日志与工单",
                         "直接照搬竞品功能清单"],
             "answers": [0, 2, 3],
             "explain": "观察、原型、历史数据分析都能逼近真实行为；只听负责人或照搬竞品容易得到「想要」而非「需要」。"},
            {"stage": 0, "type": "judge",
             "stem": "业务规则（如「VIP 用户免运费」）应当写在需求规格说明中，而不是埋在代码里。",
             "answer": True,
             "explain": "业务规则会变，且需要业务方确认。写进规格并单独维护，才能在变更时快速定位影响范围。"},
            {"stage": 1, "type": "short_answer",
             "stem": "业务方原话：「我们要一个能看数据的后台，越快越好，能导出就行。」请把它拆成 3 条可验证的需求，并标注类型（功能/非功能/约束）。",
             "rubric": [
                 {"point": "至少拆出一条功能需求，含明确的输入、操作与输出", "score": 30},
                 {"point": "至少拆出一条非功能需求，且带可度量指标", "score": 30},
                 {"point": "至少拆出一条约束（技术栈、合规、交付时间等）并说明来源", "score": 25},
                 {"point": "指出原话中的模糊点并说明如何澄清", "score": 15},
             ],
             "reference": "功能：运营可按日期范围筛选订单，并以 CSV 导出最多 10 万行明细。"
                          "非功能：万行级导出在 10 秒内完成，导出过程不阻塞前台查询。"
                          "约束：需复用现有账号体系，30 天内上线首版。"
                          "模糊点：「看数据」要澄清指标口径与权限范围，「越快越好」要转为具体交付节点。"},
        ],
    },
    {
        "id": "2.2", "name": "用例建模", "level": 2,
        "desc": "识别参与者与用例边界，正确使用包含/扩展",
        "nodes": ["k-usecase", "k-srs"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "在用例图中，「include（包含）」关系表示：",
             "options": ["可选的附加行为", "被包含用例是必被执行的一段公共行为",
                         "参与者之间的继承", "用例之间的先后顺序"],
             "answer": 1,
             "explain": "include 是必选的公共步骤抽取；可选的、条件触发的才用 extend。方向别搞反：基础用例 include 被包含用例。"},
            {"stage": 0, "type": "judge",
             "stem": "「用户登录」应当作为一个独立用例，被其他所有用例 include。",
             "answer": False,
             "explain": "登录是通用前置，把它做成每个用例的 include 会让图失控。更常见的做法是把登录视为所有用例的前置条件，或单独作为一个用例维护。"},
            {"stage": 0, "type": "line_match",
             "stem": "把用例之间的关系与典型场景连线：",
             "pairs": [
                 {"left": "include", "right": "下单与支付都要校验库存，抽出「校验库存」"},
                 {"left": "extend", "right": "仅在用户选择发票时才执行「开具发票」"},
                 {"left": "泛化", "right": "「支付」派生出「微信支付」与「银行卡支付」"},
                 {"left": "参与者泛化", "right": "「VIP 会员」继承「普通用户」的权限"},
             ]},
            {"stage": 1, "type": "order",
             "stem": "按用例规约的标准书写顺序排列：",
             "items": ["用例名称与简述", "参与者与前置条件", "基本事件流", "异常与备选流", "后置条件", "业务规则与约束"]},
        ],
    },
    {
        "id": "2.3", "name": "需求规格与验证", "level": 2,
        "desc": "写出可追溯、可验证的 SRS",
        "nodes": ["k-srs", "k-req-type"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "需求追踪矩阵（RTM）最主要的作用是：",
             "options": ["统计需求数量", "建立需求与设计、代码、测试用例的双向追溯",
                         "记录需求变更历史", "评估开发工作量"],
             "answer": 1,
             "explain": "RTM 的价值在于双向追溯：需求变更能定位到受影响的设计与测试，遗漏测试也能反查需求。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "一份合格的需求规格说明应具备哪些特征？",
             "options": ["每条需求可验证", "需求之间无冲突", "使用实现细节描述（如「用 Redis 缓存」）",
                         "标明优先级", "标注需求来源与提出人"],
             "answers": [0, 1, 3, 4],
             "explain": "规格说明描述「要什么」，不写「怎么实现」。把 Redis 写进需求属于越界的设计约束，除非客户明确提出。"},
            {"stage": 0, "type": "judge",
             "stem": "需求评审只需要业务方参加，开发人员不必参与。",
             "answer": False,
             "explain": "开发参与评审能及早发现不可实现、成本过高或与现有架构冲突的需求，这是最便宜的缺陷拦截点。"},
            {"stage": 1, "type": "short_answer",
             "stem": "某需求写的是：「系统应保证数据安全。」请指出问题并改写成 2 条可验证的需求。",
             "rubric": [
                 {"point": "指出不可验证、范围过大", "score": 35},
                 {"point": "改写涉及传输与存储的加密要求，并给出可检验标准", "score": 35},
                 {"point": "改写涉及访问控制与审计，并给出可检验标准", "score": 30},
             ],
             "reference": "原需求不可验证。可拆为："
                          "① 用户密码与身份证号在传输层使用 TLS 1.2 以上，存储时以加盐哈希保存，任何接口不得返回明文；"
                          "② 敏感数据访问需基于角色控制，且每次访问写入审计日志，日志保留不少于 180 天。"},
        ],
    },
    # ---------------------------------------------------------------- L3
    {
        "id": "3.1", "name": "结构化分析：DFD 与数据字典", "level": 3,
        "desc": "分层数据流图的画法与平衡原则",
        "nodes": ["k-dfd", "k-dict"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "DFD 中「数据存储」与「外部实体」的区别在于：",
             "options": ["是否由系统内部维护", "是否有数据流入", "是否画成矩形", "是否有编号"],
             "answer": 0,
             "explain": "外部实体是系统边界之外的人或系统（画成方框），数据存储是系统内部持久化的数据（画成开口矩形）。"},
            {"stage": 0, "type": "judge",
             "stem": "父图与子图必须保持数据流平衡，即子图的输入输出要与父图中该处理的输入输出一致。",
             "answer": True,
             "explain": "平衡原则是分层 DFD 的核心检查项，不平衡意味着某一层丢了或多出了数据流。"},
            {"stage": 0, "type": "line_match",
             "stem": "把 DFD 元素与图形符号连线：",
             "pairs": [
                 {"left": "外部实体", "right": "方框"},
                 {"left": "处理（加工）", "right": "圆角矩形或圆形"},
                 {"left": "数据存储", "right": "开口矩形"},
                 {"left": "数据流", "right": "带箭头的有向线"},
             ]},
            {"stage": 1, "type": "short_answer",
             "stem": "某借阅系统的 0 层图中有处理「办理借书」，其输入流为「借书申请」，输出流为「借阅记录」。请说明它的 1 层子图至少应包含哪些处理和存储，并指出如何检查与父图平衡。",
             "rubric": [
                 {"point": "列出子处理（校验读者资格、校验库存、生成借阅记录、更新库存）", "score": 40},
                 {"point": "列出必要数据存储（读者表、图书表、借阅表）", "score": 30},
                 {"point": "说明平衡检查方法：子图的外部输入输出必须与父图该处理的输入输出一致", "score": 30},
             ],
             "reference": "子处理：校验读者资格 → 校验库存 → 生成借阅记录 → 更新库存。"
                          "存储：读者、图书、借阅记录。平衡检查：子图的输入仍是「借书申请」、输出仍是「借阅记录」，"
                          "且内部新增的数据流必须在子图内闭合，不能凭空出现跨层的数据流。"},
        ],
    },
    {
        "id": "3.2", "name": "面向对象分析：类图", "level": 3,
        "desc": "正确使用关联、聚合、组合与多重性",
        "nodes": ["k-class"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "「订单」与「订单行」之间最合适的关系是：",
             "options": ["关联", "聚合", "组合", "依赖"],
             "answer": 2,
             "explain": "订单行离开订单没有独立意义，订单销毁时订单行随之销毁 —— 这是组合（强整体-部分）。"},
            {"stage": 0, "type": "judge",
             "stem": "在类图中，聚合与组合的区别在于整体销毁时部分是否随之销毁。",
             "answer": True,
             "explain": "聚合是弱整体-部分（部分可独立存在，如课程与教师）；组合是强整体-部分（如订单与订单行）。"},
            {"stage": 0, "type": "line_match",
             "stem": "把 UML 关系与代码中的典型形态连线：",
             "pairs": [
                 {"left": "关联", "right": "成员变量长期持有对方引用"},
                 {"left": "依赖", "right": "仅作为方法参数或局部变量临时使用"},
                 {"left": "继承", "right": "子类 extends 父类并复用其行为"},
                 {"left": "组合", "right": "整体内部 new 出部分，生命周期绑定"},
             ]},
            {"stage": 1, "type": "short_answer",
             "stem": "图书馆场景：一本书有多个副本，每个副本可被多次借阅。请给出「图书—副本—借阅记录」三个类的核心属性与关系及多重性，并说明为什么不能把「是否可借」直接做成图书的属性。",
             "rubric": [
                 {"point": "给出三个类的关键属性", "score": 30},
                 {"point": "正确标注多重性（图书 1—* 副本，副本 1—* 借阅记录）", "score": 30},
                 {"point": "说明可借状态属于副本而非图书（同一书目多副本，状态不同）", "score": 40},
             ],
             "reference": "图书(id, ISBN, 书名, 作者)；副本(id, 条码, 状态)；借阅记录(id, 借出时间, 应还时间, 归还时间)。"
                          "图书 1—* 副本，副本 1—* 借阅记录。可借状态是副本级属性：同一本书可能同时有在馆与借出副本，"
                          "放在图书上无法表达。"},
        ],
    },
    {
        "id": "3.3", "name": "行为建模：时序图与状态图", "level": 3,
        "desc": "按「要不要看时间顺序」「要不要看状态迁移」选图",
        "nodes": ["k-behavior"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "想表达「一次下单请求在各对象之间的调用顺序」，应选：",
             "options": ["类图", "时序图", "状态图", "用例图"],
             "answer": 1,
             "explain": "时序图按时间轴展示对象间的消息交互，最适合表达一次场景内的调用顺序。"},
            {"stage": 0, "type": "judge",
             "stem": "状态图适合描述一个对象在其生命周期内响应事件的状态迁移。",
             "answer": True,
             "explain": "状态图关注单对象的状态与事件驱动迁移；跨对象协作顺序则用时序图。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "时序图中常见的元素包括：",
             "options": ["生命线", "激活条（执行说明）", "同步消息与异步消息", "状态迁移箭头",
                         "组合片段（alt/loop）"],
             "answers": [0, 1, 2, 4],
             "explain": "状态迁移箭头属于状态图；时序图用生命线、激活条、消息与组合片段表达交互。"},
            {"stage": 1, "type": "order",
             "stem": "把「用户下单」时序图中的消息按发生顺序排列：",
             "items": ["用户提交订单", "订单服务校验库存", "库存服务锁定库存",
                       "订单服务创建订单", "支付服务发起扣款", "订单服务返回下单结果"]},
        ],
    },
    # ---------------------------------------------------------------- L4
    {
        "id": "4.1", "name": "架构风格与选型", "level": 4,
        "desc": "按质量属性取舍，而不是追新",
        "nodes": ["k-arch", "k-layer"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "团队 5 人、业务尚未验证、需要 2 个月内上线，最合适的架构起点是：",
             "options": ["微服务 + 服务网格", "模块化单体", "事件驱动 + CQRS", "SOA + ESB"],
             "answer": 1,
             "explain": "模块化单体保留了清晰边界，又避免分布式带来的运维与一致性成本，适合小团队快速验证。"},
            {"stage": 0, "type": "judge",
             "stem": "微服务架构天然比单体架构性能更高。",
             "answer": False,
             "explain": "微服务把调用从进程内变成跨网络，通常增加延迟与故障面；它的价值在独立部署与团队解耦，不在性能。"},
            {"stage": 0, "type": "line_match",
             "stem": "把架构风格与典型适用场景连线：",
             "pairs": [
                 {"left": "分层架构", "right": "业务规则与界面需要分离的企业应用"},
                 {"left": "管道-过滤器", "right": "编译器、日志处理等流式数据加工"},
                 {"left": "事件驱动", "right": "订单、告警等需要异步解耦的场景"},
                 {"left": "微服务", "right": "多团队独立交付、按业务域拆分的大型系统"},
             ]},
            {"stage": 1, "type": "short_answer",
             "stem": "某在线考试系统在考试日瞬时并发是平日的 50 倍，平时几乎无流量。请给出架构建议，并说明在成本与可用性之间如何取舍。",
             "rubric": [
                 {"point": "识别出「潮汐流量」特征，提出弹性伸缩或预留容量的组合", "score": 35},
                 {"point": "给出至少两项具体手段（无状态化、读写分离、CDN、队列削峰、按量扩容）", "score": 35},
                 {"point": "说明成本取舍：常态低配 + 考试日扩容，或用云资源按量计费", "score": 30},
             ],
             "reference": "应用层无状态化以便水平扩容；数据库读写分离，考试期间读多写少可加缓存；"
                          "提交答案走消息队列削峰；静态资源上 CDN。"
                          "成本上采用常态小规格 + 考试日定时扩容（或云上按量），避免为峰值常年付费。"},
        ],
    },
    {
        "id": "4.2", "name": "模块化与设计原则", "level": 4,
        "desc": "识别高内聚低耦合的违反形态",
        "nodes": ["k-module", "k-solid"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "下列哪种改动最可能说明模块耦合过高？",
             "options": ["修改一个类的私有方法", "改一个字段名导致三个模块同时要改",
                         "新增一个测试用例", "给模块补充注释"],
             "answer": 1,
             "explain": "一处改动波及多个模块，是耦合过高的典型信号；好的边界应把变化限制在模块内部。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "下列哪些属于 SOLID 原则？",
             "options": ["单一职责原则", "开闭原则", "依赖倒置原则", "最少知识原则",
                         "接口隔离原则"],
             "answers": [0, 1, 2, 4],
             "explain": "SOLID = 单一职责、开闭、里氏替换、接口隔离、依赖倒置。最少知识原则（迪米特法则）不属于 SOLID。"},
            {"stage": 0, "type": "judge",
             "stem": "为了复用，应当尽量让子类继承父类的实现细节。",
             "answer": False,
             "explain": "继承实现细节会造成强耦合，破坏封装。优先组合；继承应表达「is-a」并可安全替换（里氏替换）。"},
            {"stage": 1, "type": "short_answer",
             "stem": "一个 OrderService 里同时做了：参数校验、库存扣减、生成订单、发短信、写日志。请指出违反了哪条原则，并给出拆分方案。",
             "rubric": [
                 {"point": "指出违反单一职责（一个类承担了多个变化原因）", "score": 35},
                 {"point": "给出拆分后的职责归属（校验、库存、订单、通知、日志）", "score": 40},
                 {"point": "说明拆分收益（可测试性、变更隔离）", "score": 25},
             ],
             "reference": "违反单一职责：参数校验、库存、订单、通知、日志是五类不同的变化原因。"
                          "可拆为 OrderValidator、InventoryService、OrderRepository/OrderService、NotificationService，"
                          "日志用切面或装饰器统一处理。收益是每类改动只影响一个模块，也便于单测打桩。"},
        ],
    },
    {
        "id": "4.3", "name": "数据库设计：ER 到表结构", "level": 4,
        "desc": "从实体关系到满足范式的表设计",
        "nodes": ["k-er", "k-normal"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "一个「学生—课程」多对多关系，在关系数据库中通常实现为：",
             "options": ["在学生表加课程字段", "在课程表加学生字段",
                         "新增一张选课关联表", "把两表合并"],
             "answer": 2,
             "explain": "多对多必须拆成关联表（如 enrollment(student_id, course_id)），否则会出现重复组，违反 1NF。"},
            {"stage": 0, "type": "judge",
             "stem": "满足第三范式一定比反范式设计更好。",
             "answer": False,
             "explain": "范式减少冗余与更新异常，但会增加连接开销。报表、缓存类场景常有意反范式换取读性能。"},
            {"stage": 0, "type": "line_match",
             "stem": "把范式与要消除的问题连线：",
             "pairs": [
                 {"left": "1NF", "right": "字段中存放重复组或多值"},
                 {"left": "2NF", "right": "非主属性部分依赖复合主键"},
                 {"left": "3NF", "right": "非主属性传递依赖于主键"},
                 {"left": "反范式", "right": "为读性能有意保留冗余字段"},
             ]},
            {"stage": 1, "type": "table_design",
             "stem": "为「课程评价」设计一张表：学生可对已选课程提交一次评价，包含评分（1-5）与文字评论，且同一学生对同一课程只能评价一次。",
             "background": "现有 students(id) 与 courses(id) 两张表；评价需支持按课程统计平均分，并保留提交时间。",
             "table_name": "course_review",
             "expected_columns": [
                 {"name": "id", "type": "bigint", "pk": True, "nullable": False},
                 {"name": "student_id", "type": "bigint", "nullable": False},
                 {"name": "course_id", "type": "bigint", "nullable": False},
                 {"name": "rating", "type": "smallint", "nullable": False, "check": "rating between 1 and 5"},
                 {"name": "comment", "type": "text", "nullable": True},
                 {"name": "created_at", "type": "timestamptz", "nullable": False, "default": "now()"},
             ]},
        ],
    },
    # ---------------------------------------------------------------- L5
    {
        "id": "5.1", "name": "测试层次与策略", "level": 5,
        "desc": "在正确的层次拦住正确的问题",
        "nodes": ["k-test", "k-quality"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "「验证各模块组装后接口能否正确协作」属于哪类测试？",
             "options": ["单元测试", "集成测试", "系统测试", "验收测试"],
             "answer": 1,
             "explain": "集成测试关注模块间接口与协作；单元测试关注单个函数，系统测试关注整体需求，验收测试由用户确认。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "下列哪些属于黑盒测试方法？",
             "options": ["等价类划分", "边界值分析", "语句覆盖", "判定表", "分支覆盖"],
             "answers": [0, 1, 3],
             "explain": "等价类、边界值、判定表只看输入输出，属黑盒；语句覆盖与分支覆盖需要看代码结构，属白盒。"},
            {"stage": 0, "type": "judge",
             "stem": "在 V 模型中，验收测试的用例应当在需求分析阶段就开始设计。",
             "answer": True,
             "explain": "V 模型强调测试与开发阶段的对应：需求对应验收测试，概要设计对应系统测试，详细设计对应集成测试，编码对应单元测试。"},
            {"stage": 1, "type": "line_match",
             "stem": "把 V 模型左侧阶段与右侧对应测试连线：",
             "pairs": [
                 {"left": "需求分析", "right": "验收测试"},
                 {"left": "概要设计", "right": "系统测试"},
                 {"left": "详细设计", "right": "集成测试"},
                 {"left": "编码", "right": "单元测试"},
             ]},
        ],
    },
    {
        "id": "5.2", "name": "质量属性与设计手段", "level": 5,
        "desc": "把「要快、要稳」翻译成可设计、可度量的质量属性",
        "nodes": ["k-quality"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "「系统在单节点故障时仍能提供服务」属于哪项质量属性？",
             "options": ["性能", "可用性", "可维护性", "易用性"],
             "answer": 1,
             "explain": "这是可用性（availability）的典型表述，常用冗余、故障转移、健康检查等手段实现。"},
            {"stage": 0, "type": "judge",
             "stem": "质量属性之间往往互相制约，例如提高安全性可能降低易用性。",
             "answer": True,
             "explain": "这正是架构权衡的本质：加验证码提升安全但增加操作成本，需要按场景定优先级。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "提升系统可维护性的常见手段包括：",
             "options": ["统一日志与链路追踪", "把配置硬编码进代码",
                         "保持模块边界清晰", "建立自动化回归测试", "所有逻辑集中在一个大类中"],
             "answers": [0, 2, 3],
             "explain": "可维护性来自可观测、可隔离、可回归；硬编码与上帝类会显著降低可维护性。"},
            {"stage": 1, "type": "short_answer",
             "stem": "产品要求「系统必须稳定」。请把它转写为 2 条可度量的质量属性场景（含刺激、响应、度量），并各给一个设计手段。",
             "rubric": [
                 {"point": "写出可用性场景，含故障刺激、响应行为与量化指标", "score": 40},
                 {"point": "写出性能/可靠性场景，含负载条件与响应时间或错误率指标", "score": 35},
                 {"point": "每条场景配一个具体设计手段（冗余、限流、降级、超时重试等）", "score": 25},
             ],
             "reference": "① 可用性：单台应用节点宕机时，负载均衡在 30 秒内摘除故障节点，服务成功率不低于 99.9%——手段：多副本 + 健康检查。"
                          "② 性能：峰值 5000 并发下，核心查询接口 P95 响应时间不超过 500ms——手段：缓存热点数据 + 读写分离 + 限流保护。"},
        ],
    },
    {
        "id": "5.3", "name": "估算、风险与交付", "level": 5,
        "desc": "给出有依据的估算和可执行的风险应对",
        "nodes": ["k-estimate"],
        "questions": [
            {"stage": 0, "type": "choice",
             "stem": "三点估算中，若乐观 4 天、最可能 6 天、悲观 14 天，按 (O+4M+P)/6 计算的期望工期是：",
             "options": ["6 天", "7 天", "8 天", "9 天"],
             "answer": 1,
             "explain": "(4 + 4×6 + 14) / 6 = 42 / 6 = 7 天。三点估算用加权平均降低单点估计的偏差。"},
            {"stage": 0, "type": "judge",
             "stem": "风险应对计划应当在风险真正发生后才制定。",
             "answer": False,
             "explain": "风险管理要求提前识别、评估概率与影响，并预设规避/转移/减轻/接受策略，否则就变成救火。"},
            {"stage": 0, "type": "multi_choice",
             "stem": "下列哪些是常见的项目风险来源？",
             "options": ["关键技术人员流失", "第三方接口不稳定", "需求频繁变更",
                         "代码注释不够多", "对新技术的学习曲线估计不足"],
             "answers": [0, 1, 2, 4],
             "explain": "人员、外部依赖、需求、技术不确定性是典型风险源；注释多少属于代码规范，不构成项目级风险。"},
            {"stage": 1, "type": "short_answer",
             "stem": "项目进行到一半，客户要求提前一个月上线，但不减范围。请给出你的应对方案（至少三条），并说明每条对应的取舍。",
             "rubric": [
                 {"point": "范围维度：按价值排序，砍掉低优先级功能或分期上线", "score": 30},
                 {"point": "资源维度：加人/外包的代价（沟通成本、布鲁克斯法则）", "score": 25},
                 {"point": "质量维度：明确不可压缩的测试与验收底线", "score": 25},
                 {"point": "沟通维度：把取舍显式告知客户并留书面确认", "score": 20},
             ],
             "reference": "① 范围：用 MoSCoW 重排，把次要功能放到二期，先上线核心闭环——代价是功能不完整。"
                          "② 资源：增加人力或外包非核心模块——代价是沟通与集成成本上升，新人短期反而拖慢进度。"
                          "③ 质量：测试与验收底线不压缩，改为自动化回归 + 灰度发布降低风险——代价是前期投入增加。"
                          "④ 沟通：把三条取舍写成书面方案让客户确认，避免后续扯皮。"},
        ],
    },
]


# ==========================================================================
# 生成
# ==========================================================================
LEVEL_META = {
    1: ("软件过程与生命周期", 1, "理解软件怎么被造出来，以及每种过程模型的代价"),
    2: ("需求工程", 2, "把业务语言翻译成可验证、可追溯的需求"),
    3: ("分析建模", 3, "用 DFD 与 UML 把需求变成别人看得懂的结构"),
    4: ("设计", 4, "在架构、模块与数据之间做有依据的取舍"),
    5: ("测试与交付", 5, "在正确的层次拦住问题，并对进度与风险负责"),
}


def build_stages(task: dict) -> dict:
    """按 stage 分组，生成 stages 结构。"""
    buckets: dict[int, list] = {}
    for i, q in enumerate(task["questions"], 1):
        st = int(q.get("stage", 0))
        payload = {k: v for k, v in q.items() if k not in ("stage", "type")}
        type_label = {"choice": "单选题", "judge": "判断题", "multi_choice": "多选题",
                      "fill_blank": "填空题", "order": "排序题", "line_match": "连线题",
                      "short_answer": "简答题", "table_design": "表结构设计"}.get(q["type"], "")
        buckets.setdefault(st, []).append({
            "id": f"{task['id']}-{st}-{len(buckets.get(st, [])) + 1}",
            "type": q["type"],
            "title": type_label,
            "points": 100,
            "payload": payload,
            "tags": [],
            "draft": False,
        })
    titles = {0: "基础", 1: "应用"}
    return [
        {"stage": st, "title": titles.get(st, f"阶段{st}"), "description": "", "items": items}
        for st, items in sorted(buckets.items())
    ]


def main() -> int:
    # 关卡
    levels = []
    for lv_no, (title, stars, goal) in LEVEL_META.items():
        tasks = [t for t in TASKS if t["level"] == lv_no]
        levels.append({
            "lv": lv_no, "title": title, "stars": stars, "bg": "", "goal": goal,
            "tasks": [
                {
                    "id": t["id"], "name": t["name"], "description": t["desc"],
                    "reward": {"base": 100 + (lv_no - 1) * 20, "bonus": 0},
                    "estimate_minutes": 15 + lv_no * 3,
                    "knowledge_nodes": t["nodes"],
                }
                for t in tasks
            ],
        })

    stages = {t["id"]: build_stages(t) for t in TASKS}

    # 任务 → 能力维度权重（按关卡侧重分配，总和为 1）
    weight_by_level = {
        1: {"req": 0.2, "model": 0.2, "arch": 0.2, "doc": 0.2, "verify": 0.2},
        2: {"req": 0.45, "model": 0.2, "doc": 0.2, "arch": 0.05, "verify": 0.10},
        3: {"model": 0.45, "req": 0.2, "doc": 0.2, "arch": 0.10, "verify": 0.05},
        4: {"arch": 0.45, "model": 0.2, "doc": 0.15, "verify": 0.10, "req": 0.10},
        5: {"verify": 0.45, "arch": 0.15, "doc": 0.15, "req": 0.10, "model": 0.15},
    }
    task_ability = {t["id"]: weight_by_level[t["level"]] for t in TASKS}

    pack = {
        "pack_version": 1,
        "course": COURSE,
        "levels": levels,
        "ability_dims": DIMS,
        "task_ability": task_ability,
        "outcomes": [
            {"id": oid, "category": cat, "title": title, "desc": desc,
             "meta": meta, "requirements": req, "weights": {}}
            for oid, cat, title, desc, meta, req in OUTCOMES
        ],
        "categories": {
            "course": {"label": "课", "icon": "📘", "color": "#1E4E8C", "desc": "课程与学分", "researchable": True},
            "competition": {"label": "赛", "icon": "🏆", "color": "#E8A317", "desc": "学科竞赛", "researchable": True},
            "certificate": {"label": "证", "icon": "🎖️", "color": "#2F80ED", "desc": "职业资格", "researchable": True},
            "research": {"label": "研", "icon": "🔬", "color": "#7C6CF6", "desc": "科研项目", "researchable": True},
            "position": {"label": "岗", "icon": "💼", "color": "#059669", "desc": "岗位匹配", "researchable": True},
        },
        "knowledge": {
            "nodes": [
                {"id": nid, "name": name, "description": desc, "level": 1, "stars": 2,
                 "prerequisite": None, "content": "", "goal": "", "resources": []}
                for nid, name, desc in NODES
            ],
            "edges": [],
            "task_node_map": {t["id"]: t["nodes"] for t in TASKS},
        },
        "stages": stages,
        "env_templates": [],
        "agents": {
            "search_providers": ["tavily", "serper", "offline"],
            "outcome_cache_days": 30,
            "min_outcomes_per_category": 1,
            "require_review": True,
            "audience": "本科生",
            "research_hints": [],
        },
    }

    header = ("# 学科包：系统分析与设计（sad）\n"
              "# 由 DSH 学科通用平台管理；可视化编辑请使用老师后台，勿手工破坏结构。\n\n")
    PACK.write_text(header + yaml.safe_dump(pack, allow_unicode=True, sort_keys=False, width=120),
                    encoding="utf-8")

    # 校验
    from app.schemas.pack import SubjectPack

    p = SubjectPack.model_validate(yaml.safe_load(PACK.read_text(encoding="utf-8")))
    items = sum(len(s.items) for v in p.stages.values() for s in v)
    by_type: dict[str, int] = {}
    for v in p.stages.values():
        for s in v:
            for it in s.items:
                by_type[it.type] = by_type.get(it.type, 0) + 1

    print(f"已生成 {PACK}")
    print(f"  关卡 {len(p.levels)} · 任务 {len(p.all_tasks())} · 知识点 {len(p.knowledge.nodes)} "
          f"· 维度 {len(p.ability_dims)} · 5C {len(p.outcomes)}")
    print(f"  题目 {items} 道：" + "、".join(f"{k}×{v}" for k, v in sorted(by_type.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
