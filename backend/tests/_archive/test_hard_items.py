"""难点题排行（教学闭环入口）：聚合口径、排序、知识点、权限。

交接文档 §8-7：学情总览原来只是只读列表，要能"错得最多的题 → 一键生成同知识点变式题"。
这条路的前提是**难点题排行算得对**：谁是"最后仍没做对"、按什么排、知识点带没带上。

用法: python tests/test_hard_items.py [http://127.0.0.1:8000]
一律在 zz-* 副本上做；**无论中途怎么退出都会删副本**（失败也删），并断言源学科包 sha256 未变。
"""
from __future__ import annotations

import asyncio
import hashlib
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List

import httpx


from _authx import OWNER_H
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
API = f"{BASE}/api/v1"
SRC = "discrete-math"
TEST_ID = f"zz-hard-{uuid.uuid4().hex[:6]}"
PACKS = Path(__file__).resolve().parents[2] / "packs"

FAILS: List[str] = []
PASSES = 0


def check(name: str, cond: bool, extra: str = "") -> bool:
    global PASSES
    if cond:
        PASSES += 1
        print(f"  [PASS] {name} {extra}".rstrip())
    else:
        FAILS.append(name)
        print(f"  [FAIL] {name} {extra}".rstrip())
    return cond


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16] if p.is_file() else "(missing)"


