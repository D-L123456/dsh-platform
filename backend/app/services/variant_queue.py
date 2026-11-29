"""题目保存后自动生成「备选题（变式）」的后台队列。

触发：老师保存题目时（saveStages / add_item），后端对比题目 payload 的指纹，
变了就删掉旧备选（内容变了旧备选的答案必然不再成立——学生会按错误的答案被扣分）
并把这道题入队；worker 串行生成 3 道、逐题校验 + **自答自检**（拿标准答案过一遍
判分插件，判不对的变式直接拒收——自动生成没人审，这是唯一能兜住质量的闸门），
然后写回 pack。

注意：
- worker 全局只有一个，串行处理 —— 校内网关并发一高就 500，不能多开。
- worker 写 pack 前重新 load 一份，尽量缩小"老师同时保存"的竞态窗口
  （仍是 last-writer-wins，但生成只要几秒，撞上的概率很低）。
- 状态记录在 STATUSES，供 /variant-status 轮询；不落库，重启后清空（重排队即可）。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from app.services.packs import get_store

logger = logging.getLogger(__name__)

GENERATED_BY = "variant-agent"

#: course_id -> {item_id: queued|generating|done|failed}
STATUSES: Dict[str, Dict[str, str]] = {}

_queue: Optional[asyncio.Queue] = None
_worker_task: Optional[asyncio.Task] = None

#: 备选题数量：每道原题 3 道。多到用不完、少到 pack 不会膨胀 3 倍以上。
COUNT = 3

SYS = """你是课程的命题老师。任务：为已有题目生成**变式题**（备选题）。

变式的硬要求：
1. 考点完全相同：考同一个知识点、同一个能力，不能换考别的东西。
2. 情境必须不同：换动物/换场景/换数据/换提问角度，学生必须真理解才能答对。
3. 严禁只改数字、只换同义词——那样的变式测的是记性不是理解。
4. 题型、选项数量、答案格式必须与原题一致（单选 answer 是下标整数，
   判断是布尔值，多选是下标数组，填空的 {{n}} 占位符数量与原题相同）。
5. 每题都要给答案和一段简短解析。

