"""题型插件体系 —— 学科通用化的基石。

设计目标
--------
1. 老师在前端"选题型 → 填表单"，表单由 `editor_schema` 自动渲染，后端零改动即可新增题型。
2. 判题从"比对 SQL 字符串"泛化为可插拔的 `evaluate()`，覆盖客观题 / 主观题 / 实验题。
3. 每个题型自带 `editor_schema`（JSON Schema），后台据此生成出题表单。
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class TypeCategory(str, Enum):
    OBJECTIVE = "objective"      # 客观题：可规则判分
    SUBJECTIVE = "subjective"    # 主观题：需 LLM rubric 判分
    LAB = "lab"                  # 实验题：需沙箱执行
    STRUCTURE = "structure"      # 结构题：建表 / ER / UML
    INTERACTIVE = "interactive"  # 交互题：连线 / 排序 / 修复


@dataclass
class Verdict:
    """判题结果。score 支持部分分（0-100）。"""

    correct: bool
    score: int = 0
    feedback: str = ""
    breakdown: Dict[str, Any] = field(default_factory=dict)
    detail: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "correct": self.correct,
            "score": self.score,
            "feedback": self.feedback,
            "breakdown": self.breakdown,
            "detail": self.detail,
        }


@dataclass
class EvalContext:
    """判题上下文。db / llm / runtime 由调用方按需注入，插件不必关心来源。"""

    user_id: int = 0
    task_id: str = ""
    stage: int = 0
    item: Dict[str, Any] = field(default_factory=dict)
    course_id: str = ""
    pack: Dict[str, Any] = field(default_factory=dict)
    db: Any = None
    llm: Any = None
    runtime: Any = None
    #: 是否为老师主动发起的可信执行（试跑参考解法 / 后台预览）。
    #: RUNTIME_BACKEND=local_teacher_only 时只有 trusted=True 才会真正跑代码。
    trusted: bool = False


class QuestionType(ABC):
    """题型插件基类。"""

    id: str = ""
    label: str = ""
    icon: str = "❓"
    category: TypeCategory = TypeCategory.OBJECTIVE
    description: str = ""

    #: 出题表单的 JSON Schema —— 老师后台据此自动渲染
    editor_schema: Dict[str, Any] = {}

    #: 学生端渲染器标识（前端 question-types/registry.ts 里注册）
    renderer: str = ""

    #: 是否需要实验环境
    needs_runtime: bool = False

    def to_meta(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "icon": self.icon,
            "category": self.category.value,
            "description": self.description,
            "editor_schema": self.editor_schema,
            "renderer": self.renderer or self.id,
            "needs_runtime": self.needs_runtime,
        }

    @abstractmethod
    async def evaluate(self, answer: Any, ctx: EvalContext) -> Verdict:
        """对学生的作答 `answer` 判分。"""

    # -- 可选钩子 ---------------------------------------------------------
    async def validate_item(self, payload: Dict[str, Any]) -> List[str]:
        """出题时的服务端校验，返回错误列表（空=通过）。"""
        return []

    async def validate_for_generation(self, payload: Dict[str, Any]) -> List[str]:
        """AI 自动出题的额外约束（默认等价于 validate_item）。

        提示词约束不住模型 —— 模型会漏字段、会退回到自己熟悉的写法。
        所以"AI 出的题必须长什么样"最终靠这里拦，而不是靠 prompt 祈祷。
        """
        return await self.validate_item(payload)

    def default_payload(self) -> Dict[str, Any]:
        return {}


# --------------------------------------------------------------------------
# 文本归一化工具（客观题判分共用）
# --------------------------------------------------------------------------

_WS = re.compile(r"\s+")


def normalize_text(s: Any, *, case: bool = False, strip_punct: bool = False) -> str:
    """通用文本归一化：全角转半角、压缩空白、可选大小写与标点处理。"""
    if s is None:
        return ""
    t = str(s)
    # 全角 -> 半角
    out = []
    for ch in t:
        code = ord(ch)
        if code == 0x3000:
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    t = "".join(out)
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    if strip_punct:
        t = re.sub(r"[;；,，。.、'\"`]", "", t)
    t = _WS.sub(" ", t).strip()
    if not case:
        t = t.lower()
    return t


_LINE_COMMENT = re.compile(r"--[^\n]*")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


def strip_sql_comments(s: Any) -> str:
    """剥离 SQL 注释。

    这一步对 `sql_guide` 至关重要：学生编辑器里的初始内容就是带注释的
    脚手架（`guide.join('\\n')`），若不剥离注释，学生即使写对了也会被判错。
    """
    t = str(s or "")
    t = _BLOCK_COMMENT.sub(" ", t)
    t = _LINE_COMMENT.sub(" ", t)
    return t


def normalize_sql(s: Any) -> str:
    """SQL 专用归一化：剥离注释、忽略大小写、压缩空白、去掉结尾分号。

    注意：不做语义等价判断（那需要数据库），只做表面的规范化比较。
    """
    t = normalize_text(strip_sql_comments(s))
    t = t.rstrip(";").strip()
    t = re.sub(r"\s*([(),=<>+\-*/])\s*", r"\1", t)
    t = _WS.sub(" ", t).strip()
    return t


def sql_statements(s: Any) -> List[str]:
    """把脚本拆成独立语句（已剥离注释、归一化），用于容错比对。"""
    body = normalize_sql(s)
    if not body:
        return []
    parts = [p.strip() for p in body.split(";")]
    return [p for p in parts if p]


def sql_tokens(s: Any) -> List[str]:
    """提取 SQL 关键字序列（先剥离注释，避免注释里的英文词污染关键字集）。"""
    t = normalize_text(strip_sql_comments(s))
    return re.findall(r"[a-z_]+", t)


def seq_equal(a: List[Any], b: List[Any]) -> bool:
    return len(a) == len(b) and all(x == y for x, y in zip(a, b))
