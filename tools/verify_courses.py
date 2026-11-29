"""四门成品课验收：静态一致性 + 真实后端 API + 知识库检索。

用法::

    python tools/verify_courses.py                 # 全部
    python tools/verify_courses.py --course asa   # 单门
    python tools/verify_courses.py --no-api       # 只做静态校验

检查项：
- SubjectPack 全量校验；讲义知识点全部有教材资源链接且链接可达
- structure.json 章节 / _textbook 小节 / chunks 语料 / 向量覆盖
- 题目 payload 合法（choice.answer 在范围内、judge.answer 是布尔）
- 5C 五类齐全、task_ability 覆盖全部任务、实验环境模板齐全
- 真实 API：/kb/{cid}/stats、/kb/{cid}/search、/courses/{cid}/textbook/{sid}、
  /material/{cid}/chapters、/courses/{cid}/manifest、/admin/{cid}/pack
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path("D:/DSH")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tools"))
from app.schemas.pack import SubjectPack  # noqa: E402
from _auth_token import teacher_token  # noqa: E402

PACKS = ROOT / "packs"
TEXTBOOK = PACKS / "_textbook"
MAT = ROOT / "backend" / "data" / "materials"
COURSES = ["asa", "suanfa", "database", "c-xjp59n"]
API = "http://127.0.0.1:8000/api/v1"


def jread(p: Path, default):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def static(cid: str, errs: list, notes: list):
    p = yaml.safe_load((PACKS / f"{cid}.yaml").read_text(encoding="utf-8"))
    m = SubjectPack.model_validate(p)
    kn = m.knowledge
    pref = f"lec-{cid}-"
    lec_nodes = [n for n in kn.nodes if str(n.id).startswith("k-" + pref)]
    notes.append(f"节点 {len(kn.nodes)}（讲义 {len(lec_nodes)}）")

    asset = jread(TEXTBOOK / f"{cid}.json", {})
    sections = {s["id"]: s for s in (asset.get("sections") or [])}
    struct = jread(MAT / cid / "ocr" / "structure.json", {})
    chunks = jread(MAT / cid / "chunks.json", [])
    md = TEXTBOOK / f"{cid}.md"
    if not md.exists():
        errs.append(f"{cid}: 缺少整本讲义 Markdown")

    # 讲义节点必须有教材资源，且资源对应的小节真实存在
    for n in lec_nodes:
        if not n.resources:
            errs.append(f"{cid}: 讲义节点 {n.id} 没有教材资源")
            continue
        url = n.resources[0].url
        sid = url.rsplit("/", 1)[-1]
        if sid not in sections:
            errs.append(f"{cid}: 节点 {n.id} 的教材链接 {sid} 不存在")
    lec_secs = [s for sid, s in sections.items() if sid.startswith(pref)]
    notes.append(f"教材节 {len(sections)}（讲义 {len(lec_secs)}）")
    if len(lec_secs) != len(lec_nodes):
        errs.append(f"{cid}: 讲义节数 {len(lec_secs)} != 知识点数 {len(lec_nodes)}")

    lec_chaps = [c for c in (struct.get("chapters") or []) if c.get("part") == "课程讲义"]
    notes.append(f"章节 {len(struct.get('chapters') or [])}（讲义 {len(lec_chaps)}）")
    if len(lec_chaps) != 10:
        errs.append(f"{cid}: 讲义章数 {len(lec_chaps)} != 10")
    for c in lec_chaps:
        if len(c.get("sections") or []) != 4:
            errs.append(f"{cid}: 章 {c.get('title')} 的小节数 != 4")

    lec_chunks = [c for c in chunks if str(c.get("id", "")).startswith(f"lec-chunk-{cid}-")]
    vec = sum(1 for c in lec_chunks if c.get("vector"))
    notes.append(f"语料 {len(chunks)}（讲义 {len(lec_chunks)}，向量 {vec}）")
    if not lec_chunks:
        errs.append(f"{cid}: 没有讲义 RAG 语料")
    if vec < len(lec_chunks) * 0.8:
        errs.append(f"{cid}: 讲义向量覆盖率过低 {vec}/{len(lec_chunks)}")

    # 题目 payload
    qtypes = Counter()
    qbad = []
    for tid, sts in m.stages.items():
        for st in sts:
            for it in st.items:
                qtypes[it.type] += 1
                pl = it.payload or {}
                if it.type == "choice":
                    a, o = pl.get("answer"), pl.get("options") or []
                    if not isinstance(a, int) or not (0 <= a < len(o)):
                        qbad.append(it.id)
                elif it.type == "judge" and not isinstance(pl.get("answer"), bool):
                    qbad.append(it.id)
    notes.append(f"题目 {sum(qtypes.values())}，题型 {dict(qtypes)}")
    if qbad:
        errs.append(f"{cid}: 题目 payload 异常 {len(qbad)} 道，例 {qbad[:3]}")

    # 5C / 能力 / 任务 / 环境
    bycat = Counter(o.category for o in m.outcomes)
    notes.append(f"5C {dict(bycat)}")
    for cat in ("course", "competition", "certificate", "research", "position"):
        if bycat[cat] < 3:
            errs.append(f"{cid}: 5C 分类 {cat} 仅 {bycat[cat]} 条")
    tasks = {t.id for lv in m.levels for t in lv.tasks}
    if set(m.task_ability) != tasks:
        errs.append(f"{cid}: task_ability 未覆盖全部任务（缺 {sorted(tasks - set(m.task_ability))}）")
    if set(kn.task_node_map) != tasks:
        errs.append(f"{cid}: task_node_map 未覆盖全部任务")
    notes.append(f"任务 {len(tasks)} / 能力挂接 {len(m.task_ability)} / 环境 {len(m.env_templates)}")
    if cid != "c-xjp59n" and not m.env_templates:
        errs.append(f"{cid}: 计算机课程缺少实验环境模板")
    return m, sections, vec, len(lec_chunks)


def api_checks(cid: str, m, sections, errs, notes, token: str):
    import httpx

    h = {"Authorization": f"Bearer {token}"}
    client = httpx.Client(timeout=30, headers=h)
    lec_sid = next((sid for sid in sections if sid.startswith(f"lec-{cid}-")), "")
    queries = {
        "asa": "栈的后进先出与括号匹配",
        "suanfa": "动态规划的状态转移方程",
        "database": "事务的 ACID 与隔离级别",
        "c-xjp59n": "终末宿主与中间宿主的区别",
    }
    checks = [
        ("kb.stats", f"{API}/kb/{cid}/stats", lambda r: r.status_code < 400 and r.json().get("ok")),
        ("kb.search", f"{API}/kb/{cid}/search?q={queries[cid]}&k=5",
         lambda r: r.status_code < 400 and len(r.json().get("hits") or []) > 0),
        ("textbook.dir", f"{API}/courses/{cid}/textbook", lambda r: r.status_code < 400),
        ("textbook.section", f"{API}/courses/{cid}/textbook/{lec_sid}",
         lambda r: r.status_code < 400 and len(str(r.json().get("content") or "")) > 200),
        ("material.chapters", f"{API}/material/{cid}/chapters", lambda r: r.status_code < 400),
        ("manifest", f"{API}/courses/{cid}/manifest", lambda r: r.status_code < 400),
        ("admin.pack", f"{API}/admin/{cid}/pack", lambda r: r.status_code < 400),
    ]
    for name, url, ok in checks:
        try:
            r = client.get(url)
            good = ok(r)
            if not good:
                errs.append(f"{cid}: API {name} 返回 {r.status_code} {r.text[:120]}")
            else:
                notes.append(f"API {name} OK")
            if name == "kb.stats" and r.status_code < 400:
                d = r.json()
                notes.append(f"KB 统计 chunks={d.get('textbook_chunks')} "
                             f"chapters={d.get('chapters')} ready={d.get('ready')}")
        except Exception as e:
            errs.append(f"{cid}: API {name} 异常 {type(e).__name__} {str(e)[:100]}")
    client.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--course", default="")
    ap.add_argument("--no-api", action="store_true")
    a = ap.parse_args()
    ids = [a.course] if a.course else COURSES
    token = "" if a.no_api else teacher_token(24)
    all_errs = []
    for cid in ids:
        errs, notes = [], []
        print(f"\n===== {cid} =====")
        try:
            m, sections, vec, nchunks = static(cid, errs, notes)
            if not a.no_api:
                api_checks(cid, m, sections, errs, notes, token)
        except Exception as e:
            errs.append(f"校验抛异常 {type(e).__name__}: {str(e)[:300]}")
        for n in notes:
            print("  ·", n)
        for e in errs:
            print("  ✗", e)
        all_errs += errs
        print(f"  => {'PASS' if not errs else 'FAIL'} ({len(errs)} 项)")
    print("\nVERIFY_COURSES_OK" if not all_errs else f"\nVERIFY_COURSES_FAIL {len(all_errs)} 项")
    sys.exit(1 if all_errs else 0)


if __name__ == "__main__":
    main()
