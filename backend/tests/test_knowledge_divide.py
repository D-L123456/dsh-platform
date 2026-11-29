"""教材导入修复的测试：章节划分启发式 + 知识点划分链路。

覆盖：
  1) heading_level：中文标题写法识别（一、/1.1/§1.2/第N节/第一章/Chapter N）
  2) 防误切：测量值正文（8.5 克 / 2.3 ml）不会变成标题
  3) .txt 中文教材按标题切节（此前整篇糊成一节的场景）
  4) .md 有序列表（1. xxx）不会被误切成标题
  5) docx 无标题样式的段落（「一、」）也能切节
  6) match_node：结构词小节（正文/常见错点）按章名挂知识点
  7) ContentAgent.divide_rule：章→节两层划分、复用现有点、无章小节自建点
  8) ContentAgent._normalize：LLM 输出的兜底（编造 id / 同名合并 / 未分配 / parent 补父）
  9) assign_ids：数字层级 id（顶层整数、子=父id.序号、冲突避让、降级兜底）
 10) 真实 HTTP：手动添加（含父节点）/ 删除（级联删子）+ 上传教材自动划分
     （需后端在跑：python tests/test_knowledge_divide.py http://localhost:8000）

用法::

    python tests/test_knowledge_divide.py [base_url]
"""
from __future__ import annotations

import asyncio
import io
import re
import sys
import uuid
import zipfile
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas.pack import SubjectPack  # noqa: E402
from app.services import textbook as tb  # noqa: E402
from app.services.agents import ContentAgent  # noqa: E402
from app.services.agents.content import _chapter_no  # noqa: E402
from app.services.textbook_formats import heading_level, parse_docx, parse_markdown  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else ""
API = (BASE + "/api/v1") if BASE else ""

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


def mini_pack() -> SubjectPack:
    return SubjectPack.model_validate({
        "pack_version": 1,
        "course": {"id": "zz-mini", "name": "迷你生物", "direction": "bio"},
        "levels": [],
        "ability_dims": [],
        "task_ability": {},
        "outcomes": [],
        "knowledge": {
            "nodes": [{"id": "n1", "name": "蛋白质"}],
            "edges": [],
        },
        "stages": {},
    })


