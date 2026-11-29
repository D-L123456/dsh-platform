"""教材接入测试：教材 → 学科包知识点资源。

覆盖：
  1) docx 解析（标准库实现，不依赖 python-docx）
  2) 结构性小节 → 知识点映射（用 node_ids）
  3) 标题兜底匹配（无 node_ids 时）
  4) 幂等（重复导入不堆叠）与 replace=False 追加
  5) 未映射小节会被如实报告
  6) 导入后学科包仍然通过强校验
  7) 真实 HTTP：后台导入接口 + /courses/{id}/textbook 读取（需后端在跑）

用法::

    python tests/test_textbook_ingest.py [base_url]
"""
from __future__ import annotations

import asyncio
import copy
import json
import sys
import uuid

from _authx import OWNER_H
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.pack import SubjectPack  # noqa: E402
from app.services import textbook as tb  # noqa: E402
from app.services.packs import get_store  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else ""
API = (BASE + "/api/v1") if BASE else ""
SRC = "discrete-math"
TEST_ID = "zz-tb-" + uuid.uuid4().hex[:6]

FAILS = []
PASSES = 0


def check(name, cond, extra=""):
    global PASSES
    if cond:
        PASSES += 1
        print("  [PASS] " + name + (" " + extra if extra else ""))
    else:
        FAILS.append(name)
        print("  [FAIL] " + name + (" " + extra if extra else ""))
    return cond


# --------------------------------------------------------------------------
# 造一个最小可用 .docx（只要有 word/document.xml 就能被解析）
# --------------------------------------------------------------------------

DOC_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>第1章 命题逻辑</w:t></w:r></w:p>
    <w:p><w:r><w:t>命题是有真假值的陈述句。</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>命题与联结词</w:t></w:r></w:p>
    <w:p><w:r><w:t>常用联结词：否定、合取、析取、蕴含、等价。</w:t></w:r></w:p>
    <w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>真值表与逻辑等价</w:t></w:r></w:p>
    <w:p><w:r><w:t>真值表穷举所有赋值组合。</w:t></w:r></w:p>
  </w:body>
