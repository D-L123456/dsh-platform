"""开发环境体检：定位「前端登录 404 / 连不上后端」这类问题。

用法：
    D:\\python\\python.exe tools/dev_doctor.py
    D:\\python\\python.exe tools/dev_doctor.py --kill 8000   # 清掉 8000 上的全部实例

设计原则：只诊断、不乱动。--kill 必须显式给端口才会杀进程。

为什么需要它：vite 默认把 /api 代理到 localhost:8000，而 8000 上可能残留
旧 uvicorn 实例（代码是旧的、没有新路由）。此时前端所有接口都 404，
但报错看起来像「前端写错了」，很容易查错方向。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List

import psutil

BACKEND_PORT = 8000
FRONTEND_PORT = 5174

# 绕过系统代理：本机请求绝不能走代理，否则会得到 502/超时等假故障
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# ---------------------------------------------------------------- 端口与进程
def listeners(port: int) -> List[Dict[str, Any]]:
    """列出端口上所有监听进程（同一端口可能有多个实例，这正是 404 的根因）。"""
    out: List[Dict[str, Any]] = []
    try:
        conns = psutil.net_connections(kind="inet")
    except psutil.AccessDenied:
        return out
    for c in conns:
        if c.status != psutil.CONN_LISTEN or not c.laddr:
            continue
        if c.laddr.port != port or not c.pid:
            continue
        try:
            p = psutil.Process(c.pid)
            out.append({
                "pid": c.pid,
                "addr": f"{c.laddr.ip}:{c.laddr.port}",
                "cmd": " ".join(p.cmdline())[:110],
                "age_min": round((time.time() - p.create_time()) / 60, 1),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return out


# --------------------------------------------------------------------- HTTP
def http(method: str, url: str, body: Dict[str, Any] | None = None, timeout: float = 6.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with _OPENER.open(req, timeout=timeout) as r:
            return r.status, r.read(400).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(400).decode("utf-8", "replace")
    except Exception as e:  # 连接被拒 / 超时 / DNS
        return 0, f"{type(e).__name__}: {e}"


def login_probe(base: str):
    """登录接口探针。用一个不存在的账号：能返回 200 + error 说明路由存在。"""
    return http("POST", base + "/api/v1/auth/login",
                {"username": "__doctor_probe__", "password": "x"})


# --------------------------------------------------------------------- 主流程
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kill", type=int, metavar="PORT",
                    help="杀掉该端口上所有监听进程（会二次确认）")
    ap.add_argument("--yes", action="store_true", help="配合 --kill，跳过确认")
    args = ap.parse_args()

    if args.kill:
        rows = listeners(args.kill)
        if not rows:
            print(f"端口 {args.kill} 上没有监听进程，无需处理。")
            return 0
        print(f"将结束端口 {args.kill} 上的 {len(rows)} 个进程：")
        for r in rows:
            print(f"  PID {r['pid']:>6}  已运行 {r['age_min']:>6} 分钟  {r['cmd']}")
        if not args.yes:
            ans = input("确认结束？(y/N) ").strip().lower()
            if ans != "y":
                print("已取消。")
                return 1
        for r in rows:
            try:
                psutil.Process(r["pid"]).terminate()
                print(f"  已结束 PID {r['pid']}")
            except Exception as e:  # noqa: BLE001
                print(f"  结束 PID {r['pid']} 失败: {e}")
        time.sleep(2)
        print("完成，可用 start.bat 或手动命令重新启动。")
        return 0

    print("=" * 62)
    print(" 开发环境体检")
    print("=" * 62)

    problems: List[str] = []
    advice: List[str] = []

    # --- 1. PostgreSQL ---
    print("\n[1] 数据库")
    try:
        import asyncio

        import asyncpg

        async def _ping():
            conn = await asyncpg.connect(
                "postgresql://postgres:postgres@localhost:5432/opengauss_training",
                timeout=5,
            )
            v = await conn.fetchval("select version()")
            await conn.close()
            return v

        ver = asyncio.run(_ping())
        print(f"    OK  PostgreSQL 可连接：{ver.split(',')[0]}")
    except Exception as e:  # noqa: BLE001
        print(f"    FAIL 数据库连不上：{type(e).__name__}: {str(e)[:120]}")
        problems.append("PostgreSQL 未启动或库名/密码不对")
        advice.append("先启动 PostgreSQL 服务，确认库 opengauss_training 存在")

    # --- 2. 后端端口上的实例数 ---
    print(f"\n[2] 后端端口 {BACKEND_PORT}")
    be = listeners(BACKEND_PORT)
    if not be:
        print("    FAIL 没有进程在监听")
        problems.append("后端未启动")
        advice.append(r"启动后端：cd backend && D:\python\python.exe run_server.py")
    else:
        for r in be:
            print(f"    PID {r['pid']:>6}  运行 {r['age_min']:>6} 分钟  {r['addr']}")
            print(f"           {r['cmd']}")
        if len(be) > 1:
            print(f"    WARN 该端口有 {len(be)} 个实例！前端连到哪个是随机的")
            problems.append(f"8000 上有 {len(be)} 个后端实例在抢端口")
            advice.append(f"清理并重启：python tools/dev_doctor.py --kill {BACKEND_PORT}")
        else:
            print("    OK  只有一个实例")

    # --- 3. 后端是否是新代码 ---
    print("\n[3] 后端接口")
    st, body = http("GET", f"http://127.0.0.1:{BACKEND_PORT}/docs")
    print(f"    /docs -> {st}")
    if st != 200:
        problems.append("/docs 打不开，后端可能没起完或已崩")
        advice.append(f"看后端窗口的报错；必要时 --kill {BACKEND_PORT} 后重启")

    base_be = f"http://127.0.0.1:{BACKEND_PORT}"
    st, body = login_probe(base_be)
    if st == 404:
        print("    /api/v1/auth/login -> 404  ← 这是「旧代码实例」的典型症状")
        problems.append("后端实例里没有登录路由（代码是旧的）")
        advice.append(f"结束该实例并用当前代码重启：python tools/dev_doctor.py --kill {BACKEND_PORT}")
    elif st == 200:
        print("    /api/v1/auth/login -> 200（路由存在）")
    elif st == 0:
        print(f"    /api/v1/auth/login -> 连接失败：{body[:90]}")
        problems.append("后端端口通但接口连不上")
    else:
        print(f"    /api/v1/auth/login -> {st}  {body[:90]}")

    # --- 4. 前端 ---
    print(f"\n[4] 前端端口 {FRONTEND_PORT}")
    fe = listeners(FRONTEND_PORT)
    if not fe:
        print("    FAIL 没有进程在监听")
        problems.append("前端未启动")
        advice.append(r"启动前端：cd frontend && npm run dev")
    else:
        for r in fe:
            print(f"    PID {r['pid']:>6}  运行 {r['age_min']:>6} 分钟  {r['addr']}")
        addrs = {r["addr"] for r in fe}
        if not any("::" in a or "0.0.0.0" in a or "127.0.0.1" in a for a in addrs):
            print("    WARN 只监听 IPv6 回环，127.0.0.1 可能连不上")

    # --- 5. 前端代理链路（最关键的一步）---
    print("\n[5] 前端 -> 后端 代理链路")
    st, body = http("GET", f"http://localhost:{FRONTEND_PORT}/")
    print(f"    首页 -> {st}")
    st2, body2 = login_probe(f"http://localhost:{FRONTEND_PORT}")
    if st2 == 200:
        print("    经代理登录 -> 200（链路正常）")
    elif st2 == 404:
        print("    经代理登录 -> 404  ← 代理打到了没有该路由的后端")
        problems.append("前端代理目标指向了一个旧后端实例")
        advice.append(f"确认只有 1 个后端：python tools/dev_doctor.py --kill {BACKEND_PORT} 后重启")
    elif st2 == 0:
        print(f"    经代理登录 -> 连接失败：{body2[:90]}")
    else:
        print(f"    经代理登录 -> {st2}  {body2[:90]}")

    # --- 结论 ---
    print("\n" + "=" * 62)
    if not problems:
        print(" 结论：一切正常，可以打开 http://localhost:5174")
        return 0

    print(" 结论：发现问题")
    for i, p in enumerate(problems, 1):
        print(f"   {i}. {p}")
    print("\n 建议按顺序处理：")
    for i, a in enumerate(dict.fromkeys(advice), 1):
        print(f"   {i}) {a}")
    print("\n 常见因果：8000 上残留旧实例 -> 前端代理打到旧实例 -> 所有接口 404")
    print("          症状看起来像前端 bug，实际是后端进程装错了。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
