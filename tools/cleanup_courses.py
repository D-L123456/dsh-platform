"""课程清理：只保留四门成品课，其余课程先全量备份再移除。

用法::

    python tools/cleanup_courses.py            # dry-run，只打印清单
    python tools/cleanup_courses.py --apply   # 备份 + 落库删除 + 文件归档

备份目录: D:/DSH/_backup/20261113-course-cleanup/
  - db/<table>.json     相关表全量快照（删除前）
  - packs/              被删课程的 yaml / .bak
  - _textbook/          被删课程的数字教材资产
  - materials/          被删课程的教材原件与 OCR/向量缓存
删除后想恢复：把文件拷回原位置，并把 db/*.json 里的记录插回表即可。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path("D:/DSH")
BACKUP = ROOT / "_backup" / "20261113-course-cleanup"
PACKS = ROOT / "packs"
TEXTBOOK = PACKS / "_textbook"
MATERIALS = ROOT / "backend" / "data" / "materials"

KEEP = ["asa", "c-xjp59n", "database", "suanfa"]
DROP = ["math", "shuxue", "math-g1", "biology-g1", "db-demo", "discrete-math"]
# 历史测试残留（courses 表里已无对应课程，但选课/教材目录还留着）
ORPHAN_PREFIX = "zz-del-"

DB_TABLES = [
    "courses",
    "course_enrollments",
    "classes",
    "course_grants",
    "course_access_requests",
]


def jdefault(o):
    if isinstance(o, datetime):
        return o.isoformat()
    return str(o)


async def db_snapshot():
    import asyncpg

    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import settings

    conn = await asyncpg.connect(
        settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    )
    out = {}
    try:
        for t in DB_TABLES:
            rows = await conn.fetch(f"select * from {t}")
            out[t] = [dict(r) for r in rows]
    finally:
        await conn.close()
    return out


async def db_delete():
    import asyncpg

    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import settings

    conn = await asyncpg.connect(
        settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    )
    summary = {}
    try:
        async with conn.transaction():
            n = await conn.fetchval(
                "select count(*) from classes where course_id = any($1::text[])", DROP
            )
            await conn.execute(
                "update classes set course_id = null where course_id = any($1::text[])", DROP
            )
            summary["classes_unbound"] = n

            n = await conn.fetchval(
                "select count(*) from course_enrollments where course_id = any($1::text[])"
                " or course_id like $2",
                DROP,
                ORPHAN_PREFIX + "%",
            )
            await conn.execute(
                "delete from course_enrollments where course_id = any($1::text[])"
                " or course_id like $2",
                DROP,
                ORPHAN_PREFIX + "%",
            )
            summary["enrollments_deleted"] = n

            # grants / access_requests 带 course_id FK，先显式删，避免不同环境级联策略差异
            for t in ("course_grants", "course_access_requests"):
                n = await conn.fetchval(
                    f"select count(*) from {t} where course_id = any($1::text[])", DROP
                )
                await conn.execute(
                    f"delete from {t} where course_id = any($1::text[])", DROP
                )
                summary[t + "_deleted"] = n

            n = await conn.fetchval(
                "select count(*) from courses where id = any($1::text[])", DROP
            )
            await conn.execute("delete from courses where id = any($1::text[])", DROP)
            summary["courses_deleted"] = n

            left = await conn.fetch("select id,name from courses order by id")
            summary["remaining"] = [dict(r) for r in left]
    finally:
        await conn.close()
    return summary


def file_plan():
    """返回 [(src, dst)]，dst 位于备份目录下。"""
    plan = []
    for cid in DROP:
        for f in sorted(PACKS.glob(f"{cid}.yaml*")):
            plan.append((f, BACKUP / "packs" / f.name))
        f = TEXTBOOK / f"{cid}.json"
        if f.exists():
            plan.append((f, BACKUP / "_textbook" / f.name))
        d = MATERIALS / cid
        if d.exists():
            plan.append((d, BACKUP / "materials" / cid))
    # 残留的 zz-* 测试目录一并归档（不属于任何现有课程）
    for d in sorted(MATERIALS.glob("zz-*")):
        plan.append((d, BACKUP / "materials" / d.name))
    for f in sorted(TEXTBOOK.glob("zz-*.json")):
        plan.append((f, BACKUP / "_textbook" / f.name))
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    plan = file_plan()
    print(f"保留: {KEEP}")
    print(f"删除: {DROP}")
    print(f"\n待归档文件/目录 {len(plan)} 项:")
    for src, dst in plan:
        size = ""
        if src.is_file():
            size = f" ({src.stat().st_size // 1024} KB)"
        elif src.is_dir():
            size = f" ({sum(1 for _ in src.rglob('*'))} entries)"
        print(f"  {src.relative_to(ROOT)}{size} -> {dst.relative_to(ROOT)}")

    snap = asyncio.run(db_snapshot())
    print("\n删除前数据库快照:")
    for t, rows in snap.items():
        print(f"  {t}: {len(rows)} 行")
    print("  courses 现状:", [(r["id"], r["name"]) for r in snap["courses"]])
    print("  待解绑班级:", sum(1 for r in snap["classes"] if r["course_id"] in DROP))
    print("  待清理选课:", sum(1 for r in snap["course_enrollments"]
                          if r["course_id"] in DROP or str(r["course_id"]).startswith(ORPHAN_PREFIX)))

    if not a.apply:
        print("\n[DRY-RUN] 未做任何修改。确认后加 --apply 执行。")
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    (BACKUP / "db").mkdir(parents=True, exist_ok=True)
    for t, rows in snap.items():
        (BACKUP / "db" / f"{t}.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2, default=jdefault), encoding="utf-8"
        )
    (BACKUP / "manifest.json").write_text(
        json.dumps(
            {"keep": KEEP, "drop": DROP, "at": datetime.now().isoformat(),
             "files": [str(s.relative_to(ROOT)) for s, _ in plan]},
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n[备份] 数据库快照写入 {BACKUP / 'db'}")

    moved = 0
    for src, dst in plan:
        if not src.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            dst = dst.with_name(dst.name + ".dup")
        shutil.move(str(src), str(dst))
        moved += 1
    print(f"[备份] 归档 {moved} 个文件/目录")

    summary = asyncio.run(db_delete())
    print("\n[落库] 清理结果:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    print("\nCOURSE_CLEANUP_OK（恢复方式见本脚本文档字符串）")


if __name__ == "__main__":
    main()
