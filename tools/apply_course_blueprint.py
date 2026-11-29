"""把「课程蓝图 + 生成的数字讲义」落盘成四门成品课。

一次运行会同时写 5 处（与 Explore 调研的教材链路一一对应）::

    packs/<cid>.yaml                                课程包：知识图谱/能力/关卡/题库/5C/环境
    packs/_textbook/<cid>.json                      数字教材正文（知识点资源链接的目标）
    backend/data/materials/<cid>/ocr/structure.json 章节树（知识图谱画布）
    backend/data/materials/<cid>/chunks.json        RAG 检索语料（含 bge-m3 向量）
    backend/data/materials/<cid>/meta.json          教材元信息（仅缺失时创建）

用法::

    python tools/apply_course_blueprint.py --course asa     # 单门
    python tools/apply_course_blueprint.py                  # 四门
    python tools/apply_course_blueprint.py --dry-run        # 只报告不写盘

设计要点：
- **只追加、不覆盖既有内容**：原有题目、5C 条目、知识点节点、教材原件全部保留；
  新增讲义知识点挂在独立根节点下，避免稀释原有能力树的权重（保护既有班级学情口径）。
- **幂等**：以 lec- 前缀识别本脚本产物，重跑会先剔除旧讲义再写入新的。
- 写盘前用 SubjectPack.model_validate 全量校验，任何一门不过就整体中止。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path("D:/DSH")
sys.path.insert(0, str(ROOT / "backend"))
from app.schemas.pack import SubjectPack  # noqa: E402
from app.services.material import embed_texts  # noqa: E402

BLUE = ROOT / "tools" / "blueprints"
GEN = ROOT / "tools" / "_generated"
PACKS = ROOT / "packs"
TEXTBOOK = PACKS / "_textbook"
MAT = ROOT / "backend" / "data" / "materials"
BACKUP = ROOT / "_backup" / "20261113-course-build"
COURSES = ["asa", "suanfa", "database", "c-xjp59n"]
BUILD_DATE = "2026-11-13"

# 本次联网检索到的真实公开站点（用于 5C 溯源，不编造统计与链接）
SRC_COMPETITION = "https://dasai.lanqiao.cn/"
SRC_CERT_CS = "https://www.ruankao.org.cn/"
SRC_CERT_VET = "https://www.cadc.net.cn/"

CATEGORY_META = {
    "course": ("课程", "📘", "#0c8599", "课程目标、学分与先修后续"),
    "competition": ("竞赛", "🏆", "#c9862b", "学科竞赛与技能赛"),
    "certificate": ("证书", "📜", "#3c7d5b", "职业资格与技术认证"),
    "research": ("科研", "🔬", "#6f5bb5", "大创、科研训练与课程论文"),
    "position": ("岗位", "💼", "#b4554d", "岗位能力映射"),
}

# 手写实操题：补齐计算机课程的实验环境与编程题（答案可自动判分）
CODE_TASKS = {
    "asa": [
        {
            "task": "2.1", "fn": "is_valid_parentheses",
            "stem": "编写 Python 函数 `is_valid_parentheses(s)`，判断字符串中的 () [] {} 是否成对且正确嵌套。返回 True 或 False。",
            "scaffold": "def is_valid_parentheses(s):\n    # 在此实现：用栈检查括号匹配\n    pass\n",
            "solution": "def is_valid_parentheses(s):\n    pairs = {')': '(', ']': '[', '}': '{'}\n    stack = []\n    for ch in s:\n        if ch in '([{':\n            stack.append(ch)\n        elif ch in pairs:\n            if not stack or stack.pop() != pairs[ch]:\n                return False\n    return not stack\n",
            "cases": [('"()[]{}"', "True"), ('"(]"', "False"), ('"([{}])"', "True"),
                      ('"((("', "False"), ('""', "True")],
        },
        {
            "task": "4.2", "fn": "binary_search",
            "stem": "编写 Python 函数 `binary_search(arr, target)`，在升序数组 arr 中查找 target，返回其下标；不存在返回 -1。",
            "scaffold": "def binary_search(arr, target):\n    # 在此实现：折半查找\n    pass\n",
            "solution": "def binary_search(arr, target):\n    lo, hi = 0, len(arr) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n        if arr[mid] == target:\n            return mid\n        if arr[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1\n",
            "cases": [('[1, 3, 5, 7, 9], 7', "3"), ('[1, 3, 5, 7, 9], 4', "-1"),
                      ('[], 1', "-1"), ('[2], 2', "0")],
        },
    ],
    "suanfa": [
        {
            "task": "3.1", "fn": "max_subarray",
            "stem": "编写 Python 函数 `max_subarray(nums)`，返回连续子数组的最大和（Kadane 算法）。数组至少含一个元素。",
            "scaffold": "def max_subarray(nums):\n    # 在此实现：动态规划 / Kadane\n    pass\n",
            "solution": "def max_subarray(nums):\n    cur = best = nums[0]\n    for x in nums[1:]:\n        cur = max(x, cur + x)\n        best = max(best, cur)\n    return best\n",
            "cases": [('[-2, 1, -3, 4, -1, 2, 1, -5, 4]', "6"), ('[1]', "1"),
                      ('[-5, -2, -9]', "-2"), ('[5, 4, -1, 7, 8]', "23")],
        },
        {
            "task": "2.1", "fn": "lcs_length",
            "stem": "编写 Python 函数 `lcs_length(a, b)`，返回两个字符串的最长公共子序列长度（子序列不要求连续）。",
            "scaffold": "def lcs_length(a, b):\n    # 在此实现：二维动态规划\n    pass\n",
            "solution": "def lcs_length(a, b):\n    dp = [0] * (len(b) + 1)\n    for ca in a:\n        prev = 0\n        for j, cb in enumerate(b, 1):\n            tmp = dp[j]\n            dp[j] = prev + 1 if ca == cb else max(dp[j], dp[j - 1])\n            prev = tmp\n    return dp[len(b)]\n",
            "cases": [('"abcde", "ace"', "3"), ('"abc", "abc"', "3"),
                      ('"abc", "def"', "0"), ('"", "a"', "0")],
        },
    ],
}


def jread(p: Path, default):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def jwrite(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def backup(cid: str, paths):
    dst_root = BACKUP / cid
    dst_root.mkdir(parents=True, exist_ok=True)
    for p in paths:
        if not p.exists():
            continue
        rel = p.relative_to(ROOT).as_posix().replace("/", "__")
        dst = dst_root / rel
        # 幂等重跑时保留「首次」备份（原始状态），不要用已改过的文件覆盖它
        if dst.exists():
            continue
        if p.is_dir():
            shutil.copytree(p, dst)
        else:
            shutil.copy2(p, dst)


def split_text(text: str, size: int = 620):
    """按段落累积切块，尽量在段落边界断开，保证不丢字。"""
    paras = [p for p in text.split("\n") if p.strip()]
    out, buf = [], ""
    for p in paras:
        while len(p) > size:
            if buf:
                out.append(buf)
                buf = ""
            out.append(p[:size])
            p = p[size:]
        if len(buf) + len(p) + 1 > size and buf:
            out.append(buf)
            buf = ""
        buf = (buf + "\n" + p) if buf else p
    if buf:
        out.append(buf)
    return out or [text[:size]]


def build_plan(cid: str):
    bp = json.loads((BLUE / f"{cid}.json").read_text(encoding="utf-8"))
    gen = jread(GEN / f"{cid}.json", None)
    if not gen:
        raise RuntimeError(f"{cid}: 缺少 tools/_generated/{cid}.json，请先跑 gen_textbooks.py")
    secs = gen["sections"]
    expect = sum(len(ch[3]) for ch in bp["chapters"])
    if len(secs) != expect:
        raise RuntimeError(f"{cid}: 讲义节数 {len(secs)} != 蓝图 {expect}，请先完成全量生成")
    degraded = [s["sid"] for s in secs if s.get("degraded")]
    if degraded:
        print(f"  [warn] {cid} 有 {len(degraded)} 节降级（无题目）: {degraded[:5]}")
    return bp, gen


def apply(cid: str, dry: bool):
    bp, gen = build_plan(cid)
    pack_p = PACKS / f"{cid}.yaml"
    asset_p = TEXTBOOK / f"{cid}.json"
    struct_p = MAT / cid / "ocr" / "structure.json"
    chunks_p = MAT / cid / "chunks.json"
    meta_p = MAT / cid / "meta.json"

    p = yaml.safe_load(pack_p.read_text(encoding="utf-8")) or {}
    dims = {d["id"]: d for d in (p.get("ability_dims") or [])}
    for d in dims.values():
        d.setdefault("short", "")
        if not d.get("short"):
            d["short"] = str(d["name"])[:4]
        if not d.get("desc"):
            d["desc"] = f"{d['name']}：本课程的培养目标维度"

    # 1) 课程元信息
    course = p.setdefault("course", {})
    course.update({
        "name": bp["name"], "direction": bp["direction"],
        "description": bp["description"], "term": bp["term"], "tags": bp["tags"],
    })

    # 2) 关卡与任务（保留 id，补齐目标/描述；任务知识点稍后回填）
    old_levels = {str(l.get("lv")): l for l in (p.get("levels") or [])}
    old_tasks = {t["id"]: t for l in (p.get("levels") or []) for t in (l.get("tasks") or [])}
    levels = []
    for lv, title, goal, tasks in bp["levels"]:
        lv_obj = {"lv": lv, "title": title, "stars": old_levels.get(str(lv), {}).get("stars", lv),
                  "goal": goal, "tasks": []}
        for tid, tname, desc, _chs in tasks:
            old = old_tasks.get(tid, {})
            lv_obj["tasks"].append({
                "id": tid, "name": tname, "description": desc,
                "reward": old.get("reward") or {"base": 100, "bonus": 0},
                "estimate_minutes": old.get("estimate_minutes", 15),
                "knowledge_nodes": list(old.get("knowledge_nodes") or []),
            })
        levels.append(lv_obj)
    p["levels"] = levels
    task_ids = {t["id"] for l in levels for t in l["tasks"]}

    # 3) 知识图谱：独立根节点 → 章 → 节知识点（不动任何既有节点的 parent/weight）
    kn = p.setdefault("knowledge", {})
    nodes = list(kn.get("nodes") or [])
    prefix = f"lec-{cid}-"
    nodes = [n for n in nodes
             if not (str(n.get("id", "")).startswith(prefix)
                     or str(n.get("id", "")).startswith("k-" + prefix)
                     or n.get("id") == f"lec-root-{cid}")]
    root_id = f"lec-root-{cid}"
    nodes.append({
        "id": root_id, "name": f"课程讲义 · {bp['name']}", "short": "数字讲义",
        "description": "本课程 10 章 40 节数字讲义对应的知识点树，与既有能力树并列，不影响原有权重口径。",
    })
    chapter_node_ids = {}
    sec_by_sid = {s["sid"]: s for s in gen["sections"]}
    sec_meta = {}
    # 任务归属一律以蓝图为准（生成结果里的 task 只作参考）；同时记录任务→章号，
    # 用于给「没有任何讲义节」的任务补齐能力挂接与知识点映射。
    bp_task = {}
    for ch_no, ch in enumerate(bp["chapters"], 1):
        for i, sec in enumerate(ch[3], 1):
            if len(sec) > 3 and isinstance(sec[3], str):
                bp_task[(ch_no, i)] = sec[3] or ch[2]
            elif len(sec) > 2 and isinstance(sec[2], str):
                bp_task[(ch_no, i)] = sec[2] or ch[2]
            else:
                bp_task[(ch_no, i)] = ch[2]
    task_chapters = {}
    for _lv, _title, _goal, tasks in bp["levels"]:
        for tid, _tname, _desc, chs in tasks:
            task_chapters[tid] = list(chs or [])
    ch_dim = {n: ch[1] for n, ch in enumerate(bp["chapters"], 1)}
    for ch_no, ch in enumerate(bp["chapters"], 1):
        ch_title = ch[0]
        ch_id = f"{prefix}ch-{ch_no}"
        chapter_node_ids[ch_no] = ch_id
        sec_titles = []
        for i, sec in enumerate(ch[3], 1):
            s = sec_by_sid.get(f"{prefix}{ch_no}-{i}")
            if not s:
                raise RuntimeError(f"{cid}: 缺讲义 {ch_no}.{i}")
            kid = f"k-{s['sid']}"
            sid = s["sid"]
            sec_meta[sid] = {
                "kid": kid, "ch_id": ch_id, "ch_no": ch_no, "ch_title": ch_title,
                "sec_no": s["sec_no"], "title": s["title"], "dim": s["dim"],
                "task": bp_task[(ch_no, i)],
                "content": s["content"], "points": s["points"],
            }
            excerpt = re.sub(r"[#`*\n]+", " ", s["content"])[:110].strip()
            nodes.append({
                "id": kid, "name": s["title"], "short": s["title"][:6],
                "chapter": ch_no, "parent": ch_id,
                "description": "；".join(s["points"])[:220],
                "goal": f"能复述「{s['title']}」的关键原理，并独立完成本节自测题",
                "weight": round(100.0 / len(ch[3]), 2),
                "resources": [{
                    "type": "doc",
                    "title": f"第{ch_no}章 {ch_title} · {s['sec_no']} {s['title']}",
                    "url": f"/api/v1/courses/{cid}/textbook/{sid}",
                    "description": excerpt,
                }],
            })
            sec_titles.append({"title": f"{s['sec_no']} {s['title']}", "page": 0})
        nodes.append({
            "id": ch_id, "name": f"第{ch_no}章 {ch_title}", "short": ch_title[:6],
            "chapter": ch_no, "parent": root_id,
            "description": f"数字讲义第 {ch_no} 章，对应能力维度 {ch[1]}，含 {len(ch[3])} 个知识点。",
            "weight": round(100.0 / len(bp["chapters"]), 2),
        })
        chapter_node_ids[ch_no] = (ch_id, ch_title, sec_titles)
    kn["nodes"] = nodes

    # 4) task_node_map / task_ability
    tnm = kn.setdefault("task_node_map", {}) or {}
    for sid, m in sec_meta.items():
        tid = m["task"]
        if tid not in task_ids:
            raise RuntimeError(f"{cid}: 讲义 {sid} 指向不存在的任务 {tid}")
        lst = [x for x in (tnm.get(tid) or []) if not x.startswith(f"k-{prefix}")]
        lst.append(m["kid"])
        tnm[tid] = lst
    # 没有任何讲义节的任务：按蓝图里该任务覆盖的章，挂上一批讲义知识点
    for tid, chs in task_chapters.items():
        if tnm.get(tid):
            continue
        kids = [m["kid"] for m in sec_meta.values() if m["ch_no"] in set(chs)]
        if kids:
            tnm[tid] = kids
    kn["task_node_map"] = tnm

    ta = p.setdefault("task_ability", {}) or {}
    dims_by_task = {}
    for m in sec_meta.values():
        dims_by_task.setdefault(m["task"], []).append(m["dim"])
    # 同理：空白任务按蓝图章号推出能力维度，保证 task_ability 覆盖全部任务
    for tid, chs in task_chapters.items():
        if tid not in dims_by_task:
            dims_by_task[tid] = [ch_dim[c] for c in chs if c in ch_dim] or [bp["chapters"][0][1]]
    for tid, dim_list in dims_by_task.items():
        if ta.get(tid):
            continue  # 已有口径保持不动
        counts = {}
        for d in dim_list:
            if d not in dims:
                raise RuntimeError(f"{cid}: 未知能力维度 {d}")
            counts[d] = counts.get(d, 0) + 1
        total = sum(counts.values())
        ta[tid] = {d: round(n / total, 3) for d, n in counts.items()}
    p["task_ability"] = ta

    # 5) 题库：每任务追加一个「教材同步练习」阶段（保留所有原题与变体）
    stages = p.setdefault("stages", {}) or {}
    quiz_items_by_task = {}
    for sid, m in sec_meta.items():
        s = sec_by_sid[sid]
        for qi, q in enumerate(s.get("quiz") or [], 1):
            it = {
                "id": f"lec-q-{cid}-{m['ch_no']}-{m['sec_no'].split('.')[1]}-{qi}",
                "type": q["type"],
                "title": "单选题" if q["type"] == "choice" else "判断题",
                "points": 100, "payload": q["payload"],
                "tags": ["textbook-sync", m["kid"]],
                "generated_by": "textbook-blueprint",
                "draft": False, "deleted": False,
            }
            quiz_items_by_task.setdefault(m["task"], []).append(it)
    for tid in task_ids:
        sl = [st for st in (stages.get(tid) or [])
              if st.get("title") != "教材同步练习"]
        items = quiz_items_by_task.get(tid, [])
        if items:
            sl.append({
                "stage": max([int(x.get("stage", 0)) for x in sl], default=-1) + 1,
                "title": "教材同步练习",
                "description": "配套《数字讲义》的自测题，做完即完成本节知识点证据采集",
                "items": items,
            })
        stages[tid] = sl
    p["stages"] = stages

    # 手写实操题（代码环境）
    for spec in CODE_TASKS.get(cid, []):
        tid = spec["task"]
        if tid not in stages:
            stages[tid] = []
        qid = f"lec-code-{cid}-{spec['fn']}"
        stages[tid] = [st for st in stages[tid]
                       if not any(it.get("id") == qid for it in (st.get("items") or []))]
        cases = [{"input": f"[{inp}]" if ", " in inp else f"[{inp}]",
                  "expected": exp, "hidden": i > 0, "weight": 1}
                 for i, (inp, exp) in enumerate(spec["cases"])]
        # 多参数场景修正：input 已是 "[args...]" 形式，直接当参数列表用
        for c, (inp, _exp) in zip(cases, spec["cases"]):
            c["input"] = f"[{inp}]"
        item = {
            "id": qid, "type": "code_run", "title": "编程实操", "points": 100,
            "payload": {
                "stem": spec["stem"], "language": "python", "judge_mode": "return",
                "function_name": spec["fn"], "scaffold": spec["scaffold"],
                "solution": spec["solution"], "testcases": cases,
                "time_limit_ms": 5000, "env_id": "python3",
            },
            "tags": ["textbook-sync", "practical"], "generated_by": "textbook-blueprint",
            "draft": False, "deleted": False,
        }
        stages[tid].append({
            "stage": max([int(x.get("stage", 0)) for x in stages[tid]], default=-1) + 1,
            "title": "编程实操", "description": "在 Python3 实验环境中完成并自动评测",
            "items": [item],
        })

    # 6) 5C：追加带公开来源的目标条目
    outcomes = [o for o in (p.get("outcomes") or [])
                if not str(o.get("id", "")).startswith(f"lec-oc-{cid}-")]
    src_course = [u for _t, u in bp["sources"]]
    cert_src = SRC_CERT_VET if cid == "c-xjp59n" else SRC_CERT_CS
    for i, (cat, title, desc, meta, req) in enumerate(bp["outcomes"], 1):
        requirements = {}
        for kv in req.split(","):
            k, v = kv.split(":")
            requirements[k.strip()] = int(v)
        if cat == "competition":
            urls = [SRC_COMPETITION] + src_course[:1]
        elif cat == "certificate":
            urls = [cert_src] + src_course[:1]
        else:
            urls = src_course[:2]
        outcomes.append({
            "id": f"lec-oc-{cid}-{i}", "category": cat, "title": title,
            "desc": desc, "meta": meta, "requirements": requirements, "weights": {},
            "provenance": {
                "agent": "course-blueprint", "researched_at": BUILD_DATE,
                "source_urls": urls,
                "evidence": "依据本次联网核对的公开教学大纲/赛事与考试官方站点做课程目标映射；"
                            "不含任何本校学生统计或就业率数据。",
                "confidence": "medium" if cat in ("course", "competition", "certificate") else "low",
            },
        })
    p["outcomes"] = outcomes
    cats = p.setdefault("categories", {}) or {}
    for k, (label, icon, color, desc) in CATEGORY_META.items():
        cats.setdefault(k, {"label": label, "icon": icon, "color": color, "desc": desc})
    p["categories"] = cats

    # 7) 实验环境
    envs = p.setdefault("env_templates", []) or []
    have_env = {e.get("id") for e in envs}
    for eid, kind, image, lang, desc in bp.get("env", []):
        if eid not in have_env:
            envs.append({"id": eid, "kind": kind, "image": image, "language": lang,
                         "packages": [], "description": desc})
    p["env_templates"] = envs

    # 8) 校验课程包（任何一门失败即整体中止）
    model = SubjectPack.model_validate(p)
    clean = model.model_dump(mode="json", exclude_none=True)

    # 9) 教材资产：正文
    asset = jread(asset_p, {"course_id": cid, "source": "", "sections": []})
    old_secs = [s for s in (asset.get("sections") or [])
                if not str(s.get("id", "")).startswith(prefix)]
    new_secs = []
    for sid, m in sec_meta.items():
        new_secs.append({
            "id": sid, "title": m["title"],
            "chapter": f"第{m['ch_no']}章 {m['ch_title']}",
            "node_ids": [m["kid"]], "content": m["content"],
        })
    asset.update({
        "course_id": cid,
        "source": "课程讲义 · 联网核对公开教学大纲后原创编写（不复制教材原文）",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "count": len(old_secs) + len(new_secs),
        "sections": old_secs + new_secs,
        "sources": [{"title": t, "url": u} for t, u in bp["sources"]],
    })

    # 10) 章节树
    struct = jread(struct_p, {"chapters": [], "toc": []})
    old_chaps = [c for c in (struct.get("chapters") or []) if c.get("part") != "课程讲义"]
    new_chaps = []
    for ch_no, (ch_id, ch_title, sec_titles) in chapter_node_ids.items():
        new_chaps.append({
            "title": f"第{ch_no}章 {ch_title}", "page": 0, "part": "课程讲义",
            "sections": sec_titles,
        })
    struct["chapters"] = old_chaps + new_chaps
    struct.setdefault("toc", [])

    # 11) RAG 语料 + 向量
    chunks = [c for c in (jread(chunks_p, []) or [])
              if not str(c.get("id", "")).startswith(f"lec-chunk-{cid}-")]
    new_chunks = []
    for sid, m in sec_meta.items():
        head = f"第{m['ch_no']}章 {m['ch_title']}\n{m['sec_no']} {m['title']}\n"
        for i, piece in enumerate(split_text(head + m["content"])):
            new_chunks.append({
                "id": f"lec-chunk-{cid}-{m['ch_no']}-{m['sec_no'].split('.')[1]}-{i}",
                "page": 0,
                "title": f"第{m['ch_no']}章 {m['ch_title']} · {m['title']}",
                "text": piece, "chars": len(piece),
            })
    vecs = []
    if not dry:
        try:
            vecs = embed_texts([c["text"] for c in new_chunks])
            for c, v in zip(new_chunks, vecs or []):
                if v:
                    c["vector"] = v
        except Exception as e:
            print(f"  [warn] {cid} 向量生成失败，退化为词法检索：{type(e).__name__} {str(e)[:100]}")
    all_chunks = chunks + new_chunks

    if dry:
        print(f"[dry] {cid}: nodes={len(clean['knowledge']['nodes'])} "
              f"chapters={len(struct['chapters'])} sections={len(asset['sections'])} "
              f"chunks={len(all_chunks)} outcomes={len(clean['outcomes'])} "
              f"questions={sum(len(st.get('items') or []) for sl in clean['stages'].values() for st in sl)}")
        return clean

    # 12) 备份 + 写盘
    backup(cid, [pack_p, asset_p, struct_p, chunks_p, meta_p])
    pack_p.write_text(yaml.safe_dump(clean, allow_unicode=True, sort_keys=False), encoding="utf-8")
    jwrite(asset_p, asset)
    jwrite(struct_p, struct)
    jwrite(chunks_p, all_chunks)

    # 整本讲义 Markdown：目录 + 章 + 节 + 参考来源，便于老师通读/导出
    md_p = TEXTBOOK / f"{cid}.md"
    lines = [
        f"# {bp['name']} · 数字教材讲义",
        "",
        f"> {bp['description']}",
        "",
        f"> 学时：{bp['term']}　|　章节：{len(bp['chapters'])} 章 {len(sec_meta)} 节",
        "> 本讲义由平台依据公开教学大纲自行组建、原创编写，不复制任何已出版教材原文。",
        "",
        "## 目录",
        "",
    ]
    for ch_no, ch in enumerate(bp["chapters"], 1):
        lines.append(f"- 第{ch_no}章 {ch[0]}")
        for i, sec in enumerate(ch[3], 1):
            lines.append(f"  - {ch_no}.{i} {sec[0]}")
    lines += ["", "## 参考的公开教学大纲", ""]
    lines += [f"- [{t}]({u})" for t, u in bp["sources"]]
    lines += [""]
    for ch_no, (ch_id, ch_title, sec_titles) in chapter_node_ids.items():
        lines += [f"# 第{ch_no}章 {ch_title}", ""]
        for sid, m in sec_meta.items():
            if m["ch_no"] != ch_no:
                continue
            lines += [f"## {m['sec_no']} {m['title']}", "", m["content"], ""]
    md_p.write_text("\n".join(lines), encoding="utf-8")
    if not meta_p.exists():
        jwrite(meta_p, {
            "source": "课程讲义", "filename": "数字教材讲义.md",
            "bytes": sum(len(m["content"]) for m in sec_meta.values()),
            "pages": 1, "has_text": True, "chunk_size": 620,
            "embedded": sum(1 for c in new_chunks if c.get("vector")),
            "note": "由 tools/apply_course_blueprint.py 依据公开教学大纲组建的原创讲义",
            "sources": [{"title": t, "url": u} for t, u in bp["sources"]],
        })
    else:
        meta = jread(meta_p, {})
        meta.setdefault("sources", [{"title": t, "url": u} for t, u in bp["sources"]])
        meta["note"] = (meta.get("note", "") + "；另含原创课程讲义").strip("；")
        jwrite(meta_p, meta)

    vec_n = sum(1 for c in new_chunks if c.get("vector"))
    print(f"[OK] {cid}: 节点 {len(clean['knowledge']['nodes'])}（新增 {len(sec_meta)}）"
          f" / 教材节 {len(asset['sections'])} / 章节 {len(struct['chapters'])}"
          f" / 语料 {len(all_chunks)}（新增 {len(new_chunks)}、向量 {vec_n}）"
          f" / 5C {len(clean['outcomes'])} / 任务 {len(task_ids)}"
          f" / 题目 {sum(len(st.get('items') or []) for sl in clean['stages'].values() for st in sl)}")
    return clean


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--course", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ids = [a.course] if a.course else COURSES
    # 先全部校验（不写盘），避免中途失败留下半套数据
    plans = {}
    for cid in ids:
        print(f"[check] {cid}")
        plans[cid] = apply(cid, dry=True)
    if a.dry_run:
        print("DRY_RUN_OK（未写盘）")
        return
    for cid in ids:
        apply(cid, dry=False)
    print("APPLY_COURSE_BLUEPRINT_OK")


if __name__ == "__main__":
    main()