async def main() -> int:
    agent = ContentAgent()

    print("== 1) heading_level：中文标题写法 ==")
    check("「第1章 走进细胞」→ 章", heading_level("第1章 走进细胞") == 1)
    check("「第一章 走近细胞」中文数字 → 章", heading_level("第一章 走近细胞") == 1)
    check("「Chapter 4 Query」→ 章", heading_level("Chapter 4 Query") == 1)
    check("「一、细胞学说」→ 节", heading_level("一、细胞学说") == 2)
    check("「1.1 元素」→ 节", heading_level("1.1 元素") == 2)
    check("「§1.2 细胞中的水」→ 节", heading_level("§1.2 细胞中的水") == 2)
    check("「第2节 细胞器」→ 节", heading_level("第2节 细胞器") == 2)
    check("「1、准备实验」→ 节", heading_level("1、准备实验") == 2)
    check("超长行不是标题", heading_level("第1章 " + "很" * 50) == 0)

    print("\n== 2) heading_level：防误切（测量值正文）==")
    check("「8.5 克的糖溶解在水中。」不是标题", heading_level("8.5 克的糖溶解在水中。") == 0)
    check("「2.3 ml 试剂加入试管」不是标题", heading_level("2.3 ml 试剂加入试管") == 0)
    check("「2023 年的真题」不是标题", heading_level("2023 年的真题") == 0)
    check("「10 人一组，每组测量三次。」不是标题（逗号拦截）", heading_level("10 人一组，每组测量三次。") == 0)
    check("「45 度的角是锐角」不是标题", heading_level("45 度的角是锐角") == 0)
    check("「3.2.1 分层抽样的适用场景」三级编号是标题", heading_level("3.2.1 分层抽样的适用场景") == 2)
    check("「1.1 元素周期表」不被「元素」相关单位误杀", heading_level("1.1 元素周期表") == 2)
    check("「1.1 人体免疫系统」是标题（「人」不作单位误杀）", heading_level("1.1 人体免疫系统") == 2)
    check("「1.1 时间复杂度」是标题", heading_level("1.1 时间复杂度") == 2)
    check("「2.1 倍数与因数」是标题（小学数学真实章节名）", heading_level("2.1 倍数与因数") == 2)
    check("「4.1 SELECT basics」英文标题不被误杀", heading_level("4.1 SELECT basics") == 2)

    print("\n== 3) .txt 中文教材切节（此前糊成一节）==")
    tmp = ROOT / "backend" / "tests" / "_tmp_divide.txt"
    tmp.write_text(
        "第1章 走进细胞\n"
        "本章介绍细胞学说。\n\n"
        "一、细胞学说\n"
        "施莱登和施旺提出细胞学说。\n\n"
        "二、原核细胞\n"
        "原核细胞没有以核膜为界限的细胞核。\n\n"
        "第2章 组成细胞的分子\n\n"
        "1.1 细胞中的元素和无机物\n"
        "细胞中常见的元素有20多种。\n\n"
        "1.2 蛋白质\n"
        "蛋白质是生命活动的主要承担者。\n",
        encoding="utf-8",
    )
    secs = parse_markdown(tmp)
    check("txt 切出 5 节（2 小节 + 第2章的 2 小节 + 章首导读）", len(secs) == 5,
          "n=" + str(len(secs)) + " " + str([s.title for s in secs]))
    check("「一、细胞学说」被切出", any(s.title == "一、细胞学说" for s in secs))
    check("「1.2 蛋白质」挂在第2章", any(s.title == "1.2 蛋白质" and s.chapter == "第2章 组成细胞的分子" for s in secs))
    check("测量值「20多种」没有把正文切断", any("20多种" in s.content for s in secs))
    tmp.unlink(missing_ok=True)

    print("\n== 4) .md 有序列表不被误切 ==")
    md = ROOT / "backend" / "tests" / "_tmp_divide.md"
    md.write_text(
        "# 第1章 实验\n\n"
        "实验步骤：\n\n"
        "1. 准备试剂\n"
        "2. 加热溶液\n"
        "3. 观察颜色变化\n\n"
        "## 结论\n\n"
        "淀粉遇碘变蓝。\n",
        encoding="utf-8",
    )
    secs_md = parse_markdown(md)
    check("md 有序列表行不是标题（只切出 2 节）", len(secs_md) == 2,
          "n=" + str(len(secs_md)) + " " + str([s.title for s in secs_md]))
    check("列表内容保留在正文里", "准备试剂" in secs_md[0].content and "观察颜色变化" in secs_md[0].content)
    md.unlink(missing_ok=True)

    print("\n== 5) docx 无标题样式的段落 ==")
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        "<w:p><w:r><w:t>第1章 细胞</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>本章导读内容。</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>一、细胞学说</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>施莱登和施旺提出。</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>1.2 细胞器</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>线粒体是有氧呼吸的主要场所。</w:t></w:r></w:p>"
        "</w:body></w:document>"
    )
    docx = ROOT / "backend" / "tests" / "_tmp_divide.docx"
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        z.writestr("word/document.xml", doc_xml)
    secs_d = parse_docx(docx)
    check("docx 无样式段落也能切出「一、细胞学说」「1.2 细胞器」",
          any(s.title == "一、细胞学说" for s in secs_d) and any(s.title == "1.2 细胞器" for s in secs_d),
          str([s.title for s in secs_d]))
    docx.unlink(missing_ok=True)

    print("\n== 6) match_node：结构词小节按章名挂知识点 ==")
    pack = mini_pack()
    hit = tb.match_node(pack, title="正文", chapter="第2章 蛋白质")
    check("「正文」小节按章名挂到「蛋白质」", hit == "n1", str(hit))
    hit2 = tb.match_node(pack, title="1.2 蛋白质的结构", chapter="")
    check("普通小节标题匹配不受影响", hit2 == "n1", str(hit2))
    check("完全无关标题仍返回 None", tb.match_node(pack, title="核糖体", chapter="") is None)

    print("\n== 7) divide_rule：章→节两层划分 ==")
    pack = mini_pack()
    kb_ch = "人教版高中生物学必修第一册分子与细胞整册知识点知识库汇总"
    sections = [
        tb.TextbookSection(id="s0", title="使用说明", chapter=kb_ch, content="x"),
        tb.TextbookSection(id="s1", title="§1.1 组成细胞的元素", chapter="§1.1 组成细胞的元素", content="x"),
        tb.TextbookSection(id="s2", title="正文", chapter="§1.1 组成细胞的元素", content="x"),
        tb.TextbookSection(id="s3", title="常见错点", chapter="§1.1 组成细胞的元素", content="x"),
        tb.TextbookSection(id="s4", title="§1.2 蛋白质", chapter="§1.2 蛋白质", content="x"),
        tb.TextbookSection(id="s5", title="细胞的分子组成", chapter="", content="x"),
    ]
    draft = agent.divide_rule(pack=pack, sections=sections)
    check("策略是 rule", draft["strategy"] == "rule")
    new = {n["name"]: n for n in draft["new_nodes"]}
    check("知识库式章名（§1.1）归组出父「第1章」", "第1章" in new, str(list(new)))
    p = new.get("第1章") or {}
    check("父「第1章」章序号 = 1", p.get("chapter") == 1, str(p.get("chapter")))
    c = new.get("组成细胞的元素") or {}
    check("章名行小节降为子知识点（parent_key=第1章）", c.get("parent_key") == "第1章", str(c.get("parent_key")))
    check("结构词小节（正文/常见错点）挂章名行子", sorted(c.get("section_ids") or []) == ["s1", "s2", "s3"],
          str(c.get("section_ids")))
    check("「§1.2 蛋白质」复用现有知识点 n1", draft["reuse_map"].get("n1") == ["s4"], str(draft["reuse_map"]))
    check("无章小节自建顶层点（不带 parent_key）",
          "细胞的分子组成" in new and not new["细胞的分子组成"].get("parent_key"))
    check("超长章名（知识库标题）不建点、其小节如实未归属",
          kb_ch not in new and any(u["section_id"] == "s0" for u in draft["unassigned"]),
          str([u["section_id"] for u in draft["unassigned"]]))

    # 标准教材形态：第N章 → 父，一、/1.1 小节 → 子
    sections_b = [
        tb.TextbookSection(id="t0", title="第1章 走近细胞", chapter="第1章 走近细胞", content="导读"),
        tb.TextbookSection(id="t1", title="一、细胞学说", chapter="第1章 走近细胞", content="x"),
        tb.TextbookSection(id="t2", title="二、原核细胞", chapter="第1章 走近细胞", content="x"),
    ]
    d7b = agent.divide_rule(pack=pack, sections=sections_b)
    n7b = {n["name"]: n for n in d7b["new_nodes"]}
    check("标准教材：章名 → 父「第1章 走近细胞」（章名行小节挂父）",
          "第1章 走近细胞" in n7b and n7b["第1章 走近细胞"].get("section_ids") == ["t0"],
          str(n7b.get("第1章 走近细胞", {}).get("section_ids")))
    check("标准教材：小节建子（细胞学说/原核细胞，parent_key=章名）",
          n7b.get("细胞学说", {}).get("parent_key") == "第1章 走近细胞"
          and n7b.get("原核细胞", {}).get("parent_key") == "第1章 走近细胞",
          str({k: v.get("parent_key") for k, v in n7b.items()}))

    print("\n== 8) _normalize：LLM 输出兜底 ==")
    pack2 = mini_pack()
    raw = [
        {"section_id": "s2", "action": "reuse", "node_id": "n1"},
        {"section_id": "s2", "action": "reuse", "node_id": "n1"},            # 重复分配：丢弃
        {"section_id": "ghost", "action": "new", "name": "幽灵"},             # 编造 id：丢弃
        {"section_id": "s4", "action": "new", "name": "1.3 细胞核"},          # 名字带编号：去掉
        {"section_id": "s5", "action": "new", "name": "细胞核"},              # 与下行同名：合并
        {"section_id": "s6", "action": "new", "name": "细胞核"},
        {"section_id": "s7", "action": "skip", "reason": "目录页"},
        {"section_id": "s8", "action": "reuse", "node_id": "no-such-node"},   # 无效复用：忽略
    ]
    secs8 = [tb.TextbookSection(id="s" + str(i), title="t" + str(i)) for i in range(2, 9)]
    d = agent._normalize(raw, secs8, {"n1"})
    check("复用只算一次", d["reuse_map"] == {"n1": ["s2"]}, str(d["reuse_map"]))
    name_nodes = {n["name"]: n for n in d["new_nodes"]}
    check("同名新点被合并（s4/s5/s6 → 3 节）", len(name_nodes.get("细胞核", {}).get("section_ids", [])) == 3,
          str(name_nodes.get("细胞核", {}).get("section_ids")))
    check("新点名去掉了编号", "1.3 细胞核" not in name_nodes and "细胞核" in name_nodes, str(list(name_nodes)))
    check("skip 的小节进 unassigned 并带原因",
          any(u["section_id"] == "s7" and u["reason"] == "目录页" for u in d["unassigned"]))
    check("无效复用 & 未分配的小节进 unassigned",
          any(u["section_id"] == "s8" for u in d["unassigned"]), str(d["unassigned"]))

    # LLM 草稿的 parent 透传 + 自动补父
    raw_pb = [
        {"section_id": "t1", "action": "new", "name": "走近细胞", "parent": "", "chapter": 1},
        {"section_id": "t2", "action": "new", "name": "细胞学说", "parent": "走近细胞", "chapter": 1},
    ]
    secs_pb = [
        tb.TextbookSection(id="t1", title="第1章 走近细胞", chapter="第1章 走近细胞"),
        tb.TextbookSection(id="t2", title="一、细胞学说", chapter="第1章 走近细胞"),
    ]
    d_pb = agent._normalize(raw_pb, secs_pb, set())
    n_pb = {n["name"]: n for n in d_pb["new_nodes"]}
    check("LLM 草稿透传 parent_key", n_pb.get("细胞学说", {}).get("parent_key") == "走近细胞",
          str(n_pb.get("细胞学说", {}).get("parent_key")))
    check("模型给了 parent 就自动补章级父（不带 parent_key）",
          "走近细胞" in n_pb and not n_pb["走近细胞"].get("parent_key"), str(list(n_pb)))

    print("\n== 9) assign_ids：数字层级 id ==")
    draft9 = {"new_nodes": [
        {"name": "第1章"},
        {"name": "细胞学说", "parent_key": "第1章"},
        {"name": "原核细胞", "parent_key": "第1章"},
        {"name": "游离散点"},
    ]}
    ContentAgent.assign_ids(draft9, {"1", "1.1"})
    ids9 = {n["name"]: n["id"] for n in draft9["new_nodes"]}
    check("顶层节点避开现有整数 id", ids9["第1章"] == "2", str(ids9))
    check("子节点 = 父id.序号（2.1 / 2.2）", ids9["细胞学说"] == "2.1" and ids9["原核细胞"] == "2.2", str(ids9))
    check("无父引用的散点取下一个整数", ids9["游离散点"] == "3", str(ids9))
    parent9 = {n["name"]: n.get("parent") for n in draft9["new_nodes"]}
    check("子节点解析出 parent=父id", parent9["细胞学说"] == "2" and parent9["原核细胞"] == "2", str(parent9))

    draft9b = {"new_nodes": [{"name": "光合作用", "parent_key": "n1"}]}
    ContentAgent.assign_ids(draft9b, {"n1"})
    check("parent_key 是现有节点 id（手动添加）→ 子 = <父id>.1",
          draft9b["new_nodes"][0]["id"] == "n1.1" and draft9b["new_nodes"][0].get("parent") == "n1",
          str(draft9b["new_nodes"][0]))

    draft9c = {"new_nodes": [{"name": "孤儿", "parent_key": "不存在的父"}]}
    ContentAgent.assign_ids(draft9c, set())
    check("父解析不到时降级为顶层整数 id（不悬空）",
          draft9c["new_nodes"][0]["id"] == "1" and "parent" not in draft9c["new_nodes"][0],
          str(draft9c["new_nodes"][0]))
    check("章节序号提取", _chapter_no("第3章 细胞") == 3 and _chapter_no("第十二章 遗传") == 12
          and _chapter_no("§2.1 水") == 2 and _chapter_no("无编号章") is None)
    check("中文序号标题去编号", tb.strip_title_number("一、细胞学说") == "细胞学说"
          and tb.strip_title_number("一元二次方程") == "一元二次方程")

    # ------------------------------------------------------------------
    # 10) 真实 HTTP：手动添加 / 删除知识点 + 上传教材自动划分（需后端在跑）
    # ------------------------------------------------------------------
    if API:
        import json as _json

        import httpx

        print("\n== 10) 真实 HTTP：知识点增删 + 上传自动划分 ==")
        async with httpx.AsyncClient(timeout=300) as c:
            # 教师登录（ADMIN_OPEN=true 的开发后端免鉴权，这里对两种都成立）
            uname = "kd_" + uuid.uuid4().hex[:8]
            await c.post(API + "/auth/register", json={"username": uname, "password": "kd_123456",
                                                       "name": "划分测试", "role": "teacher"})
            r = await c.post(API + "/auth/login", json={"username": uname, "password": "kd_123456"})
            H = {"Authorization": "Bearer " + r.json()["token"]} if r.status_code == 200 and r.json().get("token") else {}

            TEST_ID = "zz-kd-" + uuid.uuid4().hex[:6]
            r = await c.post(API + "/courses/biology-g1/duplicate", params={"new_id": TEST_ID}, headers=H)
            check("复制 biology-g1 → " + TEST_ID, r.status_code == 200, "status=" + str(r.status_code))

            # 教材资产也复制一份（教材资产按 course_id 存）
            import shutil
            from pathlib import Path

            src = Path(ROOT / "packs" / "_textbook" / "biology-g1.json")
            dst = Path(ROOT / "packs" / "_textbook" / (TEST_ID + ".json"))
            if src.is_file():
                dst.write_text(
                    src.read_text(encoding="utf-8").replace('"course_id": "biology-g1"', '"course_id": "' + TEST_ID + '"'),
                    encoding="utf-8",
                )

            # --- 手动添加 ---
            r = await c.post(API + "/admin/" + TEST_ID + "/knowledge/nodes", headers=H,
                             json={"name": "光合作用", "chapter": 5, "description": "光能转为化学能"})
            check("手动添加 200", r.status_code == 200 and r.json().get("ok") is True, "status=" + str(r.status_code))
            check("返回生成的 id", bool(r.json().get("node", {}).get("id")), str(r.json().get("node"))[:60])
            nid = r.json()["node"]["id"]
            check("手动添加产出数字 id", re.fullmatch(r"\d+", str(nid)) is not None, str(nid))

            # --- 手动添加子节点（parent = 现有节点 id）---
            r = await c.post(API + "/admin/" + TEST_ID + "/knowledge/nodes", headers=H,
                             json={"name": "光反应", "parent": nid})
            child = (r.json().get("node") or {})
            check("子节点 id = 父id.1 且 parent 回显",
                  r.status_code == 200 and child.get("id") == nid + ".1" and child.get("parent") == nid,
                  str(child))
            r = await c.post(API + "/admin/" + TEST_ID + "/knowledge/nodes", headers=H,
                             json={"name": "暗反应", "parent": nid})
            child2 = (r.json().get("node") or {})
            check("第二个子节点 id = 父id.2", child2.get("id") == nid + ".2", str(child2))
            r = await c.post(API + "/admin/" + TEST_ID + "/knowledge/nodes", headers=H,
                             json={"name": "悬空点", "parent": "no-such-id"})
            check("父知识点不存在 → 422", r.status_code == 422, "status=" + str(r.status_code))

            r = await c.post(API + "/admin/" + TEST_ID + "/knowledge/nodes", headers=H,
                             json={"name": "光合作用"})
            check("重名 → 422", r.status_code == 422, "status=" + str(r.status_code))
            r = await c.post(API + "/admin/" + TEST_ID + "/knowledge/nodes", headers=H, json={"name": "  "})
            check("空名 → 422", r.status_code == 422, "status=" + str(r.status_code))

            # --- 删除（级联删子 + 清引用）---
            r = await c.delete(API + "/admin/" + TEST_ID + "/knowledge/nodes/" + nid, headers=H)
            check("删除父 200 且级联删两个子节点",
                  r.status_code == 200 and sorted(r.json().get("cascade_deleted") or [])
                  == sorted([nid + ".1", nid + ".2"]),
                  "status=" + str(r.status_code) + " cascade=" + str(r.json().get("cascade_deleted")))
            r = await c.delete(API + "/admin/" + TEST_ID + "/knowledge/nodes/" + nid, headers=H)
            check("再删 → 404", r.status_code == 404, "status=" + str(r.status_code))

            # --- 上传教材自动划分 ---
            # 章名刻意避开 biology-g1 已有的「第1~4章」，防止副本里现成章名被
            # 复用规则命中（复用优先是设计行为，但这里要验证的是「建点」能力）
            tmp_upload = Path(ROOT / "backend" / "tests" / "_tmp_upload.txt")
            tmp_upload.write_text(
                "第7章 生态环境\n本章导读。\n\n一、食物链\n捕食与被捕食。\n\n"
                "第8章 种群\n\n1.1 种群密度\n标志重捕法。\n\n1.2 出生率\n种群数量变化。\n",
                encoding="utf-8",
            )
            with open(tmp_upload, "rb") as f:
                r = await c.post(API + "/admin/" + TEST_ID + "/textbook/upload", headers=H,
                                 params={"replace": "true"}, files={"file": ("eco.txt", f, "text/plain")})
            u = r.json()
            check("上传自动划分 200", r.status_code == 200 and u.get("ok") is True, "status=" + str(r.status_code))
            check("自动建了章级知识点", (u.get("nodes_created") or 0) >= 2, "created=" + str(u.get("nodes_created")))
            check("教材资源挂上", (u.get("resources_added") or 0) >= 4, "added=" + str(u.get("resources_added")))
            total1 = u.get("sections_count")

            # 上传产出的多层结构 + 数字层级 id（manifest 验证）
            r = await c.get(API + "/courses/" + TEST_ID + "/manifest")
            nodes_m = r.json()["knowledge"]["nodes"]
            own_children = [n for n in nodes_m if n.get("parent")]
            id_set = {str(n["id"]) for n in nodes_m}
            check("上传产出多层结构（子节点带 parent，数字层级 id，父存在）",
                  bool(own_children)
                  and all(re.fullmatch(r"\d+(\.\d+)+", str(n["id"])) for n in own_children)
                  and all(str(n["parent"]) in id_set for n in own_children),
                  str([(n["id"], n.get("parent")) for n in own_children][:5]))

            # 幂等：同一文件再传一次
            with open(tmp_upload, "rb") as f:
                r = await c.post(API + "/admin/" + TEST_ID + "/textbook/upload", headers=H,
                                 params={"replace": "true"}, files={"file": ("bio.txt", f, "text/plain")})
            u2 = r.json()
            r = await c.get(API + "/courses/" + TEST_ID + "/manifest")
            # 注意：副本会从 biology-g1 继承指向源课程资产的资源（duplicate 的既有行为），
            # 所以只数「指向本课程教材资产」的资源 —— 这才是本次上传写入的部分
            own = sum(
                1
                for n in r.json()["knowledge"]["nodes"]
                for rr in (n.get("resources") or [])
                if TEST_ID in (rr.get("url") or "")
            )
            check("重复上传幂等（建点 0、自有资源不堆叠）", u2.get("nodes_created") == 0
                  and own == (u.get("resources_added") or 0),
                  f"created2={u2.get('nodes_created')} own={own} first_added={u.get('resources_added')}")
            tmp_upload.unlink(missing_ok=True)

            # --- 清理 ---
            r = await c.delete(API + "/courses/" + TEST_ID, headers=H)
            check("清理测试副本", r.status_code == 200)
            dst.unlink(missing_ok=True)
            Path(ROOT / "packs" / (TEST_ID + ".yaml.bak")).unlink(missing_ok=True)

    print("\n===== 通过 " + str(PASSES) + " 项，失败 " + str(len(FAILS)) + " 项 =====")
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))