"""端到端自检：学科包加载 -> manifest -> 判题 -> 能力向量 -> 5C 匹配。

不依赖数据库与 HTTP 服务，直接调用服务层，验证核心链路正确性。
"""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import learning as engine  # noqa: E402
from app.services.packs import get_store  # noqa: E402
from app.services.question_types import EvalContext, registry  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILS.append(name)


async def main() -> int:
    store = get_store()
    print("学科包目录:", store.root)
    print("发现学科包:", store.list_ids())
    print()

    pack = store.load("database")
    st = pack.stats()
    print("== 数据库学科包 ==")
    for k, v in st.items():
        print(f"  {k:<20}: {v}")
    print()

    # 1) 结构自检
    check("关卡数=5", len(pack.levels) == 5)
    check("任务数=15", len(pack.all_tasks()) == 15)
    check("能力维度数=8", len(pack.ability_dims) == 8)
    check("维度 id 全 ascii", all(d.id.isascii() for d in pack.ability_dims),
          f"ids={[d.id for d in pack.ability_dims]}")
    check("旧中文维度 id 已迁移", "封装" not in {d.id for d in pack.ability_dims})
    check("5C 目标 36 条", len(pack.outcomes) == 36)
    check("5C 五类齐全", set(pack.categories) == {"course", "competition", "certificate", "research", "position"})
    check("知识节点 58 个", len(pack.knowledge.nodes) == 58)
    check("stages 覆盖全部任务", set(pack.stages) == {t.id for t in pack.all_tasks()})

    # 2) 权重归一化
    bad = {t: round(sum(w.values()), 3) for t, w in pack.task_ability.items() if abs(sum(w.values()) - 1) > 0.05}
    check("task_ability 权重均已归一化", not bad, f"异常={bad}")

    # 3) 判题：用学科包里的真实题目（不假设题目顺序/题型）
    all_items = [it for sts in pack.stages.values() for st in sts for it in st.items]
    print(f"\n== 判题自检（{len(all_items)} 道题）==")
    from collections import Counter

    print("  题型分布:", dict(Counter(it.type for it in all_items)))

    # 3a) 逐题用"正确答案"判分：能拿到答案的题型都要判满分
    def answer_of(it):
        t, p = it.type, it.payload
        if t == "choice":
            return p.get("answer")
        if t == "multi_choice":
            return p.get("answers")
        if t == "judge":
            return p.get("answer")
        if t == "fill_blank":
            return [b["accept"][0] if b.get("accept") else "" for b in p.get("blanks") or []]
        if t == "sql_guide":
            a = p.get("answers") or []
            return {"sql": " ".join(a) if len(a) > 1 else (a[0] if a else "")}
        if t == "fix_bug":
            return {"picks": [b.get("answer") for b in p.get("bugs") or []]}
        if t == "line_match":
            return {"mapping": {str(i): pr["right"] for i, pr in enumerate(p.get("pairs") or [])}}
        if t == "order":
            return {"order": p.get("items") or []}
        if t == "table_design":
            return {"columns": p.get("expected_columns") or []}
        if t in ("sql_exec", "code_run"):
            return {"sql" if t == "sql_exec" else "code": p.get("expected_sql") or p.get("solution") or ""}
        return None

    bad = []
    for it in all_items:
        ans = answer_of(it)
        if ans is None:
            continue
        v = await registry.evaluate(it.model_dump(), ans, EvalContext(course_id="database"))
        if not v.correct:
            bad.append((it.id, it.type, v.score, v.feedback[:50]))
    check("参考答案在全部题型上判满分", not bad, f"异常 {len(bad)} 题：{bad[:4]}")

    # 3b) sql_guide 专项（注释脚手架场景）
    sg = next((it for it in all_items if it.type == "sql_guide"), None)
    if check("存在 sql_guide 题", sg is not None):
        print("  脚手架末行:", (sg.payload.get("guide") or ["(无)"])[-1])
        exp = sg.payload["answers"][0]
        v_ok = await registry.evaluate(sg.model_dump(), exp, EvalContext(course_id="database"))
        check("sql_guide 参考答案判对", v_ok.correct and v_ok.score == 100, f"feedback={v_ok.feedback}")
        v_bad = await registry.evaluate(sg.model_dump(), "SELECT * FROM nothing", EvalContext())
        check("sql_guide 错误答案判错且有反馈", not v_bad.correct and bool(v_bad.feedback))

    # 3c) 单选/判断题专项
    ch = next((it for it in all_items if it.type == "choice"), None)
    if ch:
        v = await registry.evaluate(ch.model_dump(), ch.payload["answer"], EvalContext())
        check("choice 参考答案判对", v.correct, f"feedback={v.feedback}")

    # 4) 能力向量：全 100 应得到 100
    all_scores = {t.id: 100 for t in pack.all_tasks()}
    ab_full = engine.compute_abilities(pack, all_scores)
    print(f"\n== 能力向量（全部任务满分）==\n  {ab_full}")
    check("全满分时各维度均为 100", all(v == 100 for v in ab_full.values()))

    # 5) 未完成任何任务 -> 全 0
    ab_zero = engine.compute_abilities(pack, {})
    check("零进度时各维度均为 0", all(v == 0 for v in ab_zero.values()))

    # 6) 单调性：完成越多，能力不应下降
    part = {t.id: 100 for t in pack.all_tasks()[:10]}
    ab_part = engine.compute_abilities(pack, part)
    mono = all(ab_part[d] <= ab_full[d] for d in ab_full)
    check("能力随完成度单调不降", mono)

    # 7) 5C 匹配
    print("\n== 5C 匹配（全满分）==")
    ranked = engine.rank_outcomes(pack, ab_full)
    for r in ranked[:5]:
        print(f"  [{r['category']:<11}] {r['title']:<18} 匹配度={r['matchScore']:>3} 解锁={r['unlocked']}")
    check("全满分时全部 5C 解锁", all(r["unlocked"] for r in ranked))
    check("全满分时匹配度为 100", all(r["matchScore"] == 100 for r in ranked))

    ranked0 = engine.rank_outcomes(pack, ab_zero)
    check("零进度时全部未解锁", not any(r["unlocked"] for r in ranked0))
    check("零进度时匹配度为 0", all(r["matchScore"] == 0 for r in ranked0))

    # 8) 各类进度
    print("\n== 5C 分类进度（全满分）==")
    for cid in pack.categories:
        cp = engine.category_progress(pack, ab_full, cid)
        print(f"  {pack.categories[cid].label}: {cp}")
        check(f"{cid} 进度=100%", cp["percent"] == 100)

    # 9) 关卡进度与星级
    prog = engine.level_progress(pack, [t.id for t in pack.all_tasks()])
    check("全通关时进度=100%", prog["percent"] == 100)
    stars = engine.total_stars(pack, [t.id for t in pack.all_tasks()], all_scores)
    ms = engine.max_stars(pack)
    print(f"\n星级（全满分）: {stars} / {ms}")
    check("总星级 = 各任务星级之和", stars == ms)
    check("满星时星级=40", stars == 40, f"stars={stars}")
    rw = engine.total_reward_score(pack, [t.id for t in pack.all_tasks()], all_scores)
    print(f"累计积分（全满分）: {rw} / {pack.max_score()}")
    check("全满分时累计积分=学科包上限", rw == pack.max_score(), f"{rw} vs {pack.max_score()}")
    half = engine.total_reward_score(pack, [t.id for t in pack.all_tasks()], {t.id: 50 for t in pack.all_tasks()})
    check("半满分时累计积分约为上限一半", abs(half - pack.max_score() / 2) <= 5, f"{half}")

    print()
    if FAILS:
        print(f"❌ {len(FAILS)} 项失败: {FAILS}")
        return 1
    print("✅ 学科包端到端自检全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
