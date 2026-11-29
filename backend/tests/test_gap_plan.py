"""5C 缺口 → 学习路径：只验证「补哪几关」的算法，不依赖数据库与 HTTP。

核心不变量（这一层最容易写歪的地方）：
  * 估算口径必须与真实计分同源 —— compute_abilities(extra_perfect=steps) 必须等于
    "真的把那几关做到满分"之后的 compute_abilities(...)，不允许两套权重算法；
  * 说得出 reachable 就必须真的达标；
  * 清单里不能出现已经通关的任务，依赖提示也不能指向学生做不到的章节节点；
  * 贪心每轮必须挑"对缺口贡献最大"的那一关（同贡献时优先前置已满足、再优先靠前的关卡）。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import learning as engine  # noqa: E402
from app.services.packs import get_store  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILS.append(name)


def perfect(tids):
    return {t: 100.0 for t in tids}


def required_dims(outcome):
    return {d: int(t) for d, t in outcome.requirements.items() if t is not None}


def main() -> int:
    store = get_store()
    for course in ("database", "discrete-math"):
        pack = store.load(course)
        order = engine._task_order(pack)
        all_tasks = set(order)
        by_id = {o.id: o for o in pack.outcomes}
        print(f"===== {course}：{len(pack.outcomes)} 个 5C 目标 / {len(pack.ability_dims)} 个能力维度 =====")

        # ---------- 场景 1：全新学生 ----------
        abilities0 = engine.compute_abilities(pack, {})
        ranked = engine.rank_outcomes(pack, abilities0, task_scores={})
        unmet = [x for x in ranked if not x["unlocked"]]
        check(f"{course}: 未解锁的目标都给出了补课清单",
              bool(unmet) and all(x["plan"] for x in unmet), f"unmet={len(unmet)}")
        check(f"{course}: 已解锁的目标不带清单（省带宽）",
              all(x["plan"] is None for x in ranked if x["unlocked"]))

        reachable = [x for x in unmet if x["plan"]["reachable"]]
        check(f"{course}: 至少有目标靠补关能达标", len(reachable) > 0,
              f"reachable={len(reachable)}/{len(unmet)}")

        for x in unmet:
            plan = x["plan"]
            ids = [s["task_id"] for s in plan["steps"]]
            req = required_dims(by_id[x["id"]])
            check(f"{course}/{x['id']}: 清单里的任务都存在", all(t in all_tasks for t in ids), f"ids={ids}")
            check(f"{course}/{x['id']}: 清单不超过步数上限", len(ids) <= 6)
            real = engine.compute_abilities(pack, perfect(ids))
            check(f"{course}/{x['id']}: 估算口径 == 真的做满分", real == plan["projected"],
                  f"est={plan['projected']} real={real}" if real != plan["projected"] else "")
            if plan["reachable"]:
                ok = all(plan["projected"].get(d, 0) >= v for d, v in req.items())
                check(f"{course}/{x['id']}: reachable 就必须真达标", ok,
                      f"projected={plan['projected']} need={req}")
                check(f"{course}/{x['id']}: 达标后 unmet_after 为空", plan["unmet_after"] == [])
            for s in plan["steps"]:
                check(f"{course}/{x['id']}: {s['task_id']} 依赖提示合法",
                      all(p in all_tasks and p != s["task_id"] for p in s["prereq_missing"]))
                check(f"{course}/{x['id']}: {s['task_id']} 的增量都为正",
                      bool(s["covers"]) and all(s["gain"][d] > 0 for d in s["covers"]))
            # 顺序不变量：清单里任何一步的"先修任务"都不能排在它后面
            pos = {s["task_id"]: i for i, s in enumerate(plan["steps"])}
            bad_order = [
                (s["task_id"], q)
                for s in plan["steps"] for q in s["prereq_missing"]
                if q in pos and pos[q] > pos[s["task_id"]]
            ]
            check(f"{course}/{x['id']}: 清单顺序满足先修关系", not bad_order, f"bad={bad_order[:3]}")

        # ---------- 选哪些关：在测试里独立复算一遍贪心，只比"选中的集合" ----------
        # （steps 的顺序是按先修关系排过的"照着做"顺序，不是贪心的价值顺序，所以比集合而不是比首项）
        if unmet and unmet[0]["plan"]["steps"]:
            x = unmet[0]
            plan = x["plan"]
            total_w = engine._dim_total_weight(pack)
            remaining = {m["dim"]: float(m["gap"]) for m in plan["missing_before"]}
            pool = [tid for tid in pack.task_ability]
            expect: list = []
            while remaining and len(expect) < 6:
                best, best_key = None, None
                for tid in pool:
                    w = pack.task_ability[tid]
                    useful = sum(
                        min(100.0 * float(w.get(d, 0)) / total_w[d], remaining[d])
                        for d in remaining
                        if d in w and total_w.get(d, 0) > 0
                        and min(100.0 * float(w.get(d, 0)) / total_w[d], remaining[d]) >= 0.1
                    )
                    if useful < 0.1:
                        continue
                    blocking = engine.task_blocking_prereqs(pack, tid, set())
                    key = (round(useful, 4), 1 if not blocking else 0, -order.get(tid, 9999))
                    if best_key is None or key > best_key:
                        best, best_key = tid, key
                if best is None:
                    break
                pool.remove(best)
                expect.append(best)
                w = pack.task_ability[best]
                for d in list(remaining):
                    gain = 100.0 * float(w.get(d, 0)) / total_w[d]
                    remaining[d] = max(0.0, remaining[d] - gain)
            got = {s["task_id"] for s in plan["steps"]}
            check(f"{course}: 选中的关卡 == 独立复算的贪心选择",
                  got == set(expect), f"got={sorted(got)} want={sorted(expect)}")

        # ---------- 场景 2：已通关前两关（满分）后，清单不能再包含这两关 ----------
        done = list(order)[:2]
        scores = perfect(done)
        ab = engine.compute_abilities(pack, scores)
        ranked2 = engine.rank_outcomes(pack, ab, task_scores=scores)
        for x in ranked2:
            if x["unlocked"] or not x["plan"]:
                continue
            ids = [s["task_id"] for s in x["plan"]["steps"]]
            check(f"{course}/{x['id']}: 已通关的关卡不再进清单", all(t not in scores for t in ids))
            check(f"{course}/{x['id']}: 场景 2 估算仍与真实计分一致",
                  engine.compute_abilities(pack, {**scores, **perfect(ids)}) == x["plan"]["projected"])

        # ---------- 场景 3：照着清单补完，这个目标就不再需要补关 ----------
        for x in reachable[:3]:
            ids = [s["task_id"] for s in x["plan"]["steps"]]
            if not ids:
                continue
            scores3 = perfect(ids)
            again = engine.plan_for_outcome(pack, by_id[x["id"]],
                                            engine.compute_abilities(pack, scores3), scores3)
            check(f"{course}/{x['id']}: 补完之后不再需要补关",
                  again["reachable"] and not again["steps"], f"steps={len(again['steps'])}")

    # ---------- extra_perfect 与"真的补做"等价 ----------
    print("===== extra_perfect == 真的补做（跨包抽样）=====")
    for course in ("database", "discrete-math"):
        pack = store.load(course)
        ids = list(engine._task_order(pack))
        base = {t: 60.0 for t in ids[:2]}
        extra = [t for t in ids if t not in base][:2]
        real = engine.compute_abilities(pack, {**base, **perfect(extra)})
        est = engine.compute_abilities(pack, base, extra_perfect=extra)
        check(f"{course}: extra_perfect == 真的补做", real == est, f"real={real} est={est}")

    # ---------- 前后端契约：前端读的字段名不能改 ----------
    print("===== 前端契约字段（改了这里会红，避免前后端悄悄错位）=====")
    pack = store.load("database")
    ranked = engine.rank_outcomes(pack, engine.compute_abilities(pack, {}), task_scores={})
    with_plan = next(x for x in ranked if x["plan"] and x["plan"]["steps"])
    plan = with_plan["plan"]
    check("plan 顶层字段齐全",
          {"steps", "reachable", "unmet_after", "projected", "missing_before", "assume"} <= set(plan),
          f"keys={sorted(plan)}")
    s0 = plan["steps"][0]
    check("step 字段齐全（前端读 task_id/name/gain/covers/prereq_missing）",
          {"task_id", "name", "gain", "covers", "prereq_missing"} <= set(s0), f"keys={sorted(s0)}")
    check("step 的 gain 是 {维度: 分值}",
          isinstance(s0["gain"], dict) and all(isinstance(v, (int, float)) for v in s0["gain"].values()))

    print()
    if FAILS:
        print(f"===== 失败 {len(FAILS)} 项 =====")
        for f in FAILS:
            print("  -", f)
        return 1
    print("✅ 5C 缺口 → 学习路径全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
