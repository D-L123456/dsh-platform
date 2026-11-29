"""教材接入 CLI：把教材挂到学科包知识点的 resources 上。

用法：

    # 预览（不写盘）
    python tools/ingest_textbook.py --course database --from-db

    # 落盘（正文存 packs/_textbook/<course>.json，同时写回学科包 YAML）
    python tools/ingest_textbook.py --course database --from-db --apply

    # 从文件导入（.md / .txt / .docx / .pdf 都行；按标题切节，用知识点名兜底匹配）
    python tools/ingest_textbook.py --course discrete-math --file "讲义.md" --apply
    python tools/ingest_textbook.py --course database --pdf "第4章.pdf" --apply

    # 从结构化 JSON 导入（智能体产出的内容）
    python tools/ingest_textbook.py --course discrete-math --sections sec.json --apply

说明：默认是 dry-run；只有显式 --apply 才会改文件。改之前会重新走一遍 SubjectPack 校验。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.pack import SubjectPack  # noqa: E402
from app.services import textbook as tb  # noqa: E402
from app.services.packs import get_store  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="教材接入：教材 → 学科包知识点资源")
    p.add_argument("--course", default="database", help="学科包 id（packs/<id>.yaml）")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--from-db", action="store_true", help="从旧系统教材表读（默认）")
    src.add_argument("--docx", default="", help="从 .docx 解析")
    src.add_argument("--md", default="", help="从 .md / .txt 解析（按标题切节）")
    src.add_argument("--pdf", default="", help="从 .pdf 解析（只认文字层；扫描版请先 OCR）")
    src.add_argument("--file", default="", help="按后缀自动选：.md/.txt/.docx/.pdf 都行")
    src.add_argument("--sections", default="", help="从结构化 JSON 读（[{title,content,node_ids}]）")
    p.add_argument("--apply", action="store_true", help="真正写盘（默认只预览）")
    p.add_argument("--no-replace", action="store_true", help="保留历史资源，追加而不是替换")
    p.add_argument("--report", default="", help="把结果报告写到该 JSON 文件")
    return p


async def load_sections(args) -> tuple[list, str]:
    if args.file:
        return tb.parse_any(args.file), "file:" + args.file
    if args.docx:
        return tb.parse_docx(args.docx), "docx:" + args.docx
    if args.md:
        return tb.parse_markdown(args.md), "md:" + args.md
    if args.pdf:
        return tb.parse_pdf(args.pdf), "pdf:" + args.pdf
    if args.sections:
        data = json.loads(Path(args.sections).read_text(encoding="utf-8"))
        items = data.get("sections") if isinstance(data, dict) else data
        return tb.sections_from_payload(items or []), "sections:" + args.sections
    sections, note = await tb.load_sections_from_db()
    return sections, ("db" + ("（" + note + "）" if note else ""))


async def main() -> int:
    args = build_parser().parse_args()
    store = get_store()
    if not store.exists(args.course):
        print("学科包不存在：" + args.course)
        return 2

    pack = store.load(args.course).model_copy(deep=True)
    sections, source = await load_sections(args)
    if not sections:
        print("没有可导入的教材内容（source=" + source + "）")
        return 3

    print("学科包：" + pack.course.name + "（" + args.course + "）")
    print("教材来源：" + source + "，小节数：" + str(len(sections)))
    print("知识点数：" + str(len(pack.knowledge.nodes)) + "（已有资源 " + str(sum(len(n.resources) for n in pack.knowledge.nodes)) + " 条）")

    stats = tb.ingest(pack, sections, source=source, replace=not args.no_replace)
    print("映射到知识点：" + str(stats["mapped_nodes"]) + " 个，新增资源 " + str(stats["resources_added"]) + " 条，清理旧资源 " + str(stats["resources_removed"]) + " 条")
    if stats["unmapped"]:
        print("未能映射的小节：" + str(len(stats["unmapped"])) + " 段")
        for u in stats["unmapped"][:5]:
            print("   - " + u["title"] + "（" + u["reason"] + "）")
        if len(stats["unmapped"]) > 5:
            print("   …")

    # 落盘前重新校验，保证不会写坏学科包
    try:
        pack = SubjectPack.model_validate(pack.model_dump())
    except Exception as exc:  # noqa: BLE001
        print("学科包校验失败，已放弃写入：" + str(exc)[:200])
        return 4

    if args.apply:
        path = tb.save_asset(args.course, sections, source)
        store.save(pack)
        print("已写入教材资产：" + str(path))
        print("已更新学科包：packs/" + args.course + ".yaml")
    else:
        print("（预览模式，未写盘；加 --apply 生效）")

    report = {"course": args.course, "source": source, "applied": bool(args.apply), **stats}
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("报告：" + args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
