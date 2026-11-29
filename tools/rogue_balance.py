"""肉鸽小游戏战斗数值：蒙特卡洛平衡验证 + 导出参数。

用法::

    python tools/rogue_balance.py                 # 跑 9 组 × 2 策略的模拟并打印报告
    python tools/rogue_balance.py --export       # 达标后导出前端参数 JSON
    python tools/rogue_balance.py --runs 5000    # 提高模拟次数

设计目标（硬指标，脚本会断言）：
  1. 学困生（答对率 0.45 / 能力 10）胜率 >= 55%，不劝退
  2. 中等生（0.65 / 50）胜率 >= 78%
  3. 优等生（0.90 / 90）胜率 93%–98%（不能必胜，Boss 要留翻车空间），
     且回合数比学困生少 >= 18%
  4. smart 策略（看弱点/蓄力/血量/路线选牌）胜率比 naive 高 >= 8pp
  5. 每局答题数落在 16–40，单局 5–8 分钟

导出的 JSON 是前后端唯一参数真源：前端只读参数、按同样公式算，
Python 与 TS 不各写一套魔法数字。
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from pathlib import Path

ROOT = Path("D:/DSH")
OUT_JSON = ROOT / "frontend" / "src" / "data" / "rogue-balance.json"

P = {
    "version": 1,
    "layers": 5,
    "hp_base": 92.0,
    "hp_per_score": 0.6,
    "hand_size": 3,
    "card_base": 11.0,
    "card_scale": 19.0,
    "shield_ratio": 1.0,
    "insight_ratio": 0.8,
    "wrong_effect": 0.4,
    "combo_step": 0.1,
    "combo_cap": 3,
    "weak_mult": 1.9,
    "resist_mult": 0.4,
    "recoil_ratio": 0.22,
    "shield_keep_base": 0.55,
    "hint_after_wrong": 2,
    "normal_hp": [
        0,
        26,
        33,
        40,
        47
    ],
    "normal_atk": [
        0,
        6,
        7,
        8,
        9
    ],
    "elite_hp": [
        0,
        38,
        47,
        56,
        64
    ],
    "elite_atk": [
        0,
        8,
        9,
        10,
        11
    ],
    "boss_hp": 84.0,
    "boss_atk": 13.0,
    "boss_charge_every": 3,
    "boss_charge_mult": 1.7,
    "camp_heal_ratio": 0.28,
    "after_battle_heal": 6.0,
    "low_hp_guard": 0.8,
    "enemy_hp_low": 0.6,
    "enemy_hp_high": 1.42,
    "enemy_atk_low": 0.8,
    "enemy_atk_high": 1.42,
    "relic_bonus_damage": 2.0,
    "relic_shield_keep": 1.0,
    "relic_weak": 0.25,
    "relic_resist": 0.2,
    "relic_heal_per_battle": 8.0,
    "relic_hand_bonus": 1,
    "wrong_streak_recoil_cut": 0.5
}

RELICS = [
    "energy", "no_recoil", "combo_cap", "shield_keep", "bonus_damage",
    "battle_heal", "weak_up", "resist_up", "camp_heal", "combo_keep",
]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def card_power(score: float) -> float:
    """平方根压缩：0 分也有基础战力，满分约为 0 分的 2.3 倍，不制造碾压感。"""
    return P["card_base"] + P["card_scale"] * math.sqrt(clamp(score, 0, 100) / 100.0)


def make_player(avg: float, spread: float, n_dims: int, rng: random.Random):
    scores = [clamp(avg + rng.uniform(-spread, spread), 0, 100) for _ in range(n_dims)]
    cards = []
    for i, s in enumerate(scores):
        kind = ("attack", "shield", "insight")[i % 3]
        cards.append({"dim": i, "score": s, "power": card_power(s), "kind": kind})
    return {
        "scores": scores,
        "cards": cards,
        "max_hp": P["hp_base"] + P["hp_per_score"] * avg,
        "hp": P["hp_base"] + P["hp_per_score"] * avg,
        "relics": [],
    }


def expected_damage(card, enemy, combo, relics, correct, p):
    base = card["power"]
    if card["dim"] == enemy["weak"]:
        base *= P["weak_mult"] + (P["relic_weak"] if "weak_up" in relics else 0)
    if card["dim"] == enemy["resist"]:
        rm = P["resist_mult"] + (P["relic_resist"] if "resist_up" in relics else 0)
        base *= min(1.0, rm)
    base *= 1 + P["combo_step"] * min(combo, P["combo_cap"] + (2 if "combo_cap" in relics else 0))
    if card["kind"] == "shield":
        base *= P["shield_ratio"]
    elif card["kind"] == "insight":
        base *= P["insight_ratio"]
    if not correct:
        base *= P["wrong_effect"]
    if correct and "bonus_damage" in relics:
        base += P["relic_bonus_damage"]
    return base


def pick_card(hand, enemy, player, combo, turn, strategy, rng):
    if strategy == "naive":
        return max(hand, key=lambda c: c["power"])
    # smart：优先看敌人弱点与抗性，血量低或 Boss 蓄力时切护盾
    charge_next = enemy["boss"] and (turn + 1) % P["boss_charge_every"] == 0
    low_hp = player["hp"] < player["max_hp"] * 0.38
    best, best_val = None, -1e9
    for c in hand:
        v = expected_damage(c, enemy, combo, player["relics"], True, P)
        if (low_hp or charge_next) and c["kind"] == "shield":
            v *= 2.1
        if c["kind"] == "insight" and combo == 0:
            v *= 1.15
        if v > best_val:
            best, best_val = c, v
    return best


def battle(player, enemy, p_correct, rng, strategy):
    """返回 (win, turns, questions, correct_count)"""
    hp, shield, combo, wrong_streak = player["hp"], 0.0, 0, 0
    ehp, turns, questions, corrects = enemy["hp"], 0, 0, 0
    if "battle_heal" in player["relics"]:
        hp = min(player["max_hp"], hp + P["relic_heal_per_battle"])
    while hp > 0 and ehp > 0 and turns < 40:
        turns += 1
        # 抽手牌：从卡池不放回取 hand_size 张
        pool = player["cards"] * 2
        bonus = P["relic_hand_bonus"] if "energy" in player["relics"] else 0
        hand = rng.sample(pool, min(P["hand_size"] + bonus, len(pool)))
        player["hp"] = hp
        card = pick_card(hand, enemy, player, combo, turns, strategy, rng)
        # 抽题并判分（模拟里用学生真实答对率）
        questions += 1
        hint = wrong_streak >= P["hint_after_wrong"]
        p_eff = min(0.98, p_correct + (0.08 if hint else 0))
        correct = rng.random() < p_eff
        if correct:
            corrects += 1
            combo += 1
            if card["kind"] == "insight":
                combo += 1
            wrong_streak = 0
        else:
            if "combo_keep" not in player["relics"]:
                combo = 0
            else:
                combo = max(0, combo - 1)
            wrong_streak += 1
        effect = expected_damage(card, enemy, combo if correct else max(0, combo - 1),
                                 player["relics"], correct, P)
        if card["kind"] == "shield":
            shield += effect
        else:
            ehp -= effect
        guard = P["low_hp_guard"] if hp < player["max_hp"] * 0.30 else 1.0
        if not correct and "no_recoil" not in player["relics"]:
            recoil = enemy["atk"] * P["recoil_ratio"] * guard
            if hint:
                recoil *= P["wrong_streak_recoil_cut"]
            absorbed = min(shield, recoil)
            shield -= absorbed
            hp -= recoil - absorbed
        # 敌人行动
        atk = enemy["atk"] * guard
        if enemy["boss"] and turns % P["boss_charge_every"] == 0:
            atk *= P["boss_charge_mult"]
        absorbed = min(shield, atk)
        shield -= absorbed
        hp -= atk - absorbed
        keep = P["shield_keep_base"]
        if "shield_keep" in player["relics"]:
            keep = max(keep, P["relic_shield_keep"])
        shield *= keep
        if hp <= 0:
            break
    player["hp"] = max(0.0, hp)
    win = ehp <= 0 and hp > 0
    if win:
        player["hp"] = min(player["max_hp"], hp)
    return win, turns, questions, corrects


def make_enemy(layer, elite, boss, n_dims, rng, avg=50.0):
    scale = P["enemy_hp_low"] + (P["enemy_hp_high"] - P["enemy_hp_low"]) * avg / 100.0
    ascale = P["enemy_atk_low"] + (P["enemy_atk_high"] - P["enemy_atk_low"]) * avg / 100.0
    if boss:
        return {"hp": P["boss_hp"] * scale, "atk": P["boss_atk"] * ascale, "boss": True,
                "weak": rng.randrange(n_dims), "resist": rng.randrange(n_dims)}
    arr_hp, arr_atk = (P["elite_hp"], P["elite_atk"]) if elite else (P["normal_hp"], P["normal_atk"])
    return {"hp": float(arr_hp[layer]) * scale, "atk": float(arr_atk[layer]) * ascale, "boss": False,
            "weak": rng.randrange(n_dims), "resist": rng.randrange(n_dims)}


def gen_nodes(layer, rng):
    """每层 3 个节点（Boss 层只有 1 个），保证至少一个战斗节点。"""
    if layer == P["layers"]:
        return ["boss"]
    types = ["normal" if rng.random() < 0.7 else "elite"]
    for _ in range(2):
        r = rng.random()
        types.append("normal" if r < 0.38 else "elite" if r < 0.58
                     else "camp" if r < 0.79 else "treasure")
    rng.shuffle(types)
    return types


def choose_node(nodes, player, strategy, rng):
    """UI 里玩家真的能 3 选 1；模拟必须复现这个决策，否则数值曲线偏保守。"""
    if strategy == "naive" or len(nodes) == 1:
        return rng.choice(nodes)
    ratio = player["hp"] / player["max_hp"]
    if ratio < 0.42 and "camp" in nodes:
        return "camp"
    if "treasure" in nodes and len(player["relics"]) < 3:
        return "treasure"
    if ratio > 0.65 and "elite" in nodes:
        return "elite"
    return "normal" if "normal" in nodes else nodes[0]


def run_one(avg, spread, p_correct, strategy, rng, n_dims=5):
    player = make_player(avg, spread, n_dims, rng)
    turns_total = questions = corrects = 0
    for layer in range(1, P["layers"] + 1):
        nodes = gen_nodes(layer, rng)
        node = choose_node(nodes, player, strategy, rng)
        boss = node == "boss"
        if node == "camp":
            heal = player["max_hp"] * P["camp_heal_ratio"]
            if "camp_heal" in player["relics"]:
                heal += 6
            player["hp"] = min(player["max_hp"], player["hp"] + heal)
            continue
        if node == "treasure":
            picks = [x for x in RELICS if x not in player["relics"]]
            if picks:
                player["relics"].append(rng.choice(picks))
            continue
        enemy = make_enemy(min(layer, 4), node == "elite", boss, n_dims, rng, avg)
        win, t, q, c = battle(player, enemy, p_correct, rng, strategy)
        turns_total += t
        questions += q
        corrects += c
        if not win:
            return False, turns_total, questions, corrects, player["hp"]
        player["hp"] = min(player["max_hp"], player["hp"] + P["after_battle_heal"])
        if node == "elite":
            picks = [x for x in RELICS if x not in player["relics"]]
            if picks:
                player["relics"].append(rng.choice(picks))
    return True, turns_total, questions, corrects, player["hp"]


def simulate(runs: int):
    cases = [
        ("学困生 p=.45 能力10", 10, 0.45),
        ("中游 p=.65 能力50", 50, 0.65),
        ("优等生 p=.90 能力90", 90, 0.90),
        ("偏科 p=.65 能力50", 50, 0.65),
    ]
    report = {}
    for strategy in ("smart", "naive"):
        for name, avg, p in cases:
            rng = random.Random(20261114 + hash((strategy, name)) % 100000)
            spread = 32 if "偏科" in name else 10
            wins, turns, qs, hps = [], [], [], []
            for _ in range(runs):
                w, t, q, _c, hp = run_one(avg, spread, p, strategy, rng)
                wins.append(w)
                turns.append(t)
                qs.append(q)
                hps.append(hp)
            report[(strategy, name)] = {
                "win": sum(wins) / runs,
                "turns": statistics.mean(turns),
                "questions": statistics.mean(qs),
                "hp_left": statistics.mean(hps),
            }
    return report, cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=2500)
    ap.add_argument("--export", action="store_true")
    a = ap.parse_args()
    report, cases = simulate(a.runs)
    print(f"每格模拟 {a.runs} 局，共 {a.runs * len(cases) * 2} 局\n")
    print(f"{'策略':<7}{'画像':<22}{'胜率':>8}{'回合':>8}{'答题':>8}{'剩余HP':>9}")
    for strategy in ("smart", "naive"):
        for name, _avg, _p in cases:
            r = report[(strategy, name)]
            print(f"{strategy:<7}{name:<22}{r['win']*100:>7.1f}%{r['turns']:>8.1f}{r['questions']:>8.1f}{r['hp_left']:>9.1f}")

    s = lambda n: report[("smart", n)]
    checks = [
        ("学困生胜率 >= 55%", s("学困生 p=.45 能力10")["win"] >= 0.55),
        ("中游胜率 >= 78%", s("中游 p=.65 能力50")["win"] >= 0.78),
        ("优生胜率 93%–98%（保留 Boss 翻车空间）",
         0.93 <= s("优等生 p=.90 能力90")["win"] <= 0.98),
        ("优生回合数比学困生少 >= 18%",
         s("优等生 p=.90 能力90")["turns"] <= s("学困生 p=.45 能力10")["turns"] * 0.82),
        ("策略有收益：smart 比 naive 高 >= 8pp",
         all(s(n)["win"] - report[("naive", n)]["win"] >= 0.08 for n, _a, _p in cases)),
        ("单局答题数 16–40", all(16 <= report[(st, n)]["questions"] <= 40
                              for st in ("smart", "naive") for n, _a, _p in cases)),
    ]
    print()
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    all_ok = all(ok for _n, ok in checks)
    if a.export:
        if not all_ok:
            print("\n未达标，拒绝导出参数。")
            return
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        OUT_JSON.write_text(json.dumps(P, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n参数已导出 -> {OUT_JSON}")
    print("\nROGUE_BALANCE_OK" if all_ok else "\nROGUE_BALANCE_NEEDS_TUNING")


if __name__ == "__main__":
    main()
