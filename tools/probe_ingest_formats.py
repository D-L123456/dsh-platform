"""实测：教材格式对「知识点挂载」的影响。

背景：项目里**没有 AI 划分知识点**的能力，导入链路是纯规则——
`parse_any` 按 `#` / `##` 切节（.txt 额外认「一、」「1.1」「§1.2」等编号），
`map_to_nodes` 用「小节标题包含知识点名」做匹配，匹配不上就进 unmapped。

所以真正要回答的是：格式差会让这套规则失效到什么程度。

用法::

    python tools/probe_ingest_formats.py          # 只跑规则
    python tools/probe_ingest_formats.py --ai     # 规则 + AI 兜底（切分 + 语义映射）
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services import textbook as tb  # noqa: E402
from app.services.packs import get_store  # noqa: E402

COURSE = "math-g1"

CASES = {
    "① 规范 Markdown（# 章 / ## 知识点同名）": (".md", """# 第1章 集合与逻辑

## 集合

把确定的、彼此不同的对象作为整体，就是集合。

## 集合的表示法

列举法与描述法。

## 函数的概念

定义域、值域、对应关系。
"""),

    "② 纯文本无标题（整篇一段）": (".txt", """把确定的、彼此不同的对象作为一个整体来看，这个整体就叫集合。
元素与集合的关系只有属于和不属于两种。集合有确定性、互异性、无序性三大特性。
表示法分列举法与描述法，列举法把元素一一列出写在大括号里，描述法写成竖线形式。
函数的三要素是定义域、对应关系、值域，其中定义域和对应关系确定后值域随之确定。
"""),

    "③ 中文编号（一、二、三）": (".txt", """一、集合

把确定的、彼此不同的对象作为整体，就是集合。

二、集合的表示法

列举法与描述法。

三、函数的概念

定义域、值域、对应关系。
"""),

    "④ 数字编号（1.1 / 1.2）": (".txt", """1.1 集合

把确定的、彼此不同的对象作为整体，就是集合。

1.2 集合的表示法

列举法与描述法。

1.3 函数的概念

定义域、值域、对应关系。
"""),

    "⑤ 带「第X节」的教材体": (".md", """# 第一章 集合与函数

## 第一节 集合的含义

集合是由一些确定的对象组成的整体。

## 第二节 集合的表示

有两种常用表示方法。

## 第三节 函数定义

函数描述两个变量之间的对应关系。
"""),

    "⑥ 段落里有知识点名，但标题是别的": (".md", """# 第一部分 基础

## 1. 概念梳理

这一节先讲集合，再讲集合的表示法，最后提一下函数的概念。
"""),
}


async def run_ai(title: str, suffix: str, text: str) -> None:
    """AI 兜底模式：没切开就先 AI 切分，剩下匹配不上的再 AI 语义映射。"""
    pack = get_store().load(COURSE)
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as f:
        f.write(text)
        path = f.name
    try:
        sections = tb.parse_any(path)
        split_note = ""
        if tb._looks_flat(sections):
            ai_secs = await tb.ai_split_sections(sections[0].content, pack)
            if len(ai_secs) > 1:
                sections = ai_secs
                split_note = f"（AI 切分成 {len(ai_secs)} 节）"

        by_node, unmapped = tb.map_to_nodes(pack, sections)
        ai_added = 0
        if unmapped:
            mapping = await tb.ai_map_unmapped(pack, sections, unmapped)
            ai_added = tb.apply_ai_mapping(pack, sections, mapping)
            by_node_count = sum(len(v) for v in by_node.values())
        else:
            by_node_count = sum(len(v) for v in by_node.values())

        total = len(sections)
        hit = by_node_count + ai_added
        print(f"   小节 {total} 个 → 挂载 {hit} 个{('，其中 AI 映射补 ' + str(ai_added)) if ai_added else ''} "
              f"（覆盖率 {hit/total*100:.0f}%）{split_note}")
        if unmapped and not ai_added:
            print(f"   仍未匹配：{[u['title'][:14] for u in unmapped][:5]}")
    finally:
        Path(path).unlink(missing_ok=True)


def run(title: str, suffix: str, text: str) -> None:
    pack = get_store().load(COURSE)
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as f:
        f.write(text)
        path = f.name
    try:
        sections = tb.parse_any(path)
        by_node, unmapped = tb.map_to_nodes(pack, sections)
        total = len(sections)
        hit = sum(len(v) for v in by_node.values())
        print(f"\n{title}")
        print(f"   切出小节 {total} 个 → 成功挂载 {hit} 个，未匹配 {len(unmapped)} 个 "
              f"（覆盖率 {hit/total*100:.0f}%）" if total else "   切出 0 个小节")
        if unmapped:
            names = [u["title"][:16] for u in unmapped][:5]
            print(f"   未匹配示例：{names}")
    finally:
        Path(path).unlink(missing_ok=True)


async def main() -> int:
    pack = get_store().load(COURSE)
    use_ai = "--ai" in sys.argv
    print(f"课程：{pack.course.name}（{len(pack.knowledge.nodes)} 个知识点）"
          f"{'  【规则 + AI 兜底】' if use_ai else ''}")
    print("=" * 66)
    for title, (suffix, text) in CASES.items():
        run(title, suffix, text)
        if use_ai:
            await run_ai(title, suffix, text)
    print("\n" + "=" * 66)
    print("说明：匹配规则是「小节标题包含知识点名」或「章名包含知识点名」，")
    print("      纯文本无标题时整篇作一节、标题取文件名，几乎必然匹配失败。")
    return 0


if __name__ == "__main__":
    import asyncio

    raise SystemExit(asyncio.run(main()))
