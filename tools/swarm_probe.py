"""5C 专家团真实链路回归探针。

覆盖：建会话 → 入场探查（SSE）→ 协作追问（SSE）→ 评审报告（SSE）→ 刷新回放。
不 mock LLM / 联网：搜索或模型不可用时应当走降级分支并明确标注，探针会打印出来。

用法：
    D:/python/python.exe tools/swarm_probe.py [course_id] [category]
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any, Dict, List

BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend")
sys.path.insert(0, BACKEND)

import httpx  # noqa: E402

BASE = "http://127.0.0.1:8000/api/v1"


def make_token(wanted_uid: int | None = None) -> tuple[int, str]:
    import asyncio
    from sqlalchemy import select
    from app.core.database import AsyncSessionLocal
    from app.core.security import create_access_token
    from app.models.base import User

    async def _run():
        async with AsyncSessionLocal() as db:
            stmt = select(User).where(User.role == "student").order_by(User.id)
            if wanted_uid is not None:
                stmt = select(User).where(User.id == wanted_uid)
            row = (await db.execute(stmt.limit(1))).scalar_one_or_none()
            if row is None:
                raise RuntimeError("库里没有学生账号，先注册一个再跑探针")
            return row.id, create_access_token(row.id, row.role, int(row.token_version or 0))

    return asyncio.run(_run())


def read_sse(resp: httpx.Response) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for line in resp.iter_lines():
        if not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if not raw or raw == "[DONE]":
            continue
        try:
            events.append(json.loads(raw))
        except ValueError:
            continue
    return events


def summarize(events: List[Dict[str, Any]]) -> str:
    counts: Dict[str, int] = {}
    for e in events:
        counts[e.get("type", "?")] = counts.get(e.get("type", "?"), 0) + 1
    return json.dumps(counts, ensure_ascii=False)


def main() -> int:
    # 供 UI 探针复用：只打印一枚可直接注入 localStorage 的学生 token
    if len(sys.argv) > 1 and sys.argv[1] == "--token":
        print(make_token(int(sys.argv[2]) if len(sys.argv) > 2 else None)[1])
        return 0
    course_id = sys.argv[1] if len(sys.argv) > 1 else "database"
    category = sys.argv[2] if len(sys.argv) > 2 else "position"
    uid, token = make_token(int(sys.argv[3]) if len(sys.argv) > 3 else None)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    print(f"[setup] student uid={uid} course={course_id} category={category}")

    with httpx.Client(timeout=300.0, headers=headers) as c:
        # 0) 配置
        r = c.get(f"{BASE}/swarm/teams")
        r.raise_for_status()
        print(f"[teams] {[(t['category'], t['enabled']) for t in r.json()['teams']]}")

        # 1) 建会话
        r = c.post(f"{BASE}/swarm/sessions", json={"course_id": course_id, "category": category})
        if r.status_code != 200:
            print(f"[create] FAIL {r.status_code} {r.text[:300]}")
            return 1
        sid = r.json()["sid"]
        print(f"[create] sid={sid}")

        # 2) 入场
        t0 = time.time()
        with c.stream("POST", f"{BASE}/swarm/sessions/{sid}/boot", json={}) as resp:
            if resp.status_code != 200:
                print(f"[boot] FAIL {resp.status_code} {resp.read().decode()[:300]}")
                return 1
            boot = read_sse(resp)
        print(f"[boot] {time.time() - t0:.1f}s events={summarize(boot)}")
        for e in boot:
            if e.get("type") in ("thought", "tool", "handoff") and e.get("text"):
                print(f"    {e['type']:<8} {e.get('agent', ''):<7} {e['text'][:110]}")
        errs = [e for e in boot if e.get("type") == "error"]
        if errs:
            print(f"[boot] ERROR FRAME: {errs[0]['text'][:200]}")
            return 1

        # 3) 追问
        t0 = time.time()
        question = {
            "position": "以我现在的能力，最接近哪个岗位？这类岗位通常要求哪些技能？",
            "competition": "以我现在的能力，适合先参加哪类学科竞赛？备赛该从哪个知识点补起？",
            "certificate": "以我现在的能力，适合先准备哪个认证考试？备考该从哪块知识补起？",
            "research": "以我现在的能力，适合从哪个研究方向入门？该先补哪块知识？",
        }.get(category, "以我现在的能力，下一步该怎么走？")
        with c.stream("POST", f"{BASE}/swarm/sessions/{sid}/message",
                      json={"content": question}) as resp:
            if resp.status_code != 200:
                print(f"[message] FAIL {resp.status_code} {resp.read().decode()[:300]}")
                return 1
            msg = read_sse(resp)
        print(f"[message] {time.time() - t0:.1f}s events={summarize(msg)}")
        answer = next((e.get("text", "") for e in msg if e.get("type") == "message"), "")
        print(f"[message] answer {len(answer)} chars: {answer[:180]}...")
        if not answer:
            print("[message] FAIL 没有拿到完整发言")
            return 1

        # 4) 报告
        t0 = time.time()
        with c.stream("POST", f"{BASE}/swarm/sessions/{sid}/report", json={}) as resp:
            if resp.status_code != 200:
                print(f"[report] FAIL {resp.status_code} {resp.read().decode()[:300]}")
                return 1
            rep_events = read_sse(resp)
        print(f"[report] {time.time() - t0:.1f}s events={summarize(rep_events)}")
        frame = next((e for e in rep_events if e.get("type") == "report"), None)
        if not frame:
            print("[report] FAIL 没有 report 帧")
            return 1
        rep = frame["payload"]["report"]
        print(f"[report] score={rep['score']} rubric={[(x['key'], x['score']) for x in rep['rubric']]} "
              f"confidence={rep['confidence']} degraded={rep['degraded']}")
        assert rep["score"] == sum(x["score"] for x in rep["rubric"]), "总分与分项不一致"

        # 5) 刷新回放
        d = c.get(f"{BASE}/swarm/sessions/{sid}").json()
        print(f"[replay] status={d['session']['status']} events={len(d['events'])} "
              f"briefing_online={d['session']['briefing'].get('online')} "
              f"report_score={d['report']['score'] if d['report'] else None}")
        kinds = {e["type"] for e in d["events"]}
        # 2026-11-11 起新增 Lead 分派 / 子智能体意见卡 / 汇总事件
        for need in ("thought", "tool", "handoff", "delegate", "opinion",
                     "merge", "message", "report"):
            assert need in kinds, f"回放缺少 {need} 事件"
        assert d["report"] and d["report"]["score"] == rep["score"], "报告未正确落库"

    print("SWARM_PROBE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
