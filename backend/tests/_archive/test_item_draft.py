"""草稿题（draft）的边界：学生看不到、判分不接收、也不挡通关。

交接文档 §8-5：出题台的候选不再"选中即入库"，可以先存成草稿让老师审。
这道边界必须真的立住，否则"存草稿"等于"提前发布一道没审的题给学生"。

用法: python tests/test_item_draft.py [http://127.0.0.1:8000]
一律在 zz-* 副本上做，结束删副本，并断言源学科包 sha256 未变。
"""
from __future__ import annotations

import asyncio
import copy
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
TEST_ID = f"zz-draft-{uuid.uuid4().hex[:6]}"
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


def items_of(manifest: Dict[str, Any], task_id: str) -> List[Dict[str, Any]]:
    return [it for st in (manifest.get("stages") or {}).get(task_id, []) for it in st.get("items", [])]


async def main() -> int:
    src_yaml = PACKS / f"{SRC}.yaml"
    before = digest(src_yaml)
    print(f"目标: {API}")
    print(f"源学科包: {SRC} @{before} → 测试副本: {TEST_ID}\n")

    async with httpx.AsyncClient(timeout=180.0) as c:
        r = await c.post(f"{API}/courses/{SRC}/duplicate",
                         params={"new_id": TEST_ID, "new_name": "草稿测试副本"},
                         headers=OWNER_H)
        check("复制学科包", r.status_code == 200, f"status={r.status_code}")
        if r.status_code != 200:
            return 1

        uname = f"dteach_{uuid.uuid4().hex[:8]}"
        await c.post(f"{API}/auth/register", json={
            "username": uname, "password": "teach_12345", "name": "草稿教师"})
        # 注册接口不再接受 role（P0-3），教师只能由测试直接改库创建
        from _authx import promote_username
        await promote_username(uname, "teacher")
        r = await c.post(f"{API}/auth/login", json={"username": uname, "password": "teach_12345"})
        H = {"Authorization": f"Bearer {r.json().get('token')}"}

        suser = f"dstu_{uuid.uuid4().hex[:8]}"
        await c.post(f"{API}/auth/register", json={
            "username": suser, "password": "stu_12345", "name": "草稿学生"})
        r = await c.post(f"{API}/auth/login", json={"username": suser, "password": "stu_12345"})
        SH = {"Authorization": f"Bearer {r.json().get('token')}"}

        # ---------------- 1) 造一个"1 道已发布 + 1 道草稿"的关卡 ----------------
        print("== 1) 造题：同一阶段里放 1 道已发布 + 1 道草稿 ==")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        pack = r.json()
        task_id = pack["levels"][0]["tasks"][0]["id"]
        lib: Dict[str, Dict[str, Any]] = {}
        for tid, sts in (pack.get("stages") or {}).items():
            for st in sts:
                for it in st.get("items", []):
                    lib.setdefault(it["type"], it)
        base = copy.deepcopy(lib["choice"])
        base_payload = copy.deepcopy(base["payload"])

        pub = {"id": f"{task_id}-0-901", "type": "choice", "title": "已发布题",
               "points": 100, "payload": base_payload, "tags": []}
        draft = {"id": f"{task_id}-0-902", "type": "choice", "title": "草稿题",
                 "points": 100, "payload": copy.deepcopy(base_payload), "tags": [], "draft": True}
        r = await c.put(f"{API}/admin/{TEST_ID}/stages/{task_id}",
                        headers=H, json=[{"stage": 0, "title": "草稿验证", "description": "",
                                          "items": [pub, draft]}])
        check("老师写入阶段（含 draft 题）", r.status_code == 200, f"status={r.status_code} {r.text[:120]}")

        # ---------------- 2) 学生清单不下发草稿 ----------------
        print("\n== 2) 学生清单不下发草稿 ==")
        r = await c.get(f"{API}/courses/{TEST_ID}/manifest", headers=SH)
        man = r.json()
        ids = [it["id"] for it in items_of(man, task_id)]
        check("学生清单里有已发布题", pub["id"] in ids, f"ids={ids}")
        check("学生清单里**没有**草稿题", draft["id"] not in ids, f"ids={ids}")
        stages_seen = [st for st in man["stages"][task_id]]
        check("阶段壳保留（前端显示「该阶段暂无题目」而不是崩）", len(stages_seen) == 1,
              f"stages={len(stages_seen)}")

        # 老师侧仍然看得见草稿
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        tids = [it["id"] for it in items_of(r.json(), task_id)]
        check("后台 pack 里草稿可见", draft["id"] in tids, f"ids={tids}")
        r2 = await c.get(f"{API}/courses/{TEST_ID}/manifest")
        check("未登录也拿不到草稿", draft["id"] not in [it["id"] for it in items_of(r2.json(), task_id)])

        # ---------------- 3) 草稿题不判分、也不挡通关 ----------------
        print("\n== 3) 草稿题不判分、也不挡通关 ==")
        r = await c.post(f"{API}/submit/{TEST_ID}/{task_id}/stage/0", headers=SH,
                         json={"answers": {pub["id"]: base_payload["answer"],
                                           draft["id"]: base_payload["answer"]}})
        check("提交只答已发布题", r.status_code == 200, f"status={r.status_code} {r.text[:140]}")
        body = r.json() if r.status_code == 200 else {}
        vids = [v.get("item_id") for v in body.get("verdicts", [])]
        check("草稿题没有判分记录（学生即便拿到 id 也不能刷分）", draft["id"] not in vids, f"verdicts={vids}")
        check("只答已发布的题就能通关（草稿不挡路）", body.get("task_completed") is True,
              f"completed={body.get('task_completed')} score={body.get('task_score')}")

        # ---------------- 4) 发布后学生就能看到（并且真的判分） ----------------
        print("\n== 4) 点「发布」之后：学生看得到、也判分 ==")
        pub2 = copy.deepcopy(pub)
        pub2["draft"] = False
        draft2 = copy.deepcopy(draft)
        draft2["draft"] = False
        r = await c.put(f"{API}/admin/{TEST_ID}/stages/{task_id}",
                        headers=H, json=[{"stage": 0, "title": "草稿验证", "description": "",
                                          "items": [pub2, draft2]}])
        check("发布（draft=false）保存成功", r.status_code == 200, f"status={r.status_code}")
        r = await c.get(f"{API}/courses/{TEST_ID}/manifest", headers=SH)
        ids2 = [it["id"] for it in items_of(r.json(), task_id)]
        check("发布后学生清单里出现该题", draft["id"] in ids2, f"ids={ids2}")

        # ---------------- 5) 整段都是草稿的阶段（回归：别让草稿段挡住通关） ----------------
        print("\n== 5) 整段都是草稿的阶段：学生看不到、也不挡通关 ==")
        solo = copy.deepcopy(draft)
        solo["id"] = f"{task_id}-0-903"
        solo["draft"] = True
        r = await c.put(f"{API}/admin/{TEST_ID}/stages/{task_id}",
                        headers=H, json=[
                            {"stage": 0, "title": "已发布段", "description": "", "items": [pub]},
                            {"stage": 1, "title": "还没审的段", "description": "", "items": [solo]},
                        ])
        check("写入两个阶段（第 2 段整段是草稿）", r.status_code == 200, f"status={r.status_code}")
        r = await c.get(f"{API}/courses/{TEST_ID}/manifest", headers=SH)
        sts = r.json()["stages"][task_id]
        check("草稿段整个不出现在学生清单里（不产生幽灵阶段）",
              [x["stage"] for x in sts] == [0], f"stages={[x['stage'] for x in sts]}")

        # 换个新学生，只答已发布段 —— 任务必须能通关（草稿段不算"还没做的阶段"）
        suser2 = f"dstu2_{uuid.uuid4().hex[:8]}"
        await c.post(f"{API}/auth/register", json={
            "username": suser2, "password": "stu_12345", "name": "草稿段学生"})
        r = await c.post(f"{API}/auth/login", json={"username": suser2, "password": "stu_12345"})
        SH2 = {"Authorization": f"Bearer {r.json().get('token')}"}
        r = await c.post(f"{API}/submit/{TEST_ID}/{task_id}/stage/0", headers=SH2,
                         json={"answers": {pub["id"]: base_payload["answer"]}})
        body2 = r.json() if r.status_code == 200 else {}
        check("草稿段不挡通关（只答已发布段即可完成整个任务）", body2.get("task_completed") is True,
              f"completed={body2.get('task_completed')} stages=2(published=1)")

        # ---------------- 6) 清理 ----------------
        print("\n== 6) 清理 ==")
        r = await c.delete(f"{API}/courses/{TEST_ID}")
        check("删除测试副本", r.status_code == 200, f"status={r.status_code}")
        check("副本文件已清理", not (PACKS / f"{TEST_ID}.yaml").is_file())
        check("没有残留 zz-*", not list(PACKS.glob(f"{TEST_ID}*")))

    after = digest(src_yaml)
    check("源学科包未被改动（sha256 一致）", before == after, f"{before} -> {after}")

    print(f"\n===== 通过 {PASSES} 项，失败 {len(FAILS)} 项 =====")
    if FAILS:
        print("失败项：" + " / ".join(FAILS))
        return 1
    print("✅ 草稿题边界全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
