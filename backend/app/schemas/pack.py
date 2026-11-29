"""Subject Pack（学科包）规范 —— 学科通用平台的契约核心。

一个学科包 = 一门课的全部可配置内容，落盘为 YAML，可导出/导入/版本化。
老师只填 `levels` / `stages` / `outcomes`；`ability_dims` / `task_ability` /
`task_knowledge_map` 由智能体生成后老师审核。

设计原则
--------
- 学科包是**自解释**的：不依赖任何前端常量。
- 题型是**开放式**的：`QuestionItem.type` 引用题型插件注册表，可扩展。
- 判题配置随题走：`payload` 由各题型自定义，后端不做结构假设。
- 溯源可查：智能体生成的 5C 条目必须带 `provenance`（来源 URL + 置信度）。
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

OutcomeCategory = Literal["course", "competition", "certificate", "research", "position"]
Confidence = Literal["high", "medium", "low"]
ResourceType = Literal["pdf", "video", "link", "image", "ppt", "doc", "audio"]


# --------------------------------------------------------------------------
# 课程元信息
# --------------------------------------------------------------------------

class ThemeConfig(BaseModel):
    primary: str = "#0052FF"
    secondary: str = "#4D7CFF"
    accent: str = "#F59E0B"
    #: 与前端 composables/useCourseTheme.ts 的 DEFAULT_THEME.background 保持一致。
    #: 这里曾经是近黑的 #050912（3D 暗色主题遗留），学科包一旦没显式写 theme，
    #: 保存时就会把这个深色补进去，导致闯关页整页发黑。
    background: str = "#F7FBFC"


class CourseMeta(BaseModel):
    id: str = Field(..., description="学科包唯一标识，如 discrete-math")
    name: str = Field(..., description="课程名，如 离散数学")
    direction: str = Field("", description="专业方向，替代原写死的 '数据库开发'")
    description: str = ""
    institution: str = ""
    term: str = ""
    theme: ThemeConfig = Field(default_factory=ThemeConfig)
    tags: List[str] = Field(default_factory=list)


# --------------------------------------------------------------------------
# 关卡与任务
# --------------------------------------------------------------------------

class TaskReward(BaseModel):
    base: int = 100
    bonus: int = 0

    @property
    def total(self) -> int:
        return self.base + self.bonus


class PackTask(BaseModel):
    id: str
    name: str
    description: str = ""
    reward: TaskReward = Field(default_factory=TaskReward)
    estimate_minutes: int = 15
    #: 该任务关联的知识点（原 TASK_SKILL_MAP / TASK_KG_MAP）
    knowledge_nodes: List[str] = Field(default_factory=list)


class PackLevel(BaseModel):
    lv: int
    title: str = Field(..., description="段位名，如 初窥门径")
    stars: int = 1
    bg: str = ""
    goal: str = ""
    badge: Optional[str] = Field(None, description="徽章图 URL")
    tasks: List[PackTask] = Field(default_factory=list)


# --------------------------------------------------------------------------
# 能力维度与 5C 目标
# --------------------------------------------------------------------------

class AbilityDim(BaseModel):
    id: str = Field(..., description="ascii 标识，如 logic")
    name: str = Field(..., description="中文名，如 逻辑推理")
    #: 短名：雷达轴标签用，避免长能力名被截成半句
    short: str = ""
    desc: str = ""
    color: str = ""
    #: 由智能体生成时标注
    generated_by: Optional[str] = None

    @field_validator("id")
    @classmethod
    def _ascii_id(cls, v: str) -> str:
        if not v or not v.replace("_", "").replace("-", "").isalnum() or not v.isascii():
            raise ValueError(f"能力维度 id 必须为 ascii 字母数字：{v!r}（中文名请放 name）")
        return v


class Provenance(BaseModel):
    """智能体产出的溯源信息 —— 强制要求，杜绝凭空编造。"""

    agent: str = ""
    researched_at: str = ""
    source_urls: List[str] = Field(default_factory=list)
    evidence: str = ""
    confidence: Confidence = "medium"


class OutcomeItem(BaseModel):
    """5C 目标条目（课 / 赛 / 证 / 研 / 岗）。"""

    id: str
    category: OutcomeCategory
    title: str
    desc: str = ""
    meta: str = Field("", description="级别/颁发机构/学分/可立项 等")
    requirements: Dict[str, int] = Field(default_factory=dict)
    weights: Dict[str, float] = Field(default_factory=dict)
    provenance: Optional[Provenance] = None

    @model_validator(mode="after")
    def _check_thresholds(self):
        for k, v in self.requirements.items():
            if not (0 <= int(v) <= 100):
                raise ValueError(f"{self.id}.requirements[{k}] 必须在 0-100：{v}")
        for k, v in self.weights.items():
            if not (0.05 <= float(v) <= 3.0):
                raise ValueError(f"{self.id}.weights[{k}] 建议在 0.05-3.0：{v}")
        return self


class CategoryMeta(BaseModel):
    """5C 五类通道的展示元数据。"""

    label: str
    icon: str = ""
    color: str = ""
    desc: str = ""
    #: 该类的目标条目是否由智能体联网探查生成
    researchable: bool = True


# --------------------------------------------------------------------------
# 知识图谱
# --------------------------------------------------------------------------

class KnowledgeResource(BaseModel):
    type: ResourceType = "link"
    title: str = ""
    url: str = ""
    description: str = ""


class KnowledgeNode(BaseModel):
    id: str
    name: str
    #: 短名：雷达图 / 节点窄容器里用，避免长能力名被截成半句
    short: str = ""
    chapter: Optional[int] = None
    parent: Optional[str] = None
    description: str = ""
    goal: str = ""
    resources: List[KnowledgeResource] = Field(default_factory=list)
    #: 3D 星系坐标（可选，缺省由前端按层布局）
    position: Optional[List[float]] = None
    #: 占上级能力/知识点的权重（百分比 0~100）。
    #: 同一个父节点下所有子节点的 weight 之和为 100；为 None 表示未设置，按兄弟节点均分。
    #: 用途：一个能力由多个知识点支撑，但各自贡献不同 —— 权重决定"这个知识点做完了，
    #: 能力能涨多少"（见 learning.effective_task_ability）。
    weight: Optional[float] = None
    #: 教师手动拖过的画布坐标（像素，相对中心节点）。为空表示按自动布局摆放。
    pos: Optional[Dict[str, float]] = None


class KnowledgeEdge(BaseModel):
    source: str
    target: str
    rel: Literal["prerequisite", "related", "part_of", "extends"] = "related"
    #: 智能体新增的边（尤其是 prerequisite）必须带溯源；人工/种子数据的边留空即可
    provenance: Optional[Provenance] = None


def normalize_sibling_weights(nodes: List["KnowledgeNode"]) -> None:
    """把每个父节点下的子节点权重规整成"和为 100"。

    规则：手动填过的按比例保留，没填的均分剩下的；全部没填 → 全部均分。
    保存时统一调用，避免"老师填了 60，另外两个没填"这种半成品状态进入计分。
    """
    by_parent: Dict[str, List["KnowledgeNode"]] = {}
    for n in nodes:
        if n.parent:
            by_parent.setdefault(n.parent, []).append(n)

    for sibs in by_parent.values():
        n = len(sibs)
        explicit = [x for x in sibs if x.weight is not None]
        if not explicit:
            share = round(100.0 / n, 2) if n else 0.0
            for x in sibs:
                x.weight = share
            continue
        filled = {x.id: max(0.0, float(x.weight or 0)) for x in explicit}
        rest = max(0.0, 100.0 - sum(filled.values()))
        others = [x for x in sibs if x.weight is None]
        if others:
            share = rest / len(others)
            for x in others:
                filled[x.id] = share
        total = sum(filled.values())
        if total <= 0:
            share = round(100.0 / n, 2)
            for x in sibs:
                x.weight = share
            continue
        for x in sibs:
            x.weight = round(filled.get(x.id, 0.0) / total * 100, 2)


class KnowledgeGraph(BaseModel):
    nodes: List[KnowledgeNode] = Field(default_factory=list)
    edges: List[KnowledgeEdge] = Field(default_factory=list)
    #: task_id -> 知识点 id 列表
    task_node_map: Dict[str, List[str]] = Field(default_factory=dict)


# --------------------------------------------------------------------------
# 题目与阶段
# --------------------------------------------------------------------------

class QuestionItem(BaseModel):
    id: str
    type: str = Field(..., description="题型插件 id，见 question_types 注册表")
    title: str = ""
    points: int = 100
    payload: Dict[str, Any] = Field(default_factory=dict)
    tags: List[str] = Field(default_factory=list)
    generated_by: Optional[str] = None
    #: 草稿：老师还没审完的题（含智能体候选"先存草稿"）。草稿只存在于后台，
    #: 学生清单不下发、判分不接收、也不参与"阶段是否做完"的判定 —— 否则任务永远通不了关。
    draft: bool = False
    #: 已删除（软删除）。**不真的从 YAML 里抹掉**，否则 stage_submissions 里那些
    #: item_id 会变成孤儿：题目没了、历史作答还在，学情统计口径就对不上了。
    #: 已删除的题：学生看不到、不判分、不参与通关判定；后台仍可见（可恢复）。
    deleted: bool = False

    @property
    def is_variant(self) -> bool:
        """是否是智能体基于某道原题生成的变式题（tags 里有 variant + from:<id>）。"""
        return "variant" in (self.tags or [])

    @property
    def hidden(self) -> bool:
        """学生端是否应隐藏。

        - 草稿 / 已删除：老师没审完 / 已下架
        - **变式题**：不进正常闯关序列。它只在学生某道题做错之后，
          通过「同类再练」入口单独取出来练（见 /submit/{cid}/practice/*）。
          若把它当普通题下发，学生会在正常进度里随机撞到变式，
          题量虚增、原题与变式还会互相顶替。
        """
        return bool(self.draft or self.deleted or self.is_variant)


class StageDef(BaseModel):
    stage: int
    title: str = ""
    description: str = ""
    #: 阶段内的题目（一个阶段可含多题；也可只有一题）
    items: List[QuestionItem] = Field(default_factory=list)
    #: 便捷写法：单题阶段可直接内联，加载时自动转成 items[0]
    type: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None

    @model_validator(mode="after")
    def _inline_to_items(self):
        if self.type and self.payload is not None and not self.items:
            self.items = [QuestionItem(id=f"{self.stage}-0", type=self.type, payload=self.payload)]
        return self


class EnvTemplate(BaseModel):
    """实验环境模板，替代写死的 bank_schema / init_bank_schema。"""

    id: str
    kind: Literal["database", "python", "node", "java", "shell", "none"] = "none"
    image: str = ""
    language: str = ""
    schema_sql: Optional[str] = None
    seed_sql: Optional[str] = None
    packages: List[str] = Field(default_factory=list)
    description: str = ""


#: 常见语言/引擎 → 运行时类型。智能体写了这些值就自动补模板，不算"未定义"。
STANDARD_ENV_KINDS: Dict[str, str] = {
    "python": "python",
    "python3": "python",
    "py": "python",
    "node": "node",
    "nodejs": "node",
    "javascript": "node",
    "js": "node",
    "java": "java",
    "shell": "shell",
    "bash": "shell",
    "sh": "shell",
    "sql": "database",
    "postgres": "database",
    "postgresql": "database",
    "mysql": "database",
}


# --------------------------------------------------------------------------
# 智能体配置
# --------------------------------------------------------------------------

class AgentConfig(BaseModel):
    """学科包的智能体行为配置。"""

    #: 5C 探查允许的搜索提供者，按顺序尝试
    search_providers: List[str] = Field(default_factory=lambda: ["tavily", "serper", "offline"])
    #: 5C 目标库缓存有效期（天），过期后重新联网探查
    outcome_cache_days: int = 30
    #: 每类 5C 至少生成多少条
    min_outcomes_per_category: int = 4
    #: 自动生成后是否需要老师审核
    require_review: bool = True
    #: 面向的学段/层次，影响 5C 探查措辞
    audience: str = "本科生"
    #: 额外探查提示（如"侧重算法与竞赛"）
    research_hints: List[str] = Field(default_factory=list)


# --------------------------------------------------------------------------
# 学科包主体
# --------------------------------------------------------------------------

class SubjectPack(BaseModel):
    pack_version: int = 1
    course: CourseMeta
    levels: List[PackLevel] = Field(default_factory=list)

    ability_dims: List[AbilityDim] = Field(default_factory=list)
    #: task_id -> {dim_id: weight}，权重和归一化到 1
    task_ability: Dict[str, Dict[str, float]] = Field(default_factory=dict)

    outcomes: List[OutcomeItem] = Field(default_factory=list)
    categories: Dict[str, CategoryMeta] = Field(default_factory=dict)

    knowledge: KnowledgeGraph = Field(default_factory=KnowledgeGraph)

    #: task_id -> 阶段列表
    stages: Dict[str, List[StageDef]] = Field(default_factory=dict)

    env_templates: List[EnvTemplate] = Field(default_factory=list)
    agents: AgentConfig = Field(default_factory=AgentConfig)

    # ---------- 校验 ----------

    @model_validator(mode="after")
    def _validate_consistency(self):
        dim_ids = {d.id for d in self.ability_dims}

        # 能力维度 id 唯一
        if len(dim_ids) != len(self.ability_dims):
            raise ValueError("ability_dims 存在重复 id")

        # 任务 id 唯一 + 建立索引
        task_ids: List[str] = []
        for lv in self.levels:
            for t in lv.tasks:
                task_ids.append(t.id)
        if len(set(task_ids)) != len(task_ids):
            raise ValueError("任务 id 存在重复")
        task_set = set(task_ids)

        # task_ability 引用的维度与任务必须存在；权重归一化
        for tid, weights in self.task_ability.items():
            if tid not in task_set:
                raise ValueError(f"task_ability 引用了不存在的任务：{tid}")
            unknown = set(weights) - dim_ids
            if unknown:
                raise ValueError(f"task_ability[{tid}] 引用了未定义的能力维度：{sorted(unknown)}")
            total = sum(weights.values())
            if total <= 0:
                raise ValueError(f"task_ability[{tid}] 权重和必须为正")
            if abs(total - 1.0) > 0.05:
                # 自动归一化，避免手工填写误差导致能力向量失真
                self.task_ability[tid] = {k: round(v / total, 4) for k, v in weights.items()}

        # outcomes 引用的维度必须存在
        for o in self.outcomes:
            unknown = (set(o.requirements) | set(o.weights)) - dim_ids
            if unknown:
                raise ValueError(f"outcome {o.id} 引用了未定义的能力维度：{sorted(unknown)}")
            if not o.requirements:
                raise ValueError(f"outcome {o.id} 必须至少有一个能力门槛 requirements")

        # stages 引用的任务必须存在
        for tid in self.stages:
            if tid not in task_set:
                raise ValueError(f"stages 引用了不存在的任务：{tid}")

        # 实验题必须能找到环境模板。
        # 智能体/LLM 经常会写出 env_id="python3" 这类"标准语言"值，但学科包没声明模板；
        # 这种情况自动补一个标准运行时（自愈，并把模板落进包里），
        # 只有**真的写错**（既不是标准语言、包里也没有）才报错。
        env_ids = {e.id for e in self.env_templates}
        for tid, sts in self.stages.items():
            for st in sts:
                for it in st.items:
                    env_id = it.payload.get("env_id")
                    if not env_id or env_id in env_ids:
                        continue
                    kind = STANDARD_ENV_KINDS.get(str(env_id).strip().lower())
                    if kind is None:
                        raise ValueError(
                            f"题目 {it.id} 引用了未定义的环境模板：{env_id}"
                            f"（包里已有：{sorted(env_ids) or '无'}；"
                            f"标准语言可直接用：{sorted(STANDARD_ENV_KINDS)}）"
                        )
                    self.env_templates.append(
                        EnvTemplate(
                            id=str(env_id),
                            kind=kind,
                            language=str(env_id).strip().lower(),
                            description="引用时自动补齐的标准运行时",
                        )
                    )
                    env_ids.add(str(env_id))
        return self

    # ---------- 便捷访问 ----------

    def all_tasks(self) -> List[PackTask]:
        return [t for lv in self.levels for t in lv.tasks]

    def level_of(self, task_id: str) -> Optional[PackLevel]:
        for lv in self.levels:
            if any(t.id == task_id for t in lv.tasks):
                return lv
        return None

    def max_score(self) -> int:
        return sum(t.reward.total for t in self.all_tasks())

    def stats(self) -> Dict[str, Any]:
        # items 只数学生真正会做的题：草稿、已删除、变式题都不占正常闯关题序，
        # 否则课程卡上显示「64 题」而学生只见到 63 道，老师会觉得对不上账。
        all_items = [it for sts in self.stages.values() for st in sts for it in st.items]
        n_items = sum(1 for it in all_items if not it.hidden)
        by_type: Dict[str, int] = {}
        for it in all_items:
            if it.hidden:
                continue
            by_type[it.type] = by_type.get(it.type, 0) + 1
        by_cat: Dict[str, int] = {}
        for o in self.outcomes:
            by_cat[o.category] = by_cat.get(o.category, 0) + 1
        return {
            "levels": len(self.levels),
            "tasks": len(self.all_tasks()),
            "stages": sum(len(v) for v in self.stages.values()),
            "items": n_items,
            "items_all": len(all_items),
            "items_variant": sum(1 for it in all_items if it.is_variant),
            "items_by_type": by_type,
            "ability_dims": len(self.ability_dims),
            "outcomes": len(self.outcomes),
            "outcomes_by_category": by_cat,
            "knowledge_nodes": len(self.knowledge.nodes),
            "max_score": self.max_score(),
        }