async def run(c) -> None:
    r = await c.post(f"{API}/courses/{SRC}/duplicate",
                     params={"new_id": TEST_ID, "new_name": "难点题测试副本"},
                     headers=OWNER_H)
    check("复制学科包成功", r.status_code == 200, f"status={r.status_code}")
    if r.status_code != 200:
        return

    uname = f"hteach_{uuid.uuid4().hex[:8]}"
    await c.post(f"{API}/auth/register", json={
        "username": uname, "password": "teach_12345", "name": "难点教师"})
    # 注册接口不再接受 role（P0-3），教师只能由测试直接改库创建
    from _authx import promote_username
    await promote_username(uname, "teacher")
    r = await c.post(f"{API}/auth/login", json={"username": uname, "password": "teach_12345"})
    H = {"Authorization": f"Bearer {r.json().get('token')}"}

    async def student(tag: str) -> Dict[str, str]:
        u = f"hstu{tag}_{uuid.uuid4().hex[:6]}"
        await c.post(f"{API}/auth/register", json={
            "username": u, "password": "stu_12345", "name": f"学生{tag}"})
        r2 = await c.post(f"{API}/auth/login", json={"username": u, "password": "stu_12345"})
        return {"Authorization": f"Bearer {r2.json().get('token')}"}

    S1 = await student("A")
    S2 = await student("B")

    # ---------------- 1) 造数据：一道题两人答错、一道题两人答对 ----------------
    print("== 1) 造作答记录：hard 题 2 人答错，easy 题 2 人答对 ==")
    pack = (await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)).json()
    cands: List[Dict[str, Any]] = []
    for tid, sts in (pack.get("stages") or {}).items():
        for st in sts:
            for it in st.get("items", []):
                if it["type"] == "choice" and "answer" in (it.get("payload") or {}):
                    cands.append({**it, "task_id": tid, "stage": st["stage"]})
    check("副本里有至少 2 道单选题可用于造数据", len(cands) >= 2,
          f"cands={[(x['task_id'], x['stage'], x['id']) for x in cands[:4]]}")
    if len(cands) < 2:
        return
    hard, easy = cands[0], cands[1]
    hard_id, easy_id, task_id = hard["id"], easy["id"], hard["task_id"]

    def wrong_answer(it: Dict[str, Any]) -> Any:
        n = len(it["payload"].get("options") or [])
        return (int(it["payload"]["answer"]) + 1) % max(2, n)

    ok_submit = True
    for sh in (S1, S2):
        # 两道题常常不在同一个阶段（一个阶段一般只有一道单选），分两次提交：一错一对
        for it, ans in ((hard, wrong_answer(hard)), (easy, easy["payload"]["answer"])):
            r = await c.post(
                f"{API}/submit/{TEST_ID}/{it['task_id']}/stage/{it['stage']}",
                headers=sh,
                json={"answers": {it["id"]: ans}},
            )
            ok_submit = ok_submit and r.status_code == 200
    check("两名学生的作答都提交成功（一错一对）", ok_submit, "")

    # ---------------- 2) 难点题排行 ----------------
    print("\n== 2) 老师看难点题排行 ==")
    r = await c.get(f"{API}/admin/{TEST_ID}/hard-items", headers=H)
    check("接口可用", r.status_code == 200 and r.json().get("available") is True, f"status={r.status_code}")
    items = r.json().get("items") or []
    check("排行里同时有这两道题（答对的也在，只是错的人为 0）",
          {i["item_id"] for i in items} >= {hard_id, easy_id}, f"ids={[i['item_id'] for i in items]}")
    top = items[0]
    check("错得最多的排第一", top["item_id"] == hard_id, f"top={top['item_id']}")
    check("错人数/作答数算对（2 人全错）", top["wrong"] == 2 and top["attempts"] == 2,
          f"wrong={top['wrong']} attempts={top['attempts']}")
    check("错误率与均分也给出来了", top["wrong_rate"] == 1.0 and top["avg_score"] == 0.0,
          f"rate={top['wrong_rate']} avg={top['avg_score']}")
    check("带上了知识点（出变式题要用）", len(top["node_names"]) > 0, f"nodes={top['node_names']}")
    check("带上了所属任务与题型", top["task_id"] == task_id and top["type"] == "choice",
          f"task={top['task_id']} type={top['type']}")
    easy_row = next(i for i in items if i["item_id"] == easy_id)
    check("答对的题 wrong=0、均分 100", easy_row["wrong"] == 0 and easy_row["avg_score"] == 100.0,
          f"wrong={easy_row['wrong']} avg={easy_row['avg_score']}")

    # ---------------- 3) 参数与权限 ----------------
    print("\n== 3) 参数与权限 ==")
    r = await c.get(f"{API}/admin/{TEST_ID}/hard-items", headers=H, params={"limit": 1})
    check("limit=1 只返回 1 条", len(r.json().get("items") or []) == 1,
          f"n={len(r.json().get('items') or [])}")
    r = await c.get(f"{API}/admin/{TEST_ID}/hard-items", headers=H, params={"min_attempts": 3})
    check("min_attempts=3 时样本太少的题都不出现", all(i["attempts"] >= 3 for i in (r.json().get("items") or [])),
          f"n={len(r.json().get('items') or [])}")
    r = await c.get(f"{API}/admin/{TEST_ID}/hard-items", headers=S1)
    check("学生拿不到难点题排行（后台接口）", r.status_code in (401, 403), f"status={r.status_code}")
    r = await c.get(f"{API}/admin/{TEST_ID}/hard-items")
    check("未登录也拿不到", r.status_code in (401, 403), f"status={r.status_code}")


async def main() -> int:
    src_yaml = PACKS / f"{SRC}.yaml"
    before = digest(src_yaml)
    print(f"目标: {API}")
    print(f"源学科包: {SRC} @{before} → 测试副本: {TEST_ID}\n")

    async with httpx.AsyncClient(timeout=180.0) as c:
        # 无论中途怎么退出（包括 check 失败直接 return），副本都要删掉 ——
        # 否则失败一次就在 packs/ 里留一个 zz-*，"有没有残留"的断言自己先红。
        try:
            await run(c)
        finally:
            try:
                await c.delete(f"{API}/courses/{TEST_ID}")
            except Exception as exc:  # noqa: BLE001
                print(f"  [WARN] 清理副本失败：{exc}")

    after = digest(src_yaml)
    check("源学科包未被改动（sha256 一致）", before == after, f"{before} -> {after}")
    check("没有残留 zz-*", not list(PACKS.glob(f"{TEST_ID}*")))

    print(f"\n===== 通过 {PASSES} 项，失败 {len(FAILS)} 项 =====")
    if FAILS:
        print("失败项：" + " / ".join(FAILS))
        return 1
    print("✅ 难点题排行全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
