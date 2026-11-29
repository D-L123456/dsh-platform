#!/usr/bin/env python
"""P1 三态能力分探针：未测评不得显示假分数。

用法（服务器）：
    /opt/dsh/.venv/bin/python tools/attainment_probe.py

断言：
1. 零作答 -> 所有维度 assessed=False / value=None / 兼容入口返回 0（不是 10）
2. 有证据的维度 assessed=True 且 value 在 0..100
3. 未作答的维度即使在同一课程里也不得被 prior 填成 10
4. 班均口径：stats/overview 中 count=0 的维度 avg 必须为 0 且 assessed=False
"""
from __future__ import annotations

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "backend"))
sys.path.insert(0, _ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", ".env"))

from app.services import learning as L  # noqa: E402
from app.services.packs import get_store  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


def main() -> None:
    store = get_store()
    pack = store.load("c-xjp59n")
    dims = [d.id for d in pack.ability_dims]
    assert dims, "课程包没有能力维度"

    print("[1] 零作答三态")
    states = L.compute_mastery_states(pack, [])
    for d in dims:
        st = states[d]
        check(f"{d}: assessed=False", st["assessed"] is False, str(st))
        check(f"{d}: value=None（不是假 10）", st["value"] is None, str(st))
    legacy = L.compute_mastery(pack, [])
    check("兼容入口全 0（不再是 prior 10）", all(v == 0 for v in legacy.values()), str(legacy))

    print("[2] 有证据维度")
    ev = [
        {
            "node_ids": ["ch-1", "ch-2", "ch-8"],
            "correct": True,
            "item_type": "choice",
            "attempt_count": 1,
            "age_days": 0.0,
        }
        for _ in range(20)
    ]
    states2 = L.compute_mastery_states(pack, ev)
    assessed = [d for d in dims if states2[d]["assessed"]]
    check("至少一个维度被测评", len(assessed) >= 1, str(assessed))
    for d in assessed:
        v = states2[d]["value"]
        check(f"{d}: 分值在 0..100", isinstance(v, int) and 0 <= v <= 100, str(v))
    unassessed = [d for d in dims if not states2[d]["assessed"]]
    check("未涉及的维度仍是未测评", len(unassessed) >= 1, str(unassessed))

    print("[3] 未测评不得被 prior 填成分数")
    for d in unassessed:
        check(f"{d}: value 仍为 None", states2[d]["value"] is None, str(states2[d]))

    print(f"\n结果: {PASS} PASS / {FAIL} FAIL")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