只输出 JSON，不要解释文字。"""

TYPE_RULES: Dict[str, str] = {
    "choice": '{"stem":"题干","options":["A项","B项","C项","D项"],"answer":0,"explain":"解析"}',
    "judge": '{"stem":"陈述句","answer":true,"explain":"解析"}',
    "multi_choice": '{"stem":"题干","options":["...","...","...","..."],"answers":[0,2],"partial_credit":true,"explain":"解析"}',
    "fill_blank": '{"stem":"含 {{1}} {{2}} 占位符的题干","blanks":[{"accept":["答案1","同义答案"]},{"accept":["答案2"]}],"explain":"解析"}',
    "line_match": '{"stem":"把…与…配对","pairs":[{"left":"左项","right":"右项"}],"explain":"解析"}',
    "order": '{"stem":"题干","items":["按正确顺序排列的项"],"explain":"解析"}',
    "short_answer": '{"stem":"情境化问答题","background":"一句提示","reference":"参考答案要点","rubric":[{"point":"要点","score":30}],"keywords":["关键词"]}',
}


def fingerprint(payload: Any) -> str:
    return hashlib.sha1(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:16]


def set_status(course_id: str, item_id: str, status: str) -> None:
    STATUSES.setdefault(course_id, {})[item_id] = status


def get_status(course_id: str) -> Dict[str, str]:
    return dict(STATUSES.get(course_id, {}))


def has_variants(course_id: str, item_id: str) -> bool:
    return _has_variants(course_id, item_id)


def enqueue(course_id: str, item_id: str, origin_fp: Optional[str] = None) -> None:
    """入队（同一题在队列里只保留一份）。必须在事件循环内调用。

    origin_fp = 入队时原题 payload 的指纹。生成完要写回时核对它：
    如果老师在这十几秒里又改了题，这份变式就是按旧题生成的，直接作废。
    """
    global _queue, _worker_task
    if origin_fp is None:
        try:
            pack = get_store().load(course_id)
            for sts in pack.stages.values():
                for st in sts:
                    for it in st.items:
                        if it.id == item_id:
                            origin_fp = fingerprint(it.payload)
        except Exception:  # noqa: BLE001
            origin_fp = None
    set_status(course_id, item_id, "queued")
    if _queue is None or _worker_task is None or _worker_task.done():
        _queue = asyncio.Queue()
        _worker_task = asyncio.get_event_loop().create_task(_worker())
    _queue.put_nowait((course_id, item_id, origin_fp))


async def _worker() -> None:
    while True:
        course_id, item_id, origin_fp = await _queue.get()
        try:
            if _has_variants(course_id, item_id):
                set_status(course_id, item_id, "done")
                continue
            set_status(course_id, item_id, "generating")
            n = await _generate(course_id, item_id, origin_fp)
            set_status(course_id, item_id, "done" if n else "failed")
            logger.info("备选自动生成：%s/%s 生成 %d 道", course_id, item_id, n)
        except Exception as exc:  # noqa: BLE001
            logger.warning("备选自动生成失败：%s/%s %s", course_id, item_id, exc)
            set_status(course_id, item_id, "failed")
        finally:
            _queue.task_done()


def _has_variants(course_id: str, item_id: str) -> bool:
    pack = get_store().load(course_id)
    for sts in pack.stages.values():
        for st in sts:
            for it in st.items:
                if "variant" in (it.tags or []) and f"from:{item_id}" in (it.tags or []):
                    return True
    return False


def _variant_count(pack, item_id: str) -> int:
    n = 0
    for sts in pack.stages.values():
        for st in sts:
            for it in st.items:
                if "variant" in (it.tags or []) and f"from:{item_id}" in (it.tags or []):
                    n += 1
    return n


def _show(idx: int, it: Any) -> str:
    p = it.payload or {}
    lines = [f"【题目{idx}】题型：{it.type}", f"题干：{p.get('stem') or p.get('question') or ''}"]
    if it.type in ("choice", "multi_choice"):
        opts = p.get("options") or []
        lines.append("选项：" + "；".join(f"{chr(65+i)}. {o}" for i, o in enumerate(opts)))
        ans = p.get("answer", p.get("answers"))
        if isinstance(ans, list):
            lines.append("正确答案：" + "、".join(chr(65 + int(a)) for a in ans if isinstance(a, int)))
        elif isinstance(ans, int):
            lines.append("正确答案：" + chr(65 + ans))
    elif it.type == "judge":
        lines.append("正确答案：" + ("正确" if p.get("answer") else "错误"))
    elif it.type == "fill_blank":
        blanks = p.get("blanks") or []
        lines.append("空的答案：" + "；".join("/".join(b.get("accept") or []) for b in blanks))
    elif it.type == "line_match":
        pairs = p.get("pairs") or []
        lines.append("原配对：" + "；".join(f"{x.get('left')}→{x.get('right')}" for x in pairs))
    elif it.type == "short_answer":
        lines.append("参考要点：" + str(p.get("reference") or "")[:200])
    if p.get("explain"):
        lines.append("解析：" + str(p["explain"])[:160])
    return "\n".join(lines)


def _check(it: Any, payload: Dict[str, Any], origin_stem: str) -> str:
    """返回空串=通过，否则是拒绝原因。与 tools/gen_variants.py 同一套口径。"""
    stem = str(payload.get("stem") or "").strip()
    t = it.type
    if t != "line_match":
        # 连线题的题干本来就是一句通用话，变不变的是 pairs，不能拿题干判重
        if len(stem) < 8:
            return "题干太短"
        if stem == origin_stem.strip():
            return "题干与原题完全一样"
    if t == "choice":
        opts = payload.get("options")
        if not isinstance(opts, list) or len(opts) < 2:
            return "choice 缺 options"
        if not isinstance(payload.get("answer"), int) or not (0 <= payload["answer"] < len(opts)):
            return "choice 答案下标越界"
    elif t == "judge":
        if not isinstance(payload.get("answer"), bool):
            return "judge 答案必须是布尔"
    elif t == "multi_choice":
        opts = payload.get("options")
        ans = payload.get("answers")
        if not isinstance(opts, list) or len(opts) < 2:
            return "multi_choice 缺 options"
        if not isinstance(ans, list) or len(ans) < 2:
            return "multi_choice 答案至少要两项"
        if any((not isinstance(a, int)) or a >= len(opts) or a < 0 for a in ans):
            return "multi_choice 答案下标越界"
    elif t == "fill_blank":
        blanks = payload.get("blanks")
        n = len(re.findall(r"\{\{\s*\d+\s*\}\}", stem))
        if not isinstance(blanks, list) or not blanks:
            return "fill_blank 缺 blanks"
        if n != len(blanks):
            return f"fill_blank 占位符 {n} 个但 blanks {len(blanks)} 个"
        if any(not (b.get("accept") or []) for b in blanks if isinstance(b, dict)):
            return "fill_blank 有空答案"
    elif t == "line_match":
        pairs = payload.get("pairs")
        origin_pairs = (it.payload or {}).get("pairs") or []
        if not isinstance(pairs, list) or len(pairs) < 2:
            return "line_match 缺 pairs"
        if any(not (x.get("left") and x.get("right")) for x in pairs if isinstance(x, dict)):
            return "line_match 有半对"
        if origin_pairs and len(pairs) != len(origin_pairs):
            return f"line_match 配对数 {len(pairs)}≠原题 {len(origin_pairs)}"
        norm = lambda ps: sorted(f"{x.get('left')}|{x.get('right')}" for x in ps if isinstance(x, dict))
        if origin_pairs and norm(pairs) == norm(origin_pairs):
            return "line_match 配对与原题完全一样"
    elif t == "short_answer":
        if not (payload.get("reference") or payload.get("rubric") or payload.get("keywords")):
            return "short_answer 缺参考/量规/关键词"
    return ""


def _standard_answer(t: str, payload: Dict[str, Any]) -> Any:
    """自答自检用的"标准作答"。返回 None = 该题型不做自检（如简答要过 LLM，太贵）。"""
    if t == "choice":
        return payload.get("answer")
    if t == "judge":
        return payload.get("answer")
    if t == "multi_choice":
        return payload.get("answers")
    if t == "fill_blank":
        return [(b.get("accept") or [""])[0] for b in (payload.get("blanks") or [])]
    return None


async def _generate(course_id: str, item_id: str, origin_fp: Optional[str] = None) -> int:
    from app.services.llm import get_llm
    from app.services.question_types import registry
    from app.services.question_types.base import EvalContext
    from app.schemas.pack import QuestionItem

    store = get_store()
    pack = store.load(course_id)
    src = None
    src_stage_no = None
    for tid, sts in pack.stages.items():
        for st in sts:
            for it in st.items:
                if it.id == item_id and not it.draft and not it.deleted:
                    src, src_stage_no, src_task = it, st.stage, tid
                    break
            if src:
                break
        if src:
            break
    if src is None:
        raise ValueError(f"题目不存在：{item_id}")

    p = src.payload or {}
    stem = str(p.get("stem") or p.get("question") or "")
    if not stem:
        raise ValueError("这道题没有题干，无法生成变式")
    diff = TYPE_RULES.get(src.type, "{...}")

    prompt = (
        f"{_show(1, src)}\n\n"
        f"请为这道题生成 {COUNT} 道**变式题**。考点完全相同、情境必须不同、"
        f"严禁只改数字或同义词。题型与原题一致（{src.type}），每题给答案和解析。\n"
        f"输出 JSON：{{\"items\":[{{\"payload\":{diff}}}]}}，"
        f"payload 结构必须严格照这个来：{diff}"
    )
    data = await get_llm().chat_json(
        [{"role": "system", "content": SYS}, {"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=6000,
        retries=2,
    )
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("模型没有返回 items 数组")

    # 先在锁外把三道变式生成并自检完（LLM 一跑十几秒，绝不能拿着写锁等它，
    # 否则老师这段时间的保存会被卡住），拿锁后只做"核对 + 追加 + 落盘"。
    accepted: List[Dict[str, Any]] = []
    for row in rows[:COUNT]:
        if not isinstance(row, dict):
            continue
        payload = row.get("payload") or {}
        if not isinstance(payload, dict) or not payload:
            continue
        why = _check(src, payload, stem)
        if why:
            logger.info("备选自检（结构）：%s/%s 拒绝：%s", course_id, item_id, why)
            continue
        std = _standard_answer(src.type, payload)
        if std is not None:
            ctx = EvalContext(
                user_id=0, task_id=src_task, stage=src_stage_no,
                course_id=course_id, item={**src.model_dump(), "payload": payload},
                pack=pack.model_dump(mode="json"),
            )
            verdict = await registry.evaluate({**src.model_dump(), "payload": payload}, std, ctx)
            if not verdict.correct:
                logger.info(
                    "备选自检（判分）：%s/%s 拒绝：标准答案判为错误（%s）",
                    course_id, item_id, verdict.feedback[:60] if verdict.feedback else "",
                )
                continue
        accepted.append(payload)

    if not accepted:
        return 0

    # 拿课程写锁：写之前重新核对两件事 ——
    #   ① 题目在生成期间又被老师改了（指纹对不上）→ 这批变式按旧题生成，作废；
    #   ② 期间已经有人给这道题配过备选 → 不重复追加。
    from app.services import pack_ops
    async with pack_ops.lock_for(course_id):
        pack2 = store.load(course_id)
        cur = None
        cur_task, cur_stage_no = None, None
        for tid, sts in pack2.stages.items():
            for st in sts:
                for it in st.items:
                    if it.id == item_id and not it.draft and not it.deleted:
                        cur, cur_task, cur_stage_no = it, tid, st.stage
                        break
                if cur:
                    break
            if cur:
                break
        if cur is None:
            logger.info("备选生成中止：%s/%s 题目已删除", course_id, item_id)
            return 0
        if origin_fp and variant_queue_fp(cur.payload) != origin_fp:
            logger.info("备选生成中止：%s/%s 题目在生成期间又被编辑，按旧题生成的变式作废", course_id, item_id)
            return 0
        if _variant_count(pack2, item_id):
            logger.info("备选生成中止：%s/%s 已有备选（可能老师手工配过）", course_id, item_id)
            return 0
        target_stage = next(s for s in pack2.stages[cur_task] if s.stage == cur_stage_no)
        n = _variant_count(pack2, item_id)
        for payload in accepted:
            n += 1
            target_stage.items.append(QuestionItem(
                id=f"{item_id}-a{n}",
                type=cur.type,
                title=cur.title,
                points=cur.points,
                payload=payload,
                tags=[t for t in (cur.tags or []) if t != "variant"] + ["variant", f"from:{item_id}"],
                generated_by=GENERATED_BY,
                draft=False,
            ))
        store.save(pack2, course_id=course_id)
    return len(accepted)


def variant_queue_fp(payload: Any) -> str:
    return fingerprint(payload)
