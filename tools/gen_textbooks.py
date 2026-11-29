"""按课程蓝图批量生成「精炼成品版」数字教材讲义 + 同步自测题。

用法::

    python tools/gen_textbooks.py                     # 四门课全量（断点续跑）
    python tools/gen_textbooks.py --course asa        # 只生成一门
    python tools/gen_textbooks.py --limit 4           # 每门只跑前 4 节（冒烟）
    python tools/gen_textbooks.py --concurrency 6

真源: tools/blueprints/<cid>.json
产出: tools/_generated/<cid>.json       （供 apply_course_blueprint.py 消费）
缓存: tools/_generated/cache/<cid>/<sid>.txt  （单节原始模型输出，成功才写）
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path("D:/DSH")
sys.path.insert(0, str(ROOT / "backend"))
from app.core.config import settings  # noqa: E402
from app.services.llm import LLMClient, get_llm  # noqa: E402

BLUE = ROOT / "tools" / "blueprints"
OUT = ROOT / "tools" / "_generated"
CACHE = OUT / "cache"
COURSES = ["asa", "suanfa", "database", "c-xjp59n"]

SYSTEM = """你是一位中国高校课程的主讲教师，正在为本校平台的数字教材撰写讲义。
要求：
1. 只写你自己组织的原创讲解，不要复制任何已出版教材的原文，不要出现「根据某教材第X页」之类表述。
2. 用简体中文，术语准确、定义清晰；面向本科生，不写空泛套话。
3. 结构：先用两三句话说明本节要解决什么问题，再分 2-4 个小标题讲清概念/原理/关键步骤，
   然后给一个具体例子（数值、代码或病例），最后写「易错点」和「本节小结」。
4. 涉及计算或算法时把复杂度/公式写清楚；涉及代码时给出可直接运行的简短 Python 或 SQL 片段。
5. 不要编造统计数字、就业率、法规条款或文献出处；没有把握就写原理，不写数字。
6. 严禁输出与本节主题无关的内容，不要写「作为 AI」之类的话。
"""

TEMPLATE = """课程：{course}
第 {ch_no} 章：{ch_title}
本节：{sec_no} {sec_title}
本节必须讲到的要点：{points}
{code_req}

请写 600-750 字的讲义正文（不要超过 800 字），然后严格按下面格式输出，不要加任何解释或额外标记：

<<<CONTENT>>>
（这里写讲义正文，Markdown 小标题用 ##，代码用三反引号包起来）

<<<QUIZ>>>
Q|choice|这里写单选题题干|选项A文本|选项B文本|选项C文本|选项D文本|正确选项序号0到3|一句话解析
Q|judge|这里写判断题题干，陈述一个明确的事实|true或false|一句话解析

