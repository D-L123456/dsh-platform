"""动作肉鸽（俯视角移动打怪）数值模型：时间步进蒙特卡洛 + 导出参数。

与上一版回合制完全不同：这里模拟的是**走位 / 自动射击 / 怪物追击 / 波次 / 升级**，
验证的核心命题是「站着不动会死、走位能活」，以及不同能力值与操作水平的通关曲线。

用法::

    python tools/rogue_action_balance.py                 # 跑画像矩阵并打印报告
    python tools/rogue_action_balance.py --export       # 达标后导出前端参数

硬指标：
  1. 站桩（dodge=0）胜率 < 25% —— 走位必须有意义
  2. 普通走位（dodge=0.6）胜率 55%–80%
  3. 高手（dodge=0.9）胜率 >= 82%
  4. 学困生（能力 10 / 普通走位）胜率 >= 45%，不劝退
  5. 一局时长 150–280 秒，知识题 <= 4 次（知识只是调味）
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from pathlib import Path

ROOT = Path("D:/DSH")
OUT_JSON = ROOT / "frontend" / "src" / "data" / "rogue-action-balance.json"

P = {
    "version": 2,
    "arena_w": 900,
    "arena_h": 560,
    "dt": 0.1,
    "max_seconds": 300,
    "layers": 5,
    "layer_seconds": 38,
    "hp_base": 100.0,
    "hp_per_score": 0.7,
    "atk_base": 14.0,
    "atk_per_score": 0.12,
    "atk_speed_base": 1.8,
    "atk_speed_per_score": 0.004,
    "move_base": 175.0,
    "move_per_score": 0.6,
    "bullet_speed": 430.0,
    "range": 270.0,
    "invuln": 0.75,
    "player_radius": 16.0,
    "enemy_radius": 15.0,
    "crit_chance": 0.08,
    "crit_mult": 1.8,
    "pierce": 1,
    "dash_cd": 3.2,
    "dash_mult": 2.8,
    "dash_seconds": 0.18,
    "spawn_base": 1.4,
    "spawn_per_layer": 0.3,
    "spawn_cap": 30,
    "enemy_hp_base": 28.0,
    "enemy_hp_per_layer": 6.0,
    "enemy_speed_base": 72.0,
    "enemy_speed_per_layer": 6.0,
    "enemy_dmg_base": 4.0,
    "enemy_dmg_per_layer": 0.8,
    "enemy_hp_low": 0.68,
    "enemy_hp_high": 1.18,
    "enemy_dmg_low": 0.68,
    "enemy_dmg_high": 1.16,
    "elite_every": 12,
    "elite_hp_mult": 3.2,
    "elite_dmg_mult": 1.5,
    "boss_hp": 460.0,
    "boss_speed": 48.0,
    "boss_dmg": 14.0,
    "xp_per_kill": 1,
    "xp_per_level": 8,
    "levelup_atk": 0.16,
    "levelup_speed": 0.1,
    "levelup_hp_flat": 12.0,
    "levelup_heal_flat": 18.0,
    "quiz_bonus_atk": 0.15,
    "quiz_heal_correct": 0.2,
    "quiz_heal_wrong": 0.18,
    "volley_every": 8.0,
    "volley_dmg": 8.0,
    "volley_dodge": 0.8,
    "volley_low": 0.48,
    "volley_high": 1.2,
    "safe_dist": 92.0
}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def simulate_one(avg, dodge, p_know, rng):
    """返回 (win, seconds, kills, quizzes, hp_left_ratio)"""
    hp_scale = P["enemy_hp_low"] + (P["enemy_hp_high"] - P["enemy_hp_low"]) * avg / 100
    dmg_scale = P["enemy_dmg_low"] + (P["enemy_dmg_high"] - P["enemy_dmg_low"]) * avg / 100
    x, y = P["arena_w"] / 2, P["arena_h"] / 2
    max_hp = P["hp_base"] + P["hp_per_score"] * avg
    hp = max_hp
    atk = P["atk_base"] + P["atk_per_score"] * avg
    atk_speed = P["atk_speed_base"] + P["atk_speed_per_score"] * avg
    move = P["move_base"] + P["move_per_score"] * avg
    shoot_cd = 0.0
    invuln = 0.0
    t = 0.0
    layer = 1
    layer_t = 0.0
    kills = 0
    quizzes = 0
    xp = 0
    level = 1
    enemies = []  # {x,y,hp,elite,boss}
    spawn_acc = 0.0
    volley_t = 0.0
    boss_spawned = False
    dt = P["dt"]

    while t < P["max_seconds"] and hp > 0:
        t += dt
        layer_t += dt
        invuln = max(0.0, invuln - dt)
        shoot_cd -= dt
        # 周期性弹幕齐射：只能靠走位躲，站桩必吃
        volley_t += dt
        if volley_t >= P["volley_every"]:
            volley_t = 0.0
            if rng.random() > dodge * P["volley_dodge"]:
                vscale = P["volley_low"] + (P["volley_high"] - P["volley_low"]) * avg / 100
                hp -= P["volley_dmg"] * vscale

        # 生成小怪（Boss 层只出 Boss + 少量小怪）
        rate = P["spawn_base"] + P["spawn_per_layer"] * (layer - 1)
        if not (layer == P["layers"] and boss_spawned):
            spawn_acc += rate * dt
            while spawn_acc >= 1 and len(enemies) < P["spawn_cap"]:
                spawn_acc -= 1
                if rng.random() < 0.6:
                    # 贴着玩家周围刷：站桩会被围，走位拉开距离才有输出窗口
                    ang = rng.uniform(0, 2 * math.pi)
                    rad = rng.uniform(230, 330)
                    ex = clamp(x + math.cos(ang) * rad, 8, P["arena_w"] - 8)
                    ey = clamp(y + math.sin(ang) * rad, 8, P["arena_h"] - 8)
                else:
                    side = rng.randrange(4)
                    ex, ey = (rng.uniform(0, P["arena_w"]), 0 if side == 0 else P["arena_h"])
                    if side >= 2:
                        ex, ey = (0 if side == 2 else P["arena_w"], rng.uniform(0, P["arena_h"]))
                elite = kills > 0 and kills % P["elite_every"] == 0
                ehp = (P["enemy_hp_base"] + P["enemy_hp_per_layer"] * (layer - 1)) * hp_scale
                if elite:
                    ehp *= P["elite_hp_mult"]
                enemies.append({"x": ex, "y": ey, "hp": ehp, "elite": elite, "boss": False})
            if layer == P["layers"] and not boss_spawned and layer_t > 4:
                enemies.append({"x": P["arena_w"] - 60, "y": 60,
                                "hp": P["boss_hp"] * hp_scale, "elite": False, "boss": True})
                boss_spawned = True

        # 玩家走位：离最近敌人太近就远离并绕圈，否则缓慢向场地中心漂
        nearest, nd = None, 1e9
        for e in enemies:
            d = math.hypot(e["x"] - x, e["y"] - y)
            if d < nd:
                nearest, nd = e, d
        vx = vy = 0.0
        if dodge > 0 and nearest:
            ax, ay = x - nearest["x"], y - nearest["y"]
            al = math.hypot(ax, ay) or 1
            ax, ay = ax / al, ay / al
            # 切向绕圈，避免被逼到角落
            tx, ty = -ay, ax
            if rng.random() < dodge:
                if nd < P["safe_dist"]:
                    vx, vy = ax + 0.55 * tx, ay + 0.55 * ty
                else:
                    vx, vy = 0.35 * ax, 0.35 * ay
            else:
                # 失误时仍大体远离，只是方向抖动；纯随机方向会把走位惩罚做得过陡
                vx, vy = ax + rng.uniform(-0.9, 0.9), ay + rng.uniform(-0.9, 0.9)
            # 靠近边界时往中心拉
            if x < 80: vx += 1
            if x > P["arena_w"] - 80: vx -= 1
            if y < 80: vy += 1
            if y > P["arena_h"] - 80: vy -= 1
            vl = math.hypot(vx, vy) or 1
            vx, vy = vx / vl, vy / vl
        x = clamp(x + vx * move * dt, 12, P["arena_w"] - 12)
        y = clamp(y + vy * move * dt, 12, P["arena_h"] - 12)

        # 自动射击：射程内最近敌人
        if shoot_cd <= 0:
            target, td = None, 1e9
            for e in enemies:
                d = math.hypot(e["x"] - x, e["y"] - y)
                if d < P["range"] and d < td:
                    target, td = e, d
            if target:
                crit = rng.random() < P["crit_chance"]
                target["hp"] -= atk * (P["crit_mult"] if crit else 1)
                shoot_cd = 1.0 / atk_speed
            else:
                shoot_cd = 0.0

        # 敌人追击 + 接触伤害
        hit = False
        for e in list(enemies):
            if e["hp"] <= 0:
                enemies.remove(e)
                kills += 1
                xp += P["xp_per_kill"] if not e["boss"] else 0
                continue
            speed = P["boss_speed"] if e["boss"] else P["enemy_speed_base"] + P["enemy_speed_per_layer"] * (layer - 1)
            dx, dy = x - e["x"], y - e["y"]
            dl = math.hypot(dx, dy) or 1
            e["x"] += dx / dl * speed * dt
            e["y"] += dy / dl * speed * dt
            if dl < P["player_radius"] + P["enemy_radius"]:
                hit = True
                dmg = P["boss_dmg"] if e["boss"] else (P["enemy_dmg_base"] + P["enemy_dmg_per_layer"] * (layer - 1)) * dmg_scale
                if e["elite"]:
                    dmg *= P["elite_dmg_mult"]
                if invuln <= 0:
                    hp -= dmg
                    invuln = P["invuln"]
        if hit and invuln <= 0:
            pass

        # 升级（三选一按简单策略：血少先加血，否则交替加攻击/攻速）
        need = P["xp_per_level"] * level
        while xp >= need:
            xp -= need
            level += 1
            if hp < max_hp * 0.45:
                # 固定值，不能按 max_hp 百分比叠上限：击杀多时会指数膨胀，站桩都死不了
                max_hp += P["levelup_hp_flat"]
                hp = min(max_hp, hp + P["levelup_heal_flat"])
            elif level % 2 == 0:
                atk *= 1 + P["levelup_atk"]
            else:
                atk_speed *= 1 + P["levelup_speed"]
            need = P["xp_per_level"] * level

        # 层推进：知识之门（每层一次，答对给攻击 buff + 回血）
        if layer_t >= P["layer_seconds"]:
            if layer >= P["layers"]:
                # 最后一层要打完 Boss 才算通关
                if boss_spawned and not any(e["boss"] for e in enemies):
                    return True, t, kills, quizzes, max(0, hp) / max_hp
            else:
                quizzes += 1
                if rng.random() < p_know:
                    atk *= 1 + P["quiz_bonus_atk"]
                    hp = min(max_hp, hp + max_hp * P["quiz_heal_correct"])
                else:
                    hp = min(max_hp, hp + max_hp * P["quiz_heal_wrong"])
                layer += 1
                layer_t = 0.0

    return False, t, kills, quizzes, max(0, hp) / max_hp


def matrix(runs: int):
    cases = [
        ("站桩", 50, 0.0, 0.65),
        ("学困生", 10, 0.6, 0.45),
        ("普通玩家", 50, 0.6, 0.65),
        ("高手", 50, 0.9, 0.85),
        ("优等生", 90, 0.75, 0.90),
    ]
    out = {}
    for name, avg, dodge, pk in cases:
        rng = random.Random(20261114 + hash(name) % 100000)
        wins, times, kills, quizzes = [], [], [], []
        for _ in range(runs):
            w, t, k, q, _hp = simulate_one(avg, dodge, pk, rng)
            wins.append(w)
            times.append(t)
            kills.append(k)
            quizzes.append(q)
        out[name] = {
            "win": sum(wins) / runs,
            "seconds": statistics.mean(times),
            "kills": statistics.mean(kills),
            "quizzes": statistics.mean(quizzes),
        }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1200)
    ap.add_argument("--export", action="store_true")
    a = ap.parse_args()
    r = matrix(a.runs)
    print(f"每格 {a.runs} 局，共 {a.runs * len(r)} 局\n")
    print(f"{'画像':<12}{'胜率':>9}{'时长(s)':>10}{'击杀':>8}{'知识题':>9}")
    for name, d in r.items():
        print(f"{name:<12}{d['win']*100:>8.1f}%{d['seconds']:>10.1f}{d['kills']:>8.1f}{d['quizzes']:>9.1f}")

    checks = [
        ("站桩胜率 < 25%（走位必须有意义）", r["站桩"]["win"] < 0.25),
        ("普通走位 55%–80%", 0.55 <= r["普通玩家"]["win"] <= 0.80),
        ("高手胜率 >= 82%", r["高手"]["win"] >= 0.82),
        ("学困生胜率 >= 45%", r["学困生"]["win"] >= 0.45),
        ("单局 150–280 秒（站桩应早死，不计入）",
         all(150 <= r[k]["seconds"] <= 280
             for k in ("学困生", "普通玩家", "高手", "优等生"))),
        ("知识题 <= 4 次", all(d["quizzes"] <= 4 for d in r.values())),
    ]
    print()
    for name, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    all_ok = all(ok for _n, ok in checks)
    if a.export:
        if not all_ok:
            print("\n未达标，拒绝导出。")
            return
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        OUT_JSON.write_text(json.dumps(P, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n参数已导出 -> {OUT_JSON}")
    print("\nROGUE_ACTION_BALANCE_OK" if all_ok else "\nROGUE_ACTION_BALANCE_NEEDS_TUNING")


if __name__ == "__main__":
    main()