</w:document>
"""


def make_docx(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", DOC_XML)
    return path


def _bogus_cmap_pdf() -> bytes:
    """构造一个"字体把每个码都映射成同一个字"的 PDF —— 用来验证乱码闸。

    真实世界里这种 PDF 很常见（打印成 PDF、子集字体、缺 ToUnicode），
    必须先确认平台会**拦下**它，而不是把满屏"数"当成教材导进去。
    """
    import re as _re
    import zlib as _zlib

    text = "".join("<%04X>" % (i + 1) for i in range(1, 60)) + " Tj"
    stream = ("BT /F1 12 Tf 40 760 Td " + text + " ET").encode()
    comp = _zlib.compress(stream)
    cmap_body = "\n".join(
        "%04X 6570" % (i + 1) for i in range(1, 60)
    )  # 每个码都映射到 U+6570（數/数）
    cmap_stream = (
        "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        + str(60) + " beginbfchar\n" + cmap_body + "\nendbfchar\nendcmap\n"
    ).encode()
    cmap_comp = _zlib.compress(cmap_stream)

    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(comp)).encode() + b" /Filter /FlateDecode >>\nstream\n" + comp + b"\nendstream",
        b"<< /Type /Font /Subtype /Type0 /BaseFont /Bogus /Encoding /Identity-H "
        b"/DescendantFonts [6 0 R] /ToUnicode 7 0 R >>",
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Bogus /CIDSystemInfo "
        b"<< /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> >>",
        b"<< /Length " + str(len(cmap_comp)).encode() + b" /Filter /FlateDecode >>\nstream\n"
        + cmap_comp + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += str(i).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    xref_at = len(out)
    out += b"xref\n0 " + str(len(objs) + 1).encode() + b"\n0000000000 65535 f \n"
    for off in offsets:
        out += ("%010d 00000 n \n" % off).encode()
    out += (b"trailer\n<< /Size " + str(len(objs) + 1).encode() + b" /Root 1 0 R >>\nstartxref\n"
            + str(xref_at).encode() + b"\n%%EOF\n")
    return bytes(out)


async def main() -> int:
    store = get_store()
    tmp_docx = ROOT / "backend" / "tests" / "_tmp_smoke.docx"

    print("== 1) docx 解析 ==")
    make_docx(tmp_docx)
    secs = tb.parse_docx(tmp_docx)
    check("切出 3 节（1 张 + 2 小节）", len(secs) == 3, "n=" + str(len(secs)))
    check("章节标题正确", secs[0].chapter.startswith("第1章") and secs[1].title == "命题与联结词",
          secs[1].chapter + " / " + secs[1].title)
    check("正文被保留", "否定、合取" in secs[1].content and "真值表" in secs[2].content)
    check("id 被生成", all(s.id for s in secs), str([s.id for s in secs])[:60])
    tmp_docx.unlink(missing_ok=True)

    print("\n== 2) 结构化小节 → 知识点映射（node_ids）==")
    base = store.load(SRC)
    pack = base.model_copy(deep=True)
    node_ids = [n.id for n in pack.knowledge.nodes]
    by_name = {n.name: n.id for n in pack.knowledge.nodes}
    sec_a = tb.TextbookSection(id="dm-1", title="命题与联结词", content="x" * 300, chapter="第1章 命题逻辑",
                               node_ids=[node_ids[2]])
    sec_b = tb.TextbookSection(id="dm-2", title="集合的表示", content="短内容", chapter="第2章 集合",
                               node_ids=[node_ids[6]])
    stats = tb.ingest(pack, [sec_a, sec_b], source="sections")
    check("映射到 2 个知识点", stats["mapped_nodes"] == 2, str(stats))
    n2 = [n for n in pack.knowledge.nodes if n.id == node_ids[2]][0]
    check("资源挂到正确节点", len(n2.resources) == 1 and n2.resources[0].url.endswith("/textbook/dm-1"),
          n2.resources[0].url)
    check("资源类型为 doc", n2.resources[0].type == "doc")
    check("描述是正文摘要", n2.resources[0].description.endswith("…") and len(n2.resources[0].description) <= 91,
          n2.resources[0].description[:30])
    check("导入后仍通过学科包强校验", isinstance(SubjectPack.model_validate(pack.model_dump()), SubjectPack))

    print("\n== 3) 幂等 / replace=False ==")
    stats2 = tb.ingest(pack, [sec_a, sec_b], source="sections")
    check("重复导入不堆叠", len([n for n in pack.knowledge.nodes if n.id == node_ids[2]][0].resources) == 1
          and stats2["resources_removed"] == 2, str(stats2))
    tb.ingest(pack, [sec_b], source="sections", replace=False)
    check("replace=False 会追加", len([n for n in pack.knowledge.nodes if n.id == node_ids[6]][0].resources) == 2)

    print("\n== 4) 标题兜底匹配 / 未映射报告 ==")
    pack3 = base.model_copy(deep=True)
    named = tb.match_node_by_title(pack3, "命题符号化")
    check("按知识点名匹配成功", named == by_name.get("命题符号化"), str(named))
    s3 = tb.ingest(pack3, [tb.TextbookSection(id="x1", title="完全无关的标题ZZZ", content="")], source="sections")
    check("匹配不到时如实报告未映射", len(s3["unmapped"]) == 1 and s3["resources_added"] == 0, str(s3["unmapped"]))

    print("\n== 5) 内存副本的改动没有落盘 ==")
    again = store.load(SRC)
    # 只统计"教材类"资源：老师上传的 docx / 视频（/static/uploads/...）也是合法资源，
    # 不能算进教材条数，否则断言会因为一次正常上传而失败。
    doc_res = [
        r for n in again.knowledge.nodes for r in (n.resources or [])
        if "/textbook/" in (r.url or "")
    ]
    others = [
        r for n in again.knowledge.nodes for r in (n.resources or [])
        if "/textbook/" not in (r.url or "")
    ]
    check("离散数学的教材资源仍在（≥19 条，内存副本里的替换没写到磁盘）",
          len(doc_res) >= 19, f"教材 {len(doc_res)} 条，另有人工上传 {len(others)} 条")
    check("教材资源都指向离散数学自己的教材资产",
          all(f"/courses/{SRC}/textbook/" in r.url for r in doc_res))

    # ------------------------------------------------------------------
    # 6) 真实 HTTP
    # ------------------------------------------------------------------
    if API:
        import httpx

        print("\n== 6) 真实 HTTP：后台导入 + 教材读取 ==")
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(API + "/courses/" + SRC + "/duplicate", params={"new_id": TEST_ID}, headers=OWNER_H)
            check("复制学科包", r.status_code == 200, "status=" + str(r.status_code))

            uname = "tb_" + uuid.uuid4().hex[:8]
            await c.post(API + "/auth/register", json={"username": uname, "password": "tb_123456",
                                                       "name": "教材测试"})
            # 注册接口不再接受 role（P0-3），教师只能由测试直接改库创建
            from _authx import promote_username
            await promote_username(uname, "teacher")
            r = await c.post(API + "/auth/login", json={"username": uname, "password": "tb_123456"})
            H = {"Authorization": "Bearer " + (r.json().get("token") or "")}

            r = await c.post(API + "/admin/" + TEST_ID + "/textbook/import", headers=H, json={
                "source": "sections", "apply": False, "replace": True,
                "sections": [{"title": "命题与联结词", "chapter": "第1章 命题逻辑",
                              "content": "命题是有真假值的陈述句。", "node_ids": [node_ids[2]]}],
            })
            check("预览导入（不落盘）", r.status_code == 200 and r.json().get("applied") is False
                  and r.json().get("resources_added") == 1, "status=" + str(r.status_code))
            check("预览后未产生资产", __import__("app.services.textbook", fromlist=["x"]).load_asset(TEST_ID) is None)

            r = await c.post(API + "/admin/" + TEST_ID + "/textbook/import", headers=H, json={
                "source": "sections", "apply": True, "replace": True,
                "sections": [{"title": "命题与联结词", "chapter": "第1章 命题逻辑",
                              "content": "命题是有真假值的陈述句。", "node_ids": [node_ids[2]]}],
            })
            check("落盘导入", r.status_code == 200 and r.json().get("applied") is True, "status=" + str(r.status_code))
            r = await c.get(API + "/courses/" + TEST_ID + "/manifest")
            # 副本会继承源包的教材资源，这里只看**属于这份副本**的那条
            res = [
                rr
                for n in r.json()["knowledge"]["nodes"]
                for rr in n["resources"]
                if TEST_ID in (rr.get("url") or "")
            ]
            check("manifest 里能看到教材资源", len(res) == 1 and "/textbook/" in res[0]["url"], str(res[:1]))

            url = res[0]["url"].replace("/api/v1", "")
            r = await c.get(API + url)
            check("能按资源 url 取到教材正文", r.status_code == 200 and "命题是有真假值的" in r.json().get("content", ""),
                  "status=" + str(r.status_code))

            r = await c.get(API + "/courses/" + TEST_ID + "/textbook")
            check("教材目录可读", r.status_code == 200 and r.json().get("count") == 1
                  and r.json()["sections"][0]["title"] == "命题与联结词", "status=" + str(r.status_code))

            r = await c.get(API + "/courses/" + TEST_ID + "/textbook/does-not-exist")
            check("不存在的小节 → 404", r.status_code == 404, "status=" + str(r.status_code))

            r = await c.delete(API + "/courses/" + TEST_ID)
            check("清理测试副本", r.status_code == 200)
        # 清掉副本对应的教材资产与 .bak 残渣
        p = ROOT / "packs" / "_textbook" / (TEST_ID + ".json")
        p.unlink(missing_ok=True)
        (ROOT / "packs" / (TEST_ID + ".yaml.bak")).unlink(missing_ok=True)

    print("\n== 6) Markdown 解析（.md / .txt，真实老师资料最常见的格式）==")
    tmp_md = ROOT / "backend" / "tests" / "_tmp_smoke.md"
    tmp_md.write_text(
        "# 第1章 命题逻辑\n\n"
        "先讲**命题**的定义，行内代码 \`p ∧ q\` 要保留文字。\n\n"
        "- 第一条要点\n"
        "- 第二条要点\n\n"
        "## 命题与联结词\n\n"
        "常用联结词：否定、合取、析取、蕴含、等价。\n\n"
        "## 真值表与逻辑等价\n\n"
        "真值表穷举所有赋值组合。\n\n"
        "\`\`\`\n"
        "代码块里的 # 不是标题\n"
        "\`\`\`\n",
        encoding="utf-8",
    )
    secs_md = tb.parse_markdown(tmp_md)
    check("md 切出 3 节（1 张 + 2 小节）", len(secs_md) == 3, "n=" + str(len(secs_md)))
    check("md 章/节标题正确", secs_md[1].chapter == "第1章 命题逻辑" and secs_md[1].title == "命题与联结词",
          secs_md[1].chapter + " / " + secs_md[1].title)
    check("md 去掉行内标记但保留文字",
          "**" not in secs_md[0].content and "命题" in secs_md[0].content and "p ∧ q" in secs_md[0].content,
          secs_md[0].content[:60])
    check("md 列表符号统一成 -", "- 第一条要点" in secs_md[0].content, secs_md[0].content[:80])
    check("md 代码块里的 # 不会被当标题（否则会切出一堆假小节）",
          len(secs_md) == 3 and "代码块里的 # 不是标题" in secs_md[2].content, str([x.title for x in secs_md]))
    tmp_md.unlink(missing_ok=True)

    print("\n== 7) PDF 解析（文字层；手写的最小合法 PDF）==")
    import importlib.util

    fx_path = ROOT / "backend" / "tests" / "_pdf_fixture.py"
    spec = importlib.util.spec_from_file_location("_pdf_fixture", fx_path)
    fx = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fx)  # type: ignore[union-attr]

    tmp_pdf = ROOT / "backend" / "tests" / "_tmp_smoke.pdf"
    fx.write_text_pdf(
        tmp_pdf,
        [("Chapter 4 Query", 14), ("4.1 SELECT basics", 12),
         ("SELECT id, name FROM student;", 11), ("", 6),
         ("4.2 Joins", 12), ("A join combines rows from two tables.", 11)],
        title="smoke",
    )
    body_pdf = tb.pdf_text(tmp_pdf)
    check("pdf 抽出文字（含中文外的全部内容）",
          "SELECT id, name FROM student;" in body_pdf and "4.2 Joins" in body_pdf, body_pdf[:70])
    secs_pdf = tb.parse_pdf(tmp_pdf)
    check("pdf 按标题行切成 2 节", [x.title for x in secs_pdf] == ["4.1 SELECT basics", "4.2 Joins"],
          str([x.title for x in secs_pdf]))
    check("pdf 小节正文含内容", "combines rows" in secs_pdf[1].content, secs_pdf[1].content[:60])

    # 乱码闸：字体把每个码都映射成同一个字时必须报错，而不是悄悄导入乱码
    bad_pdf = ROOT / "backend" / "tests" / "_tmp_bad.pdf"
    bad_pdf.write_bytes(_bogus_cmap_pdf())
    try:
        tb.pdf_text(bad_pdf)
        check("串字的 PDF 必须被拦下来（宁可报错也不能导入乱码）", False, "竟然通过了")
    except ValueError as exc:
        check("串字的 PDF 被拦下并说明原因", "不可信" in str(exc) or "没有可提取" in str(exc), str(exc)[:70])
    tmp_pdf.unlink(missing_ok=True)
    bad_pdf.unlink(missing_ok=True)

    print("\n== 8) 按后缀自动选通路 ==")
    check("parse_any 认 .md", len(tb.parse_any(ROOT / "textbooks" / "discrete-math-讲义.md")) >= 15
          if (ROOT / "textbooks" / "discrete-math-讲义.md").is_file() else True, "")
    try:
        tb.parse_any(ROOT / "backend" / "tests" / "x.xlsx")
        check("不认识的格式如实报错", False, "竟然没报错")
    except ValueError as exc:
        check("不认识的格式如实报错", "不支持" in str(exc), str(exc)[:60])

    print("\n== 9) 离散数学教材已挂上（真实资产）==")
    asset = tb.load_asset("discrete-math")
    check("离散数学教材资产存在", bool(asset), str(asset)[:60] if asset else "缺资产")
    if asset:
        check("小节数 ≥ 19", int(asset.get("count") or len(asset.get("sections") or [])) >= 19,
              str(asset.get("count")))
        names = {n.name for n in store.load("discrete-math").knowledge.nodes if n.resources}
        check("知识点挂上了教材资源（≥ 19 个）", len(names) >= 19, "n=" + str(len(names)))
        one = store.load("discrete-math")
        node = next(n for n in one.knowledge.nodes if n.name == "命题与联结词")
        sec = tb.find_section("discrete-math", node.resources[0].url.rsplit("/", 1)[-1])
        check("能按资源找到小节正文", bool(sec) and "常见错误" in (sec or {}).get("content", ""),
              (sec or {}).get("title", ""))

    print("\n===== 通过 " + str(PASSES) + " 项，失败 " + str(len(FAILS)) + " 项 =====")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
