"""老师后台 API 端到端测试（真实 HTTP）。

后台界面（AdminView.vue）调用的就是这些接口，因此本测试通过
等价于「老师可视化出题」这条链路是通的。

安全设计：所有破坏性操作都在**学科包副本**上进行，跑完即删，
不会碰 packs/database.yaml 与 packs/discrete-math.yaml。

用法::

    python tests/test_admin_api.py [base_url]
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
TEST_ID = f"zz-admin-{uuid.uuid4().hex[:6]}"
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


async def main() -> int:
    src_yaml = PACKS / f"{SRC}.yaml"
    before = digest(src_yaml)
    print(f"目标: {API}")
    print(f"源学科包: {SRC} @{before} → 测试副本: {TEST_ID}\n")

    async with httpx.AsyncClient(timeout=180.0) as c:
        # ---------------- 0) 认证与鉴权 ----------------
        print("== 0) 认证与鉴权 ==")
        # 复制一个副本用于测试
        r = await c.post(f"{API}/courses/{SRC}/duplicate", params={"new_id": TEST_ID, "new_name": "后台测试副本"}, headers=OWNER_H)
        check("复制学科包", r.status_code == 200 and r.json().get("course_id") == TEST_ID, f"status={r.status_code}")
        if r.status_code != 200:
            print("  无法创建测试副本，终止")
            return 1

        uname = f"teacher_{uuid.uuid4().hex[:8]}"
        r = await c.post(f"{API}/auth/register", json={
            "username": uname, "password": "teach_12345", "name": "测试教师",
        })
        check("注册教师", r.status_code == 200, f"status={r.status_code}")
        # 注册接口不再接受 role（P0-3），教师只能由测试直接改库创建
        from _authx import promote_username
        await promote_username(uname, "teacher")
        r = await c.post(f"{API}/auth/login", json={"username": uname, "password": "teach_12345"})
        check("教师登录", r.status_code == 200, f"status={r.status_code}")
        tok = r.json().get("token")
        H = {"Authorization": f"Bearer {tok}"}
        check("登录返回 teacher 角色", r.json().get("role") == "teacher", f"role={r.json().get('role')}")

        suser = f"stu_{uuid.uuid4().hex[:8]}"
        await c.post(f"{API}/auth/register", json={"username": suser, "password": "stu_12345", "name": "学生"})
        r = await c.post(f"{API}/auth/login", json={"username": suser, "password": "stu_12345"})
        SH = {"Authorization": f"Bearer {r.json().get('token')}"}

        r = await c.get(f"{API}/admin/{TEST_ID}/pack")
        check("无 token 访问后台 → 401", r.status_code == 401, f"status={r.status_code}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=SH)
        check("学生 token 访问后台 → 403", r.status_code == 403, f"status={r.status_code}")

        # ---------------- 1) 读取 ----------------
        print("\n== 1) 读取学科包 ==")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        check("教师读取 pack", r.status_code == 200, f"status={r.status_code}")
        pack = r.json()
        stats0 = pack["stats"]
        check("pack 含 stats", stats0["items"] > 0, f"items={stats0['items']} tasks={stats0['tasks']}")
        task_ids = [t["id"] for lv in pack["levels"] for t in lv["tasks"]]
        check("pack 含关卡任务", len(task_ids) >= 5, f"tasks={task_ids[:6]}")
        dims0 = pack["ability_dims"]
        check("pack 含能力维度", len(dims0) >= 3, f"dims={[d['id'] for d in dims0]}")
        tid0 = task_ids[0]
        stages0 = pack["stages"].get(tid0, [])
        check("任务有阶段", len(stages0) >= 1 and stages0[0]["items"], f"task={tid0} stage0 items={len(stages0[0]['items'])}")
        sample_item = stages0[0]["items"][0]

        # ---------------- 2) 课程信息 ----------------
        print("\n== 2) 课程设置 ==")
        meta = copy.deepcopy(pack["course"])
        meta["description"] = "后台连通性测试"
        meta["name"] = "离散数学（后台测试）"
        r = await c.put(f"{API}/admin/{TEST_ID}/course", headers=H, json=meta)
        check("PUT course 保存成功", r.status_code == 200, f"status={r.status_code} {r.text[:120]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        check("课程描述已落盘", r.json()["course"]["description"] == "后台连通性测试")
        bad = copy.deepcopy(meta)
        bad["id"] = "someone-else"
        r = await c.put(f"{API}/admin/{TEST_ID}/course", headers=H, json=bad)
        check("改 course.id → 422 拒绝", r.status_code == 422, f"status={r.status_code}")

        # ---------------- 3) 关卡与任务 ----------------
        print("\n== 3) 关卡与任务 ==")
        levels = copy.deepcopy(pack["levels"])
        levels[0]["title"] = "初窥门径（改）"
        levels[0]["tasks"][0]["name"] = "任务改名"
        r = await c.put(f"{API}/admin/{TEST_ID}/levels", headers=H, json=levels)
        check("PUT levels 保存成功", r.status_code == 200, f"status={r.status_code} {r.text[:160]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        check("关卡标题已落盘", r.json()["levels"][0]["title"] == "初窥门径（改）")
        check("任务名已落盘", r.json()["levels"][0]["tasks"][0]["name"] == "任务改名")

        # ---------------- 4) 题目编辑 ----------------
        print("\n== 4) 题目编辑 ==")
        # 4a) 合法替换（原题 + 新增一道 choice）
        stages = copy.deepcopy(stages0)
        new_item = {
            "id": f"{tid0}-0-999",
            "type": "choice",
            "title": "后台新增题",
            "payload": {"stem": "测试题干：1+1=？", "options": ["1", "2", "3"], "answer": 1, "explain": "显然"},
        }
        stages[0]["items"].append(new_item)
        r = await c.put(f"{API}/admin/{TEST_ID}/stages/{tid0}", headers=H, json=stages)
        check("PUT stages 合法题目保存成功", r.status_code == 200, f"status={r.status_code} {r.text[:160]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        got_ids = [it["id"] for st in r.json()["stages"][tid0] for it in st["items"]]
        check("新题已落盘", f"{tid0}-0-999" in got_ids)

        # 4b) 非法题目（answer 越界）必须 422，且不落盘
        bad_stages = copy.deepcopy(stages)
        bad_stages[0]["items"].append({
            "id": f"{tid0}-0-998", "type": "choice",
            "payload": {"stem": "非法题", "options": ["a", "b"], "answer": 99},
        })
        r = await c.put(f"{API}/admin/{TEST_ID}/stages/{tid0}", headers=H, json=bad_stages)
        check("非法题目（answer 越界）→ 422", r.status_code == 422, f"status={r.status_code} {r.text[:140]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        got_ids = [it["id"] for st in r.json()["stages"][tid0] for it in st["items"]]
        check("非法题目未落盘", f"{tid0}-0-998" not in got_ids)

        # 4c) 追加题目 / 删除题目
        r = await c.post(
            f"{API}/admin/{TEST_ID}/tasks/{tid0}/items",
            headers=H, params={"stage": 1},
            json={"id": f"{tid0}-1-900", "type": "judge", "title": "追加判断题",
                  "payload": {"stem": "天空是蓝的", "answer": True}},
        )
        check("POST 追加题目", r.status_code == 200, f"status={r.status_code} {r.text[:140]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        got_ids = [it["id"] for st in r.json()["stages"][tid0] for it in st["items"]]
        check("追加的题目已落盘", f"{tid0}-1-900" in got_ids)
        r = await c.delete(f"{API}/admin/{TEST_ID}/items/{tid0}-1-900", headers=H)
        check("DELETE 删除题目", r.status_code == 200, f"status={r.status_code}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        got_ids = [it["id"] for st in r.json()["stages"][tid0] for it in st["items"]]
        check("题目已删除", f"{tid0}-1-900" not in got_ids)

        # 4d) 老师试答预览
        r = await c.post(f"{API}/admin/{TEST_ID}/items/preview", headers=H,
                         json={"type_id": "choice",
                               "payload": {"stem": "1+1=?", "options": ["1", "2"], "answer": 1},
                               "answer": 1})
        check("预览：正确答案得 100", r.status_code == 200 and r.json().get("score") == 100,
              f"status={r.status_code} body={r.text[:110]}")
        r = await c.post(f"{API}/admin/{TEST_ID}/items/preview", headers=H,
                         json={"type_id": "choice",
                               "payload": {"stem": "1+1=?", "options": ["1", "2"], "answer": 1},
                               "answer": 0})
        check("预览：错误答案得 0", r.json().get("score") == 0 and r.json().get("correct") is False)

        # ---------------- 5) 能力维度 / 权重 ----------------
        print("\n== 5) 能力维度与权重 ==")
        dims = copy.deepcopy(dims0)
        dims[0]["name"] = "逻辑推理（改）"
        r = await c.put(f"{API}/admin/{TEST_ID}/ability-dims", headers=H, json=dims)
        check("PUT ability-dims 保存成功", r.status_code == 200, f"status={r.status_code} {r.text[:140]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        check("能力维度名已落盘", r.json()["ability_dims"][0]["name"] == "逻辑推理（改）")

        # 删除一个维度 → 引用必须被同步清理，不能出现悬空引用
        dropped = dims0[-1]["id"]
        kept = [d for d in dims if d["id"] != dropped]
        r = await c.put(f"{API}/admin/{TEST_ID}/ability-dims", headers=H, json=kept)
        check("删除维度后仍能保存（引用被清理）", r.status_code == 200, f"status={r.status_code} {r.text[:160]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        pk2 = r.json()
        dangling = [t for t, w in pk2["task_ability"].items() if dropped in w]
        dangling += [o["id"] for o in pk2["outcomes"] if dropped in (o.get("requirements") or {})]
        check("无悬空维度引用", not dangling, f"dangling={dangling[:5]}")
        check("被删维度已移除", dropped not in [d["id"] for d in pk2["ability_dims"]])

        # 未归一化权重 → 后端自动归一化
        dim_ids = [d["id"] for d in pk2["ability_dims"]]
        raw = {pk2["levels"][0]["tasks"][0]["id"]: {dim_ids[0]: 3.0, dim_ids[1]: 7.0}}
        r = await c.put(f"{API}/admin/{TEST_ID}/task-ability", headers=H, json=raw)
        check("PUT task-ability 保存成功", r.status_code == 200, f"status={r.status_code} {r.text[:140]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        w = r.json()["task_ability"][list(raw)[0]]
        check("权重被自动归一化到 1", abs(sum(w.values()) - 1.0) < 1e-6, f"sum={sum(w.values())} w={w}")

        # ---------------- 6) 5C 目标审核 ----------------
        print("\n== 6) 5C 目标审核 ==")
        # 注意：用刚 GET 到的最新状态（pk2），不要用步骤 1 的旧快照 —— 上面的维度删除
        # 已经把引用清干净了，用旧快照会带着已被删除的维度引用，必然 422。
        outcomes = copy.deepcopy(pk2["outcomes"])
        n_before = len(outcomes)
        keep = outcomes[:3]
        keep[0]["meta"] = "审核通过"
        r = await c.put(f"{API}/admin/{TEST_ID}/outcomes", headers=H, json=keep)
        check("PUT outcomes 保存成功", r.status_code == 200, f"status={r.status_code} {r.text[:140]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        check("5C 条目数已落盘", len(r.json()["outcomes"]) == len(keep), f"n={len(r.json()['outcomes'])}")

        # 回归：引用未定义维度的 5C 条目必须 422，且**不能污染缓存**（GET 数量不变）
        bogus = copy.deepcopy(outcomes)
        bogus[0]["requirements"] = {"__not_a_dim__": 10}
        r = await c.put(f"{API}/admin/{TEST_ID}/outcomes", headers=H, json=bogus)
        check("引用未定义维度的 5C → 422", r.status_code == 422, f"status={r.status_code} {r.text[:120]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        check("422 未污染缓存（条目数不变）", len(r.json()["outcomes"]) == len(keep), f"n={len(r.json()['outcomes'])}")

        cats = copy.deepcopy(pk2["categories"])
        cats["course"]["label"] = "课程（改）"
        r = await c.put(f"{API}/admin/{TEST_ID}/categories", headers=H, json=cats)
        check("PUT categories 保存成功", r.status_code == 200, f"status={r.status_code} {r.text[:120]}")
        r = await c.get(f"{API}/admin/{TEST_ID}/pack", headers=H)
        check("分类标签已落盘", r.json()["categories"]["course"]["label"] == "课程（改）")
        check("源 5C 条目数记录", n_before == 44 or n_before > 0, f"n_before={n_before}")

        # ---------------- 7) 学情总览 ----------------
        print("\n== 7) 学情总览 ==")
        r = await c.get(f"{API}/admin/{TEST_ID}/gradebook", headers=H)
        ok = r.status_code == 200 and "students" in r.json()
        check("GET gradebook 可用（DB 缺失也返回结构）", ok,
              f"status={r.status_code} available={r.json().get('available') if ok else '-'}")

        # ---------------- 8) 导出 / 校验 ----------------
        print("\n== 8) 导出与校验 ==")
        r = await c.get(f"{API}/courses/{TEST_ID}/export")
        check("导出 YAML", r.status_code == 200 and "pack_version" in r.text, f"status={r.status_code}")
        r = await c.post(f"{API}/courses/{TEST_ID}/validate", json=pack)
        check("validate 接口返回结构", r.status_code == 200 and "problems" in r.json(), f"status={r.status_code}")

        # ---------------- 9) 清理 ----------------
        print("\n== 9) 清理 ==")
        r = await c.delete(f"{API}/courses/{TEST_ID}")
        check("删除测试副本", r.status_code == 200, f"status={r.status_code}")

    after = digest(src_yaml)
    check("源学科包 database/discrete-math 未被改动", before == after, f"{before} -> {after}")
    leftover = PACKS / f"{TEST_ID}.yaml"
    check("测试副本已清理", not leftover.is_file())
    # save() 每次落盘都会留一份 .bak，跑很多次会越积越多 —— 连同残渣一起清掉
    for junk in PACKS.glob(f"{TEST_ID}.yaml.bak"):
        junk.unlink(missing_ok=True)
    check("测试副本备份残渣已清理", not list(PACKS.glob(f"{TEST_ID}*")))

    print(f"\n===== 通过 {PASSES} 项，失败 {len(FAILS)} 项 =====")
    if FAILS:
        print("失败项：")
        for f in FAILS:
            print(f"  - {f}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
