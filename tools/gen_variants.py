"""给一门课的每道题批量配「备选题（变式题）」。

背景：学生答错后要点「换题重做」，前提是这道题**有备选**。寄生虫课 170 道题里
只有 22 道配了备选，其余点了只会提示"题库里还没有备选题"。

做法：按题型分批（同批同类型，prompt 才写得准），一次让模型产出 3~4 道变式，
逐题校验 payload 结构，通过就 append 成 tags=[variant, from:<原题>] 的隐藏题
（hidden 是 QuestionItem 的属性，由 tags 推导）。每批存一次盘，中断可续跑。

用法：
    D:/python/python.exe tools/gen_variants.py [course_id] [--batch 3] [--limit N] [--types choice,judge] [--dry]

只读/写 pack YAML，不碰数据库；跑完重启后端才会生效（pack 有进程内缓存）。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / "backend" / ".env")

from app.schemas.pack import QuestionItem  # noqa: E402
from app.services.llm import get_llm  # noqa: E402
from app.services.packs import get_store  # noqa: E402

SYS = """你是兽医寄生虫学课程的命题老师。任务：为已有题目生成**变式题**（备选题）。

变式的硬要求：
1. 考点完全相同：考同一个知识点、同一个能力，不能换考别的东西。
2. 情境必须不同：换动物/换场景/换数据/换提问角度，学生必须真理解才能答对。
3. 严禁只改数字、只换同义词 —— 那样的变式测的是记性不是理解。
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
    "short_answer": '{"stem":"情境化问答题","background":"一句提示","reference":"参考答案要点","rubric":[{"point":"要点","score":30}],"keywords":["关键词"]}',
}


def show_item(idx: int, it: QuestionItem) -> str:
    p = it.payload or {}
    lines = [f"【题目{idx}】题型：{it.type}"]
    lines.append(f"题干：{p.get('stem') or p.get('question') or ''}")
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


def check(it: QuestionItem, payload: Dict[str, Any], origin_stem: str) -> str:
    """返回空串=通过，否则是拒绝原因。"""
    stem = str(payload.get("stem") or "").strip()
    t = it.type
    # 连线题的题干本来就是一句通用话（"把…配对"），变不变的是 pairs；
    # 用题干判重会把所有合法变式误杀。
    if t != "line_match":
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
        # 配对内容和原题一模一样 = 没换情境
        norm = lambda ps: sorted(f"{x.get('left')}|{x.get('right')}" for x in ps if isinstance(x, dict))
        if origin_pairs and norm(pairs) == norm(origin_pairs):
            return "line_match 配对与原题完全一样"
    elif t == "short_answer":
        if not (payload.get("reference") or payload.get("rubric") or payload.get("keywords")):
            return "short_answer 缺参考/量规/关键词"
    return ""


async def gen_batch(items: List[QuestionItem], types: str) -> Dict[str, Dict[str, Any]]:
    body = "\n\n".join(show_item(i + 1, it) for i, it in enumerate(items))
    prompt = (
        f"{body}\n\n请为上面 {len(items)} 道题各生成 1 道变式题。\n"
        f"输出 JSON：{{\"items\":[{{\"ref\":1,\"payload\":{types},\"why\":\"一句话说明变了什么\"}}]}}\n"
        f"其中 payload 的结构必须严格照这个来：{types}"
    )
    data = await get_llm().chat_json(
        [{"role": "system", "content": SYS}, {"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=6000,
        retries=2,
    )
    out: Dict[str, Dict[str, Any]] = {}
    rows = data.get("items") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, dict):
            continue
        ref = row.get("ref")
        payload = row.get("payload") or row
        if not isinstance(ref, int) or not (1 <= ref <= len(items)):
            continue
        out[items[ref - 1].id] = {"payload": payload, "why": str(row.get("why") or "")[:120]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("course_id", nargs="?", default="c-xjp59n")
    ap.add_argument("--batch", type=int, default=3)
    ap.add_argument("--limit", type=int, default=0, help="最多处理多少道原题（调试用）")
    ap.add_argument("--types", default="", help="只跑这些题型，逗号分隔")
    ap.add_argument("--dry", action="store_true", help="只跑不存盘")
    args = ap.parse_args()

    store = get_store()
    pack = store.load(args.course_id)

    # 已有备选的原题 -> 跳过
    has_variant = set()
    for _tid, sts in pack.stages.items():
        for st in sts:
            for it in st.items:
                for tag in it.tags or []:
                    if tag.startswith("from:"):
                        has_variant.add(tag[5:])

    todo: List[tuple[str, int, QuestionItem]] = []
    for tid, sts in pack.stages.items():
        for st in sts:
            for it in st.items:
                if it.draft or it.deleted or "variant" in (it.tags or []):
                    continue
                if it.id in has_variant:
                    continue
                if args.types and it.type not in args.types.split(","):
                    continue
                todo.append((tid, st.stage, it))

    if args.limit:
        todo = todo[: args.limit]
    print(f"待补备选：{len(todo)} 道", flush=True)

    ok = skip = fail = 0
    # 先按题型分组再分批：混批时不同类型的题会被静默丢掉（上一版的真 bug），
    # 任务/阶段是交错的，todo 顺序里 choice/judge/fill… 混在一起。
    by_type: Dict[str, List[tuple]] = {}
    for row in todo:
        by_type.setdefault(row[2].type, []).append(row)
    done = 0
    for ttype, group in by_type.items():
        rule = TYPE_RULES.get(ttype, "{...}")
        for start in range(0, len(group), args.batch):
            chunk = group[start: start + args.batch]
            items = [c[2] for c in chunk]
            t0 = time.time()
            try:
                got = asyncio.run(gen_batch(items, rule))
            except Exception as exc:  # noqa: BLE001
                print(f"[{done+len(chunk)}/{len(todo)}] 批次失败：{type(exc).__name__}: {exc}", flush=True)
                fail += len(items)
                done += len(chunk)
                continue
            for tid, stage, src in chunk:
                row = got.get(src.id)
                if not row:
                    print(f"  - {src.id} 未返回", flush=True)
                    fail += 1
                    continue
                why = check(src, row["payload"], str((src.payload or {}).get("stem") or ""))
                if why:
                    print(f"  - {src.id} 拒绝：{why}", flush=True)
                    skip += 1
                    continue
                st = next(s for s in pack.stages[tid] if s.stage == stage)
                n = sum(
                    1 for it in st.items
                    if "variant" in (it.tags or []) and f"from:{src.id}" in (it.tags or [])
                )
                st.items.append(QuestionItem(
                    id=f"{src.id}-alt{n + 1}",
                    type=src.type,
                    title=src.title,
                    points=src.points,
                    payload=row["payload"],
                    tags=[t for t in (src.tags or []) if t != "variant"] + ["variant", f"from:{src.id}"],
                    generated_by="variant-agent",
                    draft=False,
                ))
                ok += 1
                print(f"  + {src.id} [{src.type}] {row['why']}", flush=True)
        if not args.dry:
            store.save(pack, course_id=args.course_id)
        done += len(chunk)
        print(f"[{done}/{len(todo)}] {time.time()-t0:.1f}s "
              f"ok={ok} skip={skip} fail={fail}", flush=True)

    print(f"\n完成：新增 {ok}，拒绝 {skip}，失败 {fail}", flush=True)


if __name__ == "__main__":
    main()
