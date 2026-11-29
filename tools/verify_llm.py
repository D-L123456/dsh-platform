#!/usr/bin/env python
"""验证 LLM 链路：创建 5C 会话并入场（SSE），看事件与是否真的拿到模型输出。"""
import json
import sys
import time

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:13333"
c = httpx.Client(base_url=BASE, timeout=60.0)

r = c.post("/api/v1/auth/login", json={"username": "deploy_check", "password": "Verify#2026!"})
tok = r.json().get("token", "")
H = {"Authorization": f"Bearer {tok}"}
print(f"登录: {'OK' if tok else '失败'}")

r = c.post("/api/v1/swarm/sessions", headers=H, json={
    "course_id": "asa", "category": "position",
    "target": "数据结构基础能力自检", "mode": "chat",
})
print(f"创建会话: HTTP {r.status_code} {r.text[:200]}")
if r.status_code != 200:
    sys.exit(1)
sid = r.json()["sid"]
print(f"sid = {sid}\n")

print("入场（SSE，最多等 180 秒）…")
kinds = {}
texts = []
t0 = time.time()
try:
    with c.stream("POST", f"/api/v1/swarm/sessions/{sid}/boot", headers=H,
                  json={}, timeout=200.0) as resp:
        print(f"HTTP {resp.status_code}  content-type={resp.headers.get('content-type')}")
        for line in resp.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if not raw or raw == "[DONE]":
                continue
            try:
                ev = json.loads(raw)
            except Exception:  # noqa: BLE001
                continue
            k = ev.get("type") or ev.get("event") or "?"
            kinds[k] = kinds.get(k, 0) + 1
            txt = ev.get("text") or ev.get("delta") or ev.get("content") or ""
            if isinstance(txt, str) and txt.strip():
                texts.append(txt.strip())
            if time.time() - t0 > 180:
                print("  超时停止")
                break
except Exception as exc:  # noqa: BLE001
    print(f"SSE 异常: {exc}")

print(f"\n耗时 {time.time() - t0:.1f}s")
print("事件统计:", json.dumps(kinds, ensure_ascii=False))
if texts:
    joined = " ".join(texts)
    print(f"文本片段 {len(texts)} 条，共 {len(joined)} 字")
    print("样例:", joined[:220].replace("\n", " "))
else:
    print("没有拿到任何文本内容")