题目规则：两道题都必须只考本节讲过的概念，答案唯一且解析能在本节正文里找到依据；
题干、选项、解析里都不要出现竖线 | ，不要用「以上都对」这类选项。
"""


def read_blueprint(cid: str) -> dict:
    return json.loads((BLUE / f"{cid}.json").read_text(encoding="utf-8"))


def section_jobs(bp: dict):
    """展开蓝图 → [{sid, ch_no, ch_title, sec_no, title, points, dim, task, code}]"""
    jobs = []
    for ch_no, ch in enumerate(bp["chapters"], 1):
        ch_title, dim, ch_task, sects = ch[0], ch[1], ch[2], ch[3]
        for i, sec in enumerate(sects, 1):
            title, points = sec[0], sec[1]
            # 兼容两种写法：[标题, 要点, code, task?] 与 [标题, 要点, task]
            third = sec[2] if len(sec) > 2 else 0
            if isinstance(third, str):
                code = False
                task = third or ch_task
            else:
                code = bool(third)
                task = (sec[3] if len(sec) > 3 else "") or ch_task
            sid = f"lec-{bp['id']}-{ch_no}-{i}"
            jobs.append({
                "sid": sid,
                "ch_no": ch_no,
                "ch_title": ch_title,
                "sec_no": f"{ch_no}.{i}",
                "title": title,
                "points": [p.strip() for p in points.split("|") if p.strip()],
                "dim": dim,
                "task": task,
                "code": bool(code),
            })
    return jobs


def parse_output(raw: str, job: dict):
    """拆讲义 + 两道自测题 → (content, quiz[])"""
    m = re.search(r"<<<CONTENT>>>\s*(.*?)(?:<<<QUIZ>>>|$)", raw, re.S)
    content = (m.group(1) if m else raw).strip()
    # 去掉模型偶尔补的收尾标记
    content = re.sub(r"<<<[^>]+>>>", "", content).strip()
    qm = re.search(r"<<<QUIZ>>>(.*)$", raw, re.S)
    quiz = []
    if qm:
        for line in qm.group(1).splitlines():
            line = line.strip()
            if not line.startswith("Q|"):
                continue
            parts = [p.strip() for p in line.split("|")]
            try:
                if parts[1] == "choice" and len(parts) >= 9:
                    ans = int(re.sub(r"[^0-3]", "", parts[7]) or 0)
                    opts = parts[3:7]
                    quiz.append({
                        "type": "choice",
                        "payload": {
                            "stem": parts[2], "options": opts, "answer": ans,
                            "explain": parts[8],
                        },
                    })
                elif parts[1] == "judge" and len(parts) >= 5:
                    val = parts[3].lower() in ("true", "对", "正确", "1", "yes")
                    quiz.append({
                        "type": "judge",
                        "payload": {
                            "stem": parts[2], "answer": val, "explain": parts[4],
                        },
                    })
            except (ValueError, IndexError):
                continue
    return content, quiz


async def one(job: dict, bp: dict, llm, sem, cache_dir: Path, stats):
    cf = cache_dir / f"{job['sid']}.txt"
    if cf.exists():
        raw = cf.read_text(encoding="utf-8")
        content, quiz = parse_output(raw, job)
        stats["cached"] += 1
        return {**job, "content": content, "quiz": quiz}

    code_req = (
        "本节需要给一个可运行的简短代码示例（Python 或 SQL），并在正文里解释它的关键点。"
        if job["code"] else "本节以概念与原理讲解为主，不需要代码。"
    )
    prompt = TEMPLATE.format(
        course=bp["name"], ch_no=job["ch_no"], ch_title=job["ch_title"],
        sec_no=job["sec_no"], sec_title=job["title"],
        points="；".join(job["points"]), code_req=code_req,
    )
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    last = ""
    async with sem:
        for attempt in range(3):
            try:
                raw = await llm.chat(msgs, temperature=0.5, max_tokens=2400, retries=1)
                content, quiz = parse_output(raw, job)
                if len(content) >= 260 and quiz:
                    cf.write_text(raw, encoding="utf-8")
                    stats["ok"] += 1
                    return {**job, "content": content, "quiz": quiz}
                last = f"短内容({len(content)}字)/题目{len(quiz)}道"
            except Exception as e:
                last = f"{type(e).__name__}: {str(e)[:120]}"
            await asyncio.sleep(1.5 * (attempt + 1))
    stats["fail"] += 1
    stats["errors"].append((job["sid"], last))
    # 兜底：用要点拼一段可检索的讲义，题目留空（后续不会写进闯关）
    fallback = f"## {job['title']}\n\n" + "\n\n".join(
        f"- {p}" for p in job["points"]
    ) + "\n\n## 本节小结\n\n本节要点见上文清单，完整讲义待补充。"
    return {**job, "content": fallback, "quiz": [], "degraded": True}


async def build(cid: str, llm, limit: int, conc: int):
    bp = read_blueprint(cid)
    jobs = section_jobs(bp)
    if limit:
        jobs = jobs[:limit]
    cache_dir = CACHE / cid
    cache_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(conc)
    stats = {"ok": 0, "cached": 0, "fail": 0, "errors": []}
    t0 = time.time()
    tasks = [one(j, bp, llm, sem, cache_dir, stats) for j in jobs]
    results = []
    for i, fut in enumerate(asyncio.as_completed(tasks), 1):
        results.append(await fut)
        if i % 10 == 0 or i == len(tasks):
            print(f"  [{cid}] {i}/{len(tasks)}  ok={stats['ok']} cached={stats['cached']} fail={stats['fail']}  {time.time()-t0:.0f}s", flush=True)
    results.sort(key=lambda x: (x["ch_no"], int(x["sec_no"].split(".")[1])))
    out = {
        "course_id": cid,
        "name": bp["name"],
        "sources": bp["sources"],
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sections": results,
        "stats": {k: v for k, v in stats.items() if k != "errors"},
        "errors": stats["errors"],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{cid}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    chars = sum(len(r["content"]) for r in results)
    quizzes = sum(len(r["quiz"]) for r in results)
    print(f"[{cid}] DONE sections={len(results)} chars={chars} quiz={quizzes} "
          f"ok={stats['ok']} cached={stats['cached']} fail={stats['fail']} "
          f"elapsed={time.time()-t0:.0f}s -> {OUT / (cid + '.json')}")
    return stats


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--course", default="", help="只跑某一门课 id")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=8)
    a = ap.parse_args()
    # 主模型 qwen3-32b 已下线（404），默认客户端每次都要白跑一次请求再降级。
    # 教材批量生成直接指向校内网关，省掉这次往返，也让并发全部落在可用端点上。
    gw = settings.GATEWAY_BASE_URL.rstrip("/") + "/chat/completions"
    llm = LLMClient(api_url=gw, api_key=settings.GATEWAY_API_KEY,
                    model=settings.GATEWAY_TEXT_MODEL)
    if not llm.available:
        llm = get_llm()
    assert llm.available, "LLM 未配置"
    ids = [a.course] if a.course else COURSES
    total_fail = 0
    for cid in ids:
        st = await build(cid, llm, a.limit, a.concurrency)
        total_fail += st["fail"]
    print("GEN_TEXTBOOKS_OK" if not total_fail else f"GEN_TEXTBOOKS_PARTIAL fail={total_fail}")


if __name__ == "__main__":
    asyncio.run(main())
