"""交付物验收：高一数学知识库上传全链路。

验证《docs/高一数学-知识库.md》能否被平台正确消化：
1. 建临时课 → 上传知识库 → 自动建章/节两层知识点（数字层级 ID）
2. 教材资源挂到对应知识点（学生可读正文）
3. 裁剪拼接安全性：重传全量 → 幂等（建点 0）
4. 前言的「拼接使用说明」不产生游离知识点

用法：
    python tests/test_math_g1_delivery.py http://127.0.0.1:8000
"""
from __future__ import annotations

import asyncio
import shutil
import sys
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent.parent
API = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/") + "/api/v1"
KB = ROOT / "docs" / "高一数学-知识库.md"

PASS = 0
FAIL = 0


def check(name: str, ok: bool, detail: str = ""):
    global PASS, FAIL
    tag = "PASS" if ok else "FAIL"
    print(f"  [{tag}] {name}" + (f" {detail}" if detail else ""))
    PASS += ok
    FAIL += not ok


async def main():
    if not KB.is_file():
        print("找不到知识库文件：" + str(KB))
        sys.exit(2)

    async with httpx.AsyncClient(timeout=300) as c:
        uname = "mg_" + uuid.uuid4().hex[:8]
        await c.post(API + "/auth/register", json={"username": uname, "password": "mg_123456",
                                                   "name": "数学交付验收", "role": "teacher"})
        r = await c.post(API + "/auth/login", json={"username": uname, "password": "mg_123456"})
        H = {"Authorization": "Bearer " + r.json()["token"]}

        TEST_ID = "zz-mg-" + uuid.uuid4().hex[:6]
        r = await c.post(API + "/courses/", headers=H, json={
            "pack_version": 1,
            "course": {"id": TEST_ID, "name": "高一数学验收", "direction": "数学",
                       "description": "交付验收临时课", "institution": "", "term": "",
                       "theme": {"primary": "#111827", "secondary": "#374151",
                                 "accent": "#6B7280", "background": "#FFFFFF"}, "tags": []},
            "levels": [], "ability_dims": [], "task_ability": {}, "outcomes": [],
            "categories": {
                "course": {"label": "课", "icon": "📚", "color": "#111827", "desc": "进阶课程与学分", "researchable": True},
                "competition": {"label": "赛", "icon": "🏆", "color": "#6B7280", "desc": "学科竞赛与获奖", "researchable": True},
                "certificate": {"label": "证", "icon": "🎖️", "color": "#374151", "desc": "职业资格认证", "researchable": True},
                "research": {"label": "研", "icon": "🔬", "color": "#6B7280", "desc": "科研项目与论文", "researchable": True},
                "position": {"label": "岗", "icon": "💼", "color": "#F87171", "desc": "岗位匹配与实习", "researchable": True},
            },
            "knowledge": {"nodes": [], "edges": [], "task_node_map": {}},
            "stages": {}, "env_templates": [], "agents": {},
        })
        check("建临时课 " + TEST_ID, r.status_code in (200, 201), f"status={r.status_code} {r.text[:150]}")

        print("\n== 1) 上传知识库全量 ==")
        r = await c.post(
            API + "/admin/" + TEST_ID + "/textbook/upload",
            headers=H, params={"replace": "false"},
            files={"file": ("高一数学-知识库.md", KB.read_bytes(), "text/markdown")},
        )
        check("上传 status=200", r.status_code == 200, r.text[:200])
        res = r.json()
        print(f"     sections={res.get('sections_count')} created={res.get('nodes_created')} "
              f"reused={res.get('nodes_reused')} resources={res.get('resources_added')}")

        r = await c.get(API + "/admin/" + TEST_ID + "/pack", headers=H)
        nodes = r.json()["knowledge"]["nodes"]
        parents = [n for n in nodes if not n.get("parent")]
        children = [n for n in nodes if n.get("parent")]
        check(f"章级知识点 10 个（实际 {len(parents)}）", len(parents) == 10,
              str([n["id"] + " " + n["name"] for n in parents]))
        check(f"节级知识点 37 个（实际 {len(children)}）", len(children) == 37)
        ids = {n["id"] for n in nodes}
        check("ID 为数字层级（1~10 / 1.1~10.3）",
              all(n["id"].replace(".", "").isdigit() for n in nodes),
              str(sorted(ids)[:8]))
        check("无游离节点（每章 ID 在 1-10）",
              {p["id"] for p in parents} <= {str(i) for i in range(1, 11)},
              str({p["id"] for p in parents}))

        first_ch = next((n for n in parents if n["id"] == "1"), None)
        check("第1章名称正确", first_ch is not None and "集合" in first_ch["name"],
              str(first_ch and first_ch["name"]))
        s11 = next((n for n in children if n["id"] == "1.1"), None)
        check("1.1 挂在第1章下", s11 is not None and s11.get("parent") == "1", str(s11 and s11.get("parent")))
        check("1.1 有教材资源（学生可读正文）", bool(s11 and s11.get("resources")),
              str(s11 and s11.get("resources")))

        s62 = next((n for n in children if n["id"] == "6.4"), None)
        check("6.4 解三角形存在且挂第6章", s62 is not None and s62.get("parent") == "6",
              str(s62 and (s62.get("name"), s62.get("parent"))))
        s103 = next((n for n in children if n["id"] == "10.3"), None)
        check("10.3 频率与概率存在", s103 is not None and "频率" in s103["name"],
              str(s103 and s103["name"]))

        stray = [n for n in nodes if "拼接使用说明" in n["name"] or "使用说明" in n["name"]]
        check("前言「使用说明」未变成游离知识点", not stray, str(stray))

        print("\n== 2) 重传幂等（拼接安全性） ==")
        r = await c.post(
            API + "/admin/" + TEST_ID + "/textbook/upload",
            headers=H, params={"replace": "false"},
            files={"file": ("高一数学-知识库.md", KB.read_bytes(), "text/markdown")},
        )
        res2 = r.json()
        check("重传建点 0（幂等）", res2.get("nodes_created") == 0,
              f"created={res2.get('nodes_created')}")
        r = await c.get(API + "/admin/" + TEST_ID + "/pack", headers=H)
        nodes2 = r.json()["knowledge"]["nodes"]
        check("节点总数不变", len(nodes2) == len(nodes),
              f"{len(nodes2)} vs {len(nodes)}")

        print("\n== 3) 裁剪版（只保留第1-5章）拼接上传 ==")
        text = KB.read_text(encoding="utf-8")
        cut = text.split("# 第6章")[0].rstrip() + "\n"
        r = await c.post(
            API + "/admin/" + TEST_ID + "/textbook/upload",
            headers=H, params={"replace": "false"},
            files={"file": ("高一数学-上.md", cut.encode("utf-8"), "text/markdown")},
        )
        res3 = r.json()
        check("裁剪版重传建点 0（已有章复用）", res3.get("nodes_created") == 0,
              f"created={res3.get('nodes_created')}")

        print("\n== 4) 清理 ==")
        r = await c.delete(API + "/courses/" + TEST_ID, headers=H)
        check("删除临时课", r.status_code in (200, 204), f"status={r.status_code}")
        tb_asset = ROOT / "packs" / "_textbook" / (TEST_ID + ".json")
        if tb_asset.is_file():
            tb_asset.unlink()
        updir = ROOT / "backend" / "static" / "uploads" / TEST_ID
        if updir.is_dir():
            shutil.rmtree(updir)
        check("教材资产与上传目录已清", not tb_asset.exists() and not updir.exists())

    print(f"\n===== 通过 {PASS} 项，失败 {FAIL} 项 =====")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    asyncio.run(main())