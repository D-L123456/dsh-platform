#!/usr/bin/env python
"""
部署后端到端验证（经 SSH 隧道或直连）。
用法：python tools/verify_deploy.py [base_url]
默认 http://127.0.0.1:13333（隧道）
"""
import json
import sys

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:13333"
UNAME = "deploy_check"
PASS = "Verify#2026!"

ok = 0
fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print(f"  [OK]   {name}" + (f"  {detail}" if detail else ""))
    else:
        fail += 1
        print(f"  [FAIL] {name}  {detail}")


c = httpx.Client(base_url=BASE, timeout=60.0)

print("=" * 68)
print("1. 认证")
print("-" * 68)
r = c.post("/api/v1/auth/register", json={"username": UNAME, "password": PASS, "name": "部署自检"})
reg = r.json() if r.status_code == 200 else {}
print(f"  注册: HTTP {r.status_code} {reg.get('error', '')}")
if not reg.get("success"):
    r = c.post("/api/v1/auth/login", json={"username": UNAME, "password": PASS})
    reg = r.json()
    print(f"  已存在则登录: HTTP {r.status_code}")
check("注册/登录", bool(reg.get("success")), f"user_id={reg.get('user_id')}")

token = reg.get("token", "")
H = {"Authorization": f"Bearer {token}"}
check("拿到 token", bool(token), f"{len(token)} 字符")

r = c.get("/api/v1/auth/me", headers=H)
check("/auth/me", r.status_code == 200, f"HTTP {r.status_code}")

print()
print("=" * 68)
print("2. 课程包（验证 packs 目录解析）")
print("-" * 68)
for cid in ("asa", "suanfa", "database", "c-xjp59n"):
    r = c.get(f"/api/v1/courses/{cid}/manifest", headers=H)
    if r.status_code == 200:
        m = r.json()
        kn = m.get("knowledge", {}).get("nodes", [])
        tasks = m.get("tasks", [])
        st = m.get("stages", [])
        check(f"manifest {cid}", True, f"知识点 {len(kn)} / 任务 {len(tasks)} / 关卡 {len(st)}")
    else:
        check(f"manifest {cid}", False, f"HTTP {r.status_code}")

print()
print("=" * 68)
print("3. 知识库（验证 chunks.json + numpy + 公网 embedding）")
print("-" * 68)
for cid in ("asa", "database"):
    r = c.get(f"/api/v1/kb/{cid}/stats", headers=H)
    if r.status_code == 200:
        check(f"kb stats {cid}", True, json.dumps(r.json(), ensure_ascii=False)[:150])
    else:
        check(f"kb stats {cid}", r.status_code in (200,), f"HTTP {r.status_code}")

print("  --- 检索（会真实调用 embedding API，约 1-3 秒）---")
r = c.get("/api/v1/kb/asa/chunks/search", headers=H,
          params={"q": "什么是数据结构", "top_k": 3})
if r.status_code == 404:
    r = c.get("/api/v1/kb/asa/search", headers=H,
              params={"q": "什么是数据结构", "top_k": 3})
if r.status_code == 200:
    data = r.json()
    hits = data.get("results") or data.get("hits") or data.get("chunks") or []
    check("kb search asa", True, f"返回 {len(hits)} 条")
    for h in hits[:2]:
        txt = (h.get("text") or h.get("chunk_text") or "")[:60].replace("\n", " ")
        sc = h.get("score")
        print(f"         score={sc if sc is None else round(float(sc), 4)}  {txt}…")
else:
    check("kb search asa", False, f"HTTP {r.status_code} {r.text[:160]}")

print()
print("=" * 68)
print("4. 5C 专家团（验证 swarm 配置，不触发 LLM）")
print("-" * 68)
r = c.get("/api/v1/swarm/teams", headers=H)
if r.status_code == 200:
    d = r.json()
    teams = d.get("teams") or d
    n = len(teams) if isinstance(teams, list) else "?"
    check("swarm teams", True, f"{n} 个团")
else:
    check("swarm teams", False, f"HTTP {r.status_code}")

r = c.get("/api/v1/swarm/targets", headers=H, params={"course_id": "asa"})
check("swarm targets", r.status_code == 200, f"HTTP {r.status_code}")

print()
print("=" * 68)
print(f"结果: {ok} 通过 / {fail} 失败")
print("=" * 68)
c.close()
sys.exit(0 if fail == 0 else 1)
