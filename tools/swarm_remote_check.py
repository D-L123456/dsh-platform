"""在服务器上检查 5C 专家团「联网 + 模型」真实状态。

不 mock 任何东西：建会话 → 跑入场 SSE → 读回放，把
「检索是否命中 / 模型是否归纳成功 / 是否降级」打成一行结论。

用法（在服务器上）：
    cd /opt/dsh/backend && .venv/bin/python /tmp/swarm_remote_check.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

BASE_DIR = "/opt/dsh/backend"
sys.path.insert(0, BASE_DIR)
os.chdir(BASE_DIR)

import httpx  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.models.base import User  # noqa: E402
from app.services.llm import get_llm  # noqa: E402
from app.services.search import search_status  # noqa: E402

API = "http://127.0.0.1:4399/api/v1"
COURSE = sys.argv[1] if len(sys.argv) > 1 else "c-xjp59n"
CATEGORY = sys.argv[2] if len(sys.argv) > 2 else "position"


async def student_token():
    async with AsyncSessionLocal() as db:
        row = (
            await db.execute(
                select(User).where(User.role == "student").order_by(User.id).limit(1)
            )
        ).scalar_one_or_none()
        if row is None:
            raise SystemExit("库里没有学生账号")
        return create_access_token(row.id, row.role, int(row.token_version or 0)), row.id


def _read_sse(resp) -> list:
    events = []
    for line in resp.iter_lines():
        if not line or not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if not raw or raw == "[DONE]":
            continue
        try:
            events.append(json.loads(raw))
        except Exception:  # noqa: BLE001
            pass
    return events


async def main() -> None:
    print("=== search_status ===")
    print(json.dumps(search_status(), ensure_ascii=False))
    llm = get_llm()
    print("=== llm ===")
    print("available:", llm.available, "| model:", llm.model, "| targets:", [t[2] for t in llm._targets()])
    try:
        reply = await llm.chat([{"role": "user", "content": "回复两个字：在线"}], max_tokens=16)
        print("chat ok:", reply.strip()[:40])
    except Exception as exc:  # noqa: BLE001
        print("chat FAIL:", type(exc).__name__, str(exc)[:200])

    token, uid = await student_token()
    print("=== session (uid=%s) ===" % uid)
    headers = {"Authorization": "Bearer " + token}
    async with httpx.AsyncClient(timeout=180, trust_env=False) as client:
        r = await client.post(
            f"{API}/swarm/sessions",
            headers=headers,
            json={"course_id": COURSE, "category": CATEGORY, "target": "", "mode": "chat"},
        )
        print("create:", r.status_code)
        if r.status_code >= 400:
            print(r.text[:400])
            return
        sid = r.json().get("sid") or (r.json().get("session") or {}).get("sid")
        print("sid:", sid)

        boot = await client.post(f"{API}/swarm/sessions/{sid}/boot", headers=headers)
        events = _read_sse(boot)
        print("boot events:", len(events))
        for ev in events:
            t, who, text = ev.get("type"), ev.get("agent") or ev.get("seat"), ev.get("text") or ""
            if t == "tool":
                p = ev.get("payload") or {}
                print(f"  tool[{p.get('phase')}] ok={p.get('ok')} links={len(p.get('links') or [])} | {text[:60]}")
            elif t == "thought":
                p = ev.get("payload") or {}
                if p.get("level") == "warn" or p.get("phase") in ("ready", "briefing"):
                    print(f"  thought[{who}] level={p.get('level')} | {text[:120]}")

        detail = await client.get(f"{API}/swarm/sessions/{sid}", headers=headers)
        d = detail.json()
        brief = ((d.get("session") or {}).get("briefing") or {})
        print("=== briefing ===")
        print(
            "online:", brief.get("online"),
            "| degraded:", brief.get("degraded"),
            "| sources:", len(brief.get("sources") or []),
            "| findings:", len(brief.get("findings") or []),
            "| reason:", (brief.get("reason") or "")[:80],
        )
        print("summary:", (brief.get("summary") or "")[:160])
        for s in (brief.get("sources") or [])[:3]:
            print("  -", (s.get("url") or "")[:90])

        # 追问一次：验证模型流式回答 + 是否仍标注来源
        print("=== ask ===")
        q = await client.post(
            f"{API}/swarm/sessions/{sid}/message",
            headers=headers,
            json={"content": "兽医寄生虫学应届生进宠物医院，最需要补的能力是什么？说三点，并说明依据。"},
        )
        mev = _read_sse(q)
        # 增量事件的文本在 text 字段（不是 delta）：engine 里 message_delta 用的是 text
        answer = "".join(
            (e.get("text") or "") for e in mev if e.get("type") == "message_delta"
        )
        print("message events:", len(mev), "| answer chars:", len(answer))
        print("answer head:", answer[:160].replace("\n", " "))
        warns = [e for e in mev if (e.get("payload") or {}).get("level") == "warn"]
        print("warn events:", len(warns), [w.get("text", "")[:40] for w in warns])


asyncio.run(main())
