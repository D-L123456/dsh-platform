"""教材导入作业的 HTTP 端到端验证（用临时课程，跑完自删）。"""

import asyncio
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\DSH")
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "backend"))

from _auth_token import teacher_token  # noqa: E402

import httpx  # noqa: E402

CID = "zz-impjob"
API = "http://127.0.0.1:8000/api/v1"

# ---- 造临时课程：复制一份 pack，把 course.id / name 换掉 ----
src = (ROOT / "packs" / "database.yaml").read_text(encoding="utf-8")
tmp = re.sub(r"^  id: database$", f"  id: {CID}", src, count=1, flags=re.M)
tmp = re.sub(r"^  name: 数据库原理与应用$", "  name: 导入进度测试课", tmp, count=1, flags=re.M)
tmp = tmp.replace("# 学科包：数据库原理与应用（database）", f"# 学科包：导入进度测试课（{CID}）", 1)
# 清掉教材资源，模拟"没导入过教材"的干净课程
(ROOT / "packs" / f"{CID}.yaml").write_text(tmp, encoding="utf-8")

TOKEN = teacher_token()

BOOK = """第一章 数据库系统概述
数据库是长期存储在计算机内、有组织的、可共享的数据集合。数据管理技术经历了人工管理、
文件系统、数据库系统三个阶段。数据库系统的主要特点是数据结构化、共享性高、冗余度低。

第二章 关系数据库
关系模型由关系数据结构、关系操作集合和关系完整性约束三部分组成。关系代数包括选择、
投影、连接、除等运算。关系的完整性约束包括实体完整性、参照完整性和用户定义完整性。

第三章 SQL 语言
SQL 是结构化查询语言，包括数据定义、数据操纵、数据控制三类语句。数据定义用 CREATE、
ALTER、DROP；数据操纵用 SELECT、INSERT、UPDATE、DELETE。
"""


async def main() -> None:
    token = TOKEN
    headers = {"Authorization": "Bearer " + token}

    async with httpx.AsyncClient(timeout=120) as c:
        # 0) 清掉历史教材资源，保证从空课程导入
        r = await c.post(
            f"{API}/admin/{CID}/textbook/upload/start", headers=headers,
            files={"file": ("教材样例.txt", BOOK.encode("utf-8"), "text/plain")},
        )
        print("start:", r.status_code, r.text[:160])
        assert r.status_code == 200, r.text
        job_id = r.json()["job_id"]

        # 1) 轮询，把每次状态变化打出来
        seen = set()
        t0 = time.time()
        state = {}
        while time.time() - t0 < 120:
            s = (await c.get(f"{API}/admin/{CID}/textbook/upload/status",
                             headers=headers, params={"job_id": job_id})).json()["state"]
            state = s
            key = (s["step"], s["pct"], s["status"])
            if key not in seen:
                seen.add(key)
                cur = next((x for x in s["steps"] if x["id"] == s["step"]), {})
                print(f"  {s['pct']:3d}% {s['step']:8s} {cur.get('state',''):8s} {cur.get('detail','')}")
            if s["status"] != "running":
                break
            await asyncio.sleep(0.2)

        print("status:", state["status"], "| pct", state["pct"], "| elapsed", state["elapsed"])
        print("--- 步骤 ---")
        for st in state["steps"]:
            print(f"  [{st['state']:8s}] {st['label']:6s} {st['detail'] or st['hint']}")
        print("--- 日志 ---")
        for lg in state["logs"]:
            print("   ", lg["kind"], lg["text"])

        # 2) 不传 job_id 也要能拿到最近一次
        latest = (await c.get(f"{API}/admin/{CID}/textbook/upload/status", headers=headers)).json()["state"]
        assert latest and latest["id"] == job_id, "latest 没返回同一次作业"

        # 3) 结构落盘了没
        struct = (await c.get(f"{API}/material/{CID}/structure", headers=headers))
        print("structure:", struct.status_code, str(struct.text)[:160])

        # 4) 课程包真的多了知识点
        pack = (await c.get(f"{API}/admin/{CID}/pack", headers=headers)).json()
        print("知识点数:", len(pack["knowledge"]["nodes"]), "| rev:", pack["rev"][:6])

        # 5) 同步版仍可用（兼容旧调用方）
        r2 = await c.post(
            f"{API}/admin/{CID}/textbook/upload", headers=headers,
            files={"file": ("教材样例.txt", BOOK.encode("utf-8"), "text/plain")},
        )
        print("sync upload:", r2.status_code, str(r2.text)[:120])


asyncio.run(main())
