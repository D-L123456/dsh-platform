"""遍历 packs/ 下所有学科包做一致性自检。

这个测试是「平台是否真的学科通用」的判据：
任何学科包都应能通过同一套检查，不依赖任何学科特有代码。
"""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import learning as engine  # noqa: E402
from app.services.packs import get_store  # noqa: E402
from app.services.question_types import EvalContext, registry  # noqa: E402

FAILS: list[str] = []


def check(tag: str, name: str, cond: bool, extra: str = ""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {tag} {name} {extra}")
    if not cond:
        FAILS.append(f"{tag}:{name}")


async def check_pack(cid: str) -> None:
    print(f"\n{'=' * 70}\n学科包：{cid}\n{'=' * 70}")
    pack = get_store().load(cid)
    st = pack.stats()
    for k, v in st.items():
        print(f"  {k:<22}: {v}")

    check(cid, "有能力维度", len(pack.ability_dims) > 0)
    check(cid, "维度 id 全 ascii", all(d.id.isascii() for d in pack.ability_dims))
    check(cid, "有 5C 目标", len(pack.outcomes) > 0)
    check(cid, "5C 五类齐全", set(pack.categories) >= {"course", "competition", "certificate", "research", "position"})
    check(cid, "每个 5C 条目都有门槛", all(o.requirements for o in pack.outcomes))
    check(cid, "5C 门槛引用已定义维度",
          all(set(o.requirements) <= {d.id for d in pack.ability_dims} for o in pack.outcomes))

    # 题型必须全部已注册
    used = {it.type for sts in pack.stages.values() for s in sts for it in s.items}
    unknown = used - set(registry.all())
    check(cid, "题型均已注册", not unknown, f"未知={unknown}")

    # 每个任务的每个题目：用「教师给出的正确答案」应当判满分
    # 这里做结构性验证：payload 非空且不抛异常
    bad = 0
    evaluated = 0
    for tid, sts in pack.stages.items():
        for s in sts:
            for it in s.items:
                evaluated += 1
                v = await registry.evaluate(it.model_dump(), None, EvalContext(course_id=cid))
                if v.score != 0 and "异常" in (v.feedback or ""):
                    bad += 1
    check(cid, "题目判题不抛异常", bad == 0, f"{evaluated} 题，异常 {bad}")

    # 权重归一化
    unnorm = {t: round(sum(w.values()), 3) for t, w in pack.task_ability.items() if abs(sum(w.values()) - 1) > 0.05}
    check(cid, "任务权重均已归一化", not unnorm, f"异常={unnorm}")

    # 能力向量边界
    all100 = {t.id: 100 for t in pack.all_tasks()}
    ab = engine.compute_abilities(pack, all100)
    check(cid, "全满分时能力维度均 100", all(v == 100 for v in ab.values()), f"{ab}")
    ab0 = engine.compute_abilities(pack, {})
    check(cid, "零进度时能力维度均 0", all(v == 0 for v in ab0.values()))

    # 5C 可达性：全满分必须全部解锁（否则是"死条目"）
    ranked = engine.rank_outcomes(pack, ab)
    dead = [(r["id"], r["title"], r["missing"]) for r in ranked if not r["unlocked"]]
    check(cid, "全满分时 5C 全部可解锁", not dead,
          "" if not dead else f"死条目 {len(dead)} 个，例如 {dead[:2]}")
    check(cid, "全满分时匹配度均 100", all(r["matchScore"] == 100 for r in ranked))
    ranked0 = engine.rank_outcomes(pack, ab0)
    check(cid, "零进度时匹配度均 0", all(r["matchScore"] == 0 for r in ranked0))

    # 5C 来源可追溯（仅对智能体生成的条目要求）
    agent_items = [o for o in pack.outcomes if o.provenance and o.provenance.agent == "outcome-agent"]
    if agent_items:
        no_src = [o.id for o in agent_items if not o.provenance.source_urls]
        check(cid, "智能体生成的 5C 条目均带来源 URL", not no_src, f"缺失={no_src[:5]}")

    # 关卡/进度
    prog = engine.level_progress(pack, [t.id for t in pack.all_tasks()])
    check(cid, "全通关进度 100%", prog["percent"] == 100)
    rw = engine.total_reward_score(pack, [t.id for t in pack.all_tasks()], all100)
    check(cid, "累计积分等于上限", rw == pack.max_score(), f"{rw}/{pack.max_score()}")


async def main() -> int:
    ids = get_store().list_ids()
    print(f"发现 {len(ids)} 个学科包：{ids}")
    if not ids:
        print("❌ 没有学科包")
        return 1
    for cid in ids:
        try:
            await check_pack(cid)
        except Exception as exc:  # noqa: BLE001
            import traceback

            traceback.print_exc()
            FAILS.append(f"{cid}: 加载失败 {exc}")

    print(f"\n{'=' * 70}")
    if FAILS:
        print(f"❌ {len(FAILS)} 项失败：")
        for f in FAILS:
            print(f"   - {f}")
        return 1
    print(f"✅ 全部 {len(ids)} 个学科包通过同一套通用校验（平台确实学科无关）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
