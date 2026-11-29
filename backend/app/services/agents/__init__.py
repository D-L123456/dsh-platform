"""智能体层。

| 智能体 | 职责 | 老师做什么 |
|---|---|---|
| `AbilityAgent`  | 从知识点树拆解能力维度 + 生成任务权重矩阵 | 审核/改名 |
| `OutcomeAgent`  | 联网探查 5C（课赛证研岗）并映射能力门槛 | 审核/删改 |
| `ItemAgent`     | 按题型生成题目（题干/选项/干扰项/解析） | 选题型/改内容 |
| `ContentAgent`  | 教材小节 → 知识点划分草稿（LLM 主路 + 规则兜底） | 审核草稿后应用 |
| `GraderAgent`   | 主观题 rubric 批改（见 services/llm.grade_rubric） | 给评分点 |
"""

from .ability import AbilityAgent  # noqa: F401
from .content import ContentAgent  # noqa: F401
from .item import ItemAgent  # noqa: F401
from .outcome import OutcomeAgent  # noqa: F401

__all__ = ["AbilityAgent", "OutcomeAgent", "ItemAgent", "ContentAgent"]
