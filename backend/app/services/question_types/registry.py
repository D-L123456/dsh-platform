"""题型插件注册表。

用法::

    from app.services.question_types import registry

    qt = registry.get("choice")           # 取题型
    metas = registry.list_meta()          # 供老师后台渲染题型选择器
    verdict = await registry.evaluate(item, answer, ctx)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Type

from .base import EvalContext, QuestionType, TypeCategory, Verdict

_REGISTRY: Dict[str, QuestionType] = {}


def register(cls: Type[QuestionType]) -> Type[QuestionType]:
    """类装饰器：把题型插件登记进注册表。"""
    if not cls.id:
        raise ValueError(f"{cls.__name__} 必须定义 id")
    if cls.id in _REGISTRY:
        raise ValueError(f"题型 id 重复：{cls.id}")
    _REGISTRY[cls.id] = cls()
    return cls


class _Registry:
    @staticmethod
    def get(type_id: str) -> Optional[QuestionType]:
        return _REGISTRY.get(type_id)

    @staticmethod
    def require(type_id: str) -> QuestionType:
        qt = _REGISTRY.get(type_id)
        if qt is None:
            raise KeyError(f"未注册的题型：{type_id}（可用：{', '.join(sorted(_REGISTRY))}）")
        return qt

    @staticmethod
    def all() -> Dict[str, QuestionType]:
        return dict(_REGISTRY)

    @staticmethod
    def list_meta() -> List[Dict[str, Any]]:
        """题型清单，按类别分组返回，供后台出题表单使用。"""
        order = {
            TypeCategory.OBJECTIVE.value: 0,
            TypeCategory.INTERACTIVE.value: 1,
            TypeCategory.STRUCTURE.value: 2,
            TypeCategory.LAB.value: 3,
            TypeCategory.SUBJECTIVE.value: 4,
        }
        metas = [qt.to_meta() for qt in _REGISTRY.values()]
        metas.sort(key=lambda m: (order.get(m["category"], 99), m["id"]))
        return metas

    @staticmethod
    def grouped_meta() -> Dict[str, List[Dict[str, Any]]]:
        out: Dict[str, List[Dict[str, Any]]] = {}
        for m in _Registry.list_meta():
            out.setdefault(m["category"], []).append(m)
        return out

    @staticmethod
    async def evaluate(
        item: Dict[str, Any],
        answer: Any,
        ctx: Optional[EvalContext] = None,
        *,
        type_id: Optional[str] = None,
    ) -> Verdict:
        """统一判题入口。`item` 至少含 {type, payload}。"""
        tid = type_id or item.get("type") or ""
        qt = _REGISTRY.get(tid)
        if qt is None:
            return Verdict(correct=False, score=0, feedback=f"未知题型：{tid}")
        ctx = ctx or EvalContext()
        # 本次判题的题目以入参 item 为准。若调用方复用了同一个 ctx 处理多题，
        # 这里必须覆盖——否则第 2 题之后会拿第 1 题的 payload 判分。
        ctx.item = item
        try:
            return await qt.evaluate(answer, ctx)
        except Exception as exc:  # 判题异常不应中断答题流程
            return Verdict(correct=False, score=0, feedback=f"判题异常：{exc}")

    @staticmethod
    async def validate_item(type_id: str, payload: Dict[str, Any]) -> List[str]:
        qt = _REGISTRY.get(type_id)
        if qt is None:
            return [f"未知题型：{type_id}"]
        return await qt.validate_item(payload or {})

    @staticmethod
    async def validate_generation(type_id: str, payload: Dict[str, Any]) -> List[str]:
        """AI 出题专用的更严校验（默认回落到 validate_item）。"""
        qt = _REGISTRY.get(type_id)
        if qt is None:
            return [f"未知题型：{type_id}"]
        return await qt.validate_for_generation(payload or {})


registry = _Registry()
