"""变式题 = 某道原题的「备选」，不是阶段里的又一道新题。

为什么要这么定位：把变式题当成阶段里的普通题，学生就会在正常进度里随机
撞到它，题量虚增；而老师真正的诉求是**防穷举** —— 学生第一次做错、系统把
正确答案讲透了，他再点「重试」照抄一遍就能过。把这道题换成同考点、不同
情境的变式，第二次作答才有意义。

数据形态沿用既有约定，**零表迁移、零新字段**：

- 变式题存在**同一阶段的 items** 里，tags 带 ``variant`` + ``from:<原题id>``
  （生成接口见 admin.agent_generate_variants）；
- ``QuestionItem.hidden`` 让变式题不进正常闯关题序（见 schemas/pack.py）；
- 「这道题要不要换」只看 ``stage_submissions`` 里那一行的 ``is_correct``：
  一行 = 一道题的最新状态（提交是 upsert），所以读到的永远是**最近一次**；
- 学生答变式题时，提交把作答**归一写到原题的 item_id** 上（见
  api/v1/submission.py）。于是阶段分母、能力图谱、通关判定全部沿用原口径，
  不会出现「多出半道题、分母对不上」的问题。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

if TYPE_CHECKING:  # pragma: no cover - 仅类型标注，避免与 schemas 循环导入
    from app.models.learning import StageSubmission
    from app.schemas.pack import QuestionItem, SubjectPack

#: 变式题标签
VARIANT_TAG = "variant"
#: 「基于哪道原题生成」的标签前缀
FROM_PREFIX = "from:"


def source_of(item: "QuestionItem") -> str:
    """这道变式题基于哪道原题生成；不是变式题就返回空串。"""
    for tag in item.tags or []:
        if tag.startswith(FROM_PREFIX):
            return tag[len(FROM_PREFIX):]
    return ""


def is_variant(item: "QuestionItem") -> bool:
    return VARIANT_TAG in (item.tags or [])


def variant_pool(pack: "SubjectPack") -> Dict[str, List["QuestionItem"]]:
    """原题 id → 它的备选（变式）列表，按 id 排序保证每次顺序稳定。

    草稿和已删除的变式不算：老师还没审的题不能拿去糊学生。
    """
    pool: Dict[str, List["QuestionItem"]] = {}
    for sts in (pack.stages or {}).values():
        for st in sts:
            for it in st.items or []:
                if not is_variant(it) or it.draft or it.deleted:
                    continue
                src = source_of(it)
                if not src:
                    continue
                pool.setdefault(src, []).append(it)
    for items in pool.values():
        items.sort(key=lambda x: x.id)
    return pool


def alias_map(pack: "SubjectPack") -> Dict[str, Tuple[str, int]]:
    """变式题 id → (原题 id, 原题所在阶段)。

    提交时用它把"学生答的是变式"翻译回"他答的是哪道原题"，同时拿到阶段号：
    变式题理论上和原题同段，但老师可以在生成时指定 stage，所以不能假设。
    """
    # 只有**非变式题**才能当原题：防止「变式的变式」把自己接成一条链，
    # 那样归一写库会落到一道同样 hidden 的题上，分母立刻对不上。
    stage_of_source: Dict[str, int] = {}
    pending: List[Tuple[str, str]] = []
    for sts in (pack.stages or {}).values():
        for st in sts:
            for it in st.items or []:
                if is_variant(it):
                    # 草稿/已删除的变式不接受作答：学生清单里根本看不到它，
                    # 拿到 id 也不该能提交（和草稿题不判分是同一条规矩）。
                    if it.draft or it.deleted:
                        continue
                    src = source_of(it)
                    if src:
                        pending.append((it.id, src))
                else:
                    stage_of_source[it.id] = st.stage
    return {
        vid: (src, stage_of_source[src])
        for vid, src in pending
        if src in stage_of_source
    }


def pick_retry_variant(
    variants: List["QuestionItem"], attempt: int
) -> Optional["QuestionItem"]:
    """按已作答次数轮换，别让学生两次重试都撞到同一道变式。

    ``attempt`` 是这道题**已经作答过的次数**（stage_submissions.attempt_count）。
    第 1 次答错后重进 → attempt=1 → 第 1 道；再错 → attempt=2 → 第 2 道……
    备选只有一道时就一直是它（老师没配更多，不能凭空变出来）。
    """
    if not variants:
        return None
    n = len(variants)
    return variants[(max(1, int(attempt or 1)) - 1) % n]


def retry_overrides(
    pack: "SubjectPack", wrong: Dict[str, int]
) -> Dict[str, "QuestionItem"]:
    """原题 id → 本次应该顶替它下发的变式题。

    ``wrong`` = {原题 id: 已作答次数}，只包含「最近一次作答是错的」的题。
    做对的题、没做过的题都不在 overrides 里 —— 学生重进本关时它们保持原样。
    """
    if not wrong:
        return {}
    pool = variant_pool(pack)
    out: Dict[str, "QuestionItem"] = {}
    for item_id, attempt in wrong.items():
        chosen = pick_retry_variant(pool.get(item_id) or [], attempt)
        if chosen is not None:
            out[item_id] = chosen
    return out


async def attempt_state(
    db: AsyncSession, user_id: int, course_id: str, valid_ids: Iterable[str]
) -> Tuple[Dict[str, int], set]:
    """读该学生在这门课里的作答状态，一次查询出两件事。

    返回 ``(wrong, passed_by_variant)``：

    - ``wrong`` = {原题 id: 已作答次数}，只含**最近一次作答仍是错的**题；
    - ``passed_by_variant`` = 用变式题答对的那些原题 id。

    第二个为什么要单独给：学生答对变式后，原题会被恢复下发（因为他已经掌握了），
    但库里那条作答的答案属于变式题、不能回填到原题上。前端如果不知道
    "这题已经用变式通过了"，会把它显示成未作答 —— 学生顺手再答一次，
    分数反而被自己打下去。

    ``valid_ids`` 限定成当前课程包里真实存在的原题：题库改过之后，
    历史记录里可能留着已经删掉的 item_id，那些不该再触发换题。
    """
    from app.models.learning import StageSubmission

    wanted = set(valid_ids)
    if not wanted:
        return {}, set()
    rows = (
        await db.execute(
            select(
                StageSubmission.item_id,
                StageSubmission.attempt_count,
                StageSubmission.is_correct,
                StageSubmission.detail,
            ).where(
                StageSubmission.user_id == user_id,
                StageSubmission.course_id == course_id,
            )
        )
    ).all()
    wrong: Dict[str, int] = {}
    passed: set = set()
    for item_id, attempts, correct, detail in rows:
        if item_id not in wanted:
            continue
        if correct:
            if (detail or {}).get("variant_item_id"):
                passed.add(item_id)
            continue
        wrong[item_id] = int(attempts or 1)
    return wrong, passed
