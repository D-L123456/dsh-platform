"""题型插件包。

导入本包即完成所有内置题型的注册。
"""

from .base import (  # noqa: F401
    EvalContext,
    QuestionType,
    TypeCategory,
    Verdict,
    normalize_sql,
    normalize_text,
    sql_tokens,
)
from .registry import register, registry  # noqa: F401

# 导入内置题型以触发 @register
from . import builtin  # noqa: F401,E402

__all__ = [
    "EvalContext",
    "QuestionType",
    "TypeCategory",
    "Verdict",
    "normalize_sql",
    "normalize_text",
    "sql_tokens",
    "register",
    "registry",
]
