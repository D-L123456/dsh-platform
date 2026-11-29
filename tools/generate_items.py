"""出题 CLI：让智能体按「知识点 + 题型」出题，老师审核后再入库。

用法：

    # 只出题、打印建议稿（默认，不写盘）
    python tools/generate_items.py --course discrete-math --task 1.1 --type fill_blank --count 2

    # 批量出题：一次跑多个任务，出好的先进"待审草稿"（学生看不到），老师到后台逐题通过
    python tools/generate_items.py --course database --tasks 1.1,1.2,1.3 --type choice \
        --count 3 --draft --apply

    # 老师审完（或在命令行确认过）后直接发布入库
    python tools/generate_items.py --course discrete-math --task 1.1 --type fill_blank \
        --count 2 --stage 1 --apply --stage-title "进阶：填空（命题符号化）"

要点：
- 默认 **--draft**（待审）是本脚本推荐的用法：批量出题的成本很低，但"审核必须有人"，
  所以生成的题目先进草稿队列 —— 学生看不到、不判分、也不挡通关，老师逐题通过后才生效；
- 题目必须过题型插件的 validate_item 才会被判为「可用」，不合格的会单独列出来；
- 默认 dry-run，只有 --apply 才落盘；落盘前会重走 SubjectPack 强校验；
- 出题只依赖知识点，因此换学科、换题型都不需要改这个脚本。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.pack import QuestionItem, StageDef, SubjectPack  # noqa: E402
from app.services.agents import ItemAgent  # noqa: E402
from app.services.llm import LLMUnavailable  # noqa: E402
from app.services.packs import get_store  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="智能体出题（老师审核后入库）")
    p.add_argument("--course", required=True, help="学科包 id")
    p.add_argument("--task", default="", help="任务 id，如 1.1")
    p.add_argument("--tasks", default="", help="批量：逗号分隔的多个任务 id（如 1.1,1.2,1.3）")
    p.add_argument("--type", required=True, help="题型 id，如 fill_blank / short_answer / choice")
    p.add_argument("--count", type=int, default=2, help="题目数量（默认 2）")
    p.add_argument("--difficulty", type=int, default=3, help="难度 1-5（默认 3）")
    p.add_argument("--stage", type=int, default=1, help="入库到哪个阶段（默认 1）")
    p.add_argument("--stage-title", default="", help="阶段标题（新建阶段时用）")
    p.add_argument("--apply", action="store_true", help="真正写盘（默认只打印建议稿）")
    p.add_argument("--draft", action="store_true",
                   help="写成待审草稿（draft=true）：学生看不到，老师在后台逐题通过后再发布")
    p.add_argument("--publish", action="store_true",
                   help="明确按已审发布（默认在 --apply 时为草稿；两个都给则发布优先）")
    p.add_argument("--out", default="", help="把建议稿写到 JSON 文件")
    return p


def _task_ids(args: argparse.Namespace) -> list[str]:
    """"--tasks a,b,c" 与 "--task a" 两种写法都支持（批量出题时用前者）。"""
    ids = [t.strip() for t in (args.tasks or "").split(",") if t.strip()]
    if args.task and args.task not in ids:
        ids.insert(0, args.task)
    return ids


async def run_one(args: argparse.Namespace, pack, task_id: str, store) -> int:
    task = next((t for lv in pack.levels for t in lv.tasks if t.id == task_id), None)
    if task is None:
        print("任务不存在：" + task_id)
        return 2
    kp_ids = pack.knowledge.task_node_map.get(task_id) or []
    nodes = {n.id: n for n in pack.knowledge.nodes}
    kps = [nodes[i] for i in kp_ids if i in nodes] or []
    if not kps:
        print("该任务没有关联知识点，无法出题（先在后台『关卡与任务』里绑定知识点）")
        return -3

    existing = [
        i.payload.get("stem", "")[:40]
        for st in pack.stages.get(task_id, [])
        for i in st.items
    ]

    agent = ItemAgent()
    per = max(1, args.count // len(kps))
    good, bad = [], []
    for kp in kps:
        try:
            res = await agent.generate_and_validate(
                course_name=pack.course.name,
                knowledge_point=kp.name,
                knowledge_desc=kp.description or kp.goal or "",
                type_id=args.type,
                count=per,
                difficulty=args.difficulty,
                existing_stems=existing,
            )
        except LLMUnavailable as exc:
            print("出题服务不可用：" + str(exc)[:200])
            return -4
        print("  知识点「" + kp.name + "」：生成 " + str(res["generated"]) + "，可用 " + str(res["accepted"]))
        good.extend(res["items"])
        bad.extend(res["rejected"])
        # 同一次运行里已经出过的题干也算"重复"，后面的题要避开（否则一次批量就能出好几道近似题）
        existing.extend(
            str(i.get("payload", {}).get("stem", ""))[:40] for i in res["items"]
        )

    if bad:
        print("未通过校验（需人工处理）：")
        for b in bad:
            print("   - " + str(b.get("title")) + "：" + "；".join(b.get("problems") or []))

    as_draft = bool(args.draft or (args.apply and not args.publish))
    print("\n建议稿（请老师逐题审核，尤其核对答案与解析）：")
    print(json.dumps(good, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(good, ensure_ascii=False, indent=2), encoding="utf-8")
        print("已写出建议稿：" + args.out)

    if not args.apply:
        print("\n（预览模式，未写盘；确认无误后加 --apply 入库）")
        return 0

    stages = pack.stages.setdefault(task_id, [])
    target = next((s for s in stages if s.stage == args.stage), None)
    if target is None:
        target = StageDef(stage=args.stage, title=args.stage_title or ("阶段 " + str(args.stage)), items=[])
        stages.append(target)
        stages.sort(key=lambda s: s.stage)
    elif args.stage_title:
        target.title = args.stage_title
    # id 要避开已有题目：草稿可能和已发布题同阶段共存，撞 id 会让判分记录串题
    used = {i.id for s in stages for i in s.items}
    base = len(target.items)
    n = 0
    for k, it in enumerate(good):
        while f"{task_id}-{args.stage}-{base + k + 1 + n}" in used:
            n += 1
        iid = f"{task_id}-{args.stage}-{base + k + 1 + n}"
        used.add(iid)
        target.items.append(
            QuestionItem(
                id=iid,
                type=it["type"],
                title=it.get("title", ""),
                payload=it["payload"],
                generated_by="item-agent",
                draft=as_draft,
            )
        )

    return len(good)


async def main() -> int:
    args = build_parser().parse_args()
    store = get_store()
    if not store.exists(args.course):
        print("学科包不存在：" + args.course)
        return 2
    pack = store.load(args.course).model_copy(deep=True)

    ids = _task_ids(args)
    if not ids:
        print("请用 --task 或 --tasks 指定任务")
        return 2
    if len(ids) > 1 and not args.apply:
        print("批量出题（" + str(len(ids)) + " 个任务）：预览模式只打印建议稿\n")

    total = 0
    for tid in ids:
        print("== 任务 " + tid + " ==")
        got = await run_one(args, pack, tid, store)
        if got < 0:
            return abs(got)
        total += got

    if not args.apply:
        print("\n（预览模式，未写盘；确认无误后加 --apply，配合 --draft 先进待审队列）")
        return 0

    try:
        pack = SubjectPack.model_validate(pack.model_dump())
    except Exception as exc:  # noqa: BLE001
        print("学科包校验失败，已放弃写入：" + str(exc)[:200])
        return 5
    store.save(pack)
    state = "待审草稿（学生看不到，老师后台逐题通过）" if (args.draft or not args.publish) else "已发布题目"
    print("\n已写入 " + str(total) + " 道" + state + " → packs/" + args.course + ".yaml"
          + "（任务 " + "、".join(ids) + "）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
