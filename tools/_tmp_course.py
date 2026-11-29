"""给临时课程登记归属（验证脚本用），跑完记得撤销：python tools/_tmp_course.py del
"""

import asyncio
import sys
import shutil
from pathlib import Path

ROOT = Path(r"D:\DSH")
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import text  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402

# 用法：python tools/_tmp_course.py [del] [course_id]
CID = sys.argv[2] if len(sys.argv) > 2 else "zz-impjob"
NAME = "导入进度测试课"


async def add():
    async with AsyncSessionLocal() as db:
        await db.execute(
            text(
                "insert into courses (id, owner_id, name, direction, status, source_path) "
                "values (:i, 24, :n, '测试', 'draft', :p) on conflict (id) do nothing"
            ),
            {"i": CID, "n": NAME, "p": f"packs/{CID}.yaml"},
        )
        await db.commit()
    print("registered", CID)


async def drop():
    async with AsyncSessionLocal() as db:
        await db.execute(text("delete from courses where id = :i"), {"i": CID})
        await db.commit()
    for p in [ROOT / "packs" / f"{CID}.yaml", ROOT / "packs" / f"{CID}.yaml.bak",
              ROOT / "packs" / "_textbook" / f"{CID}.json"]:
        if p.exists():
            p.unlink()
    d = ROOT / "backend" / "data" / "materials" / CID
    if d.exists():
        shutil.rmtree(d)
    print("cleaned", CID)


if __name__ == "__main__":
    asyncio.run(drop() if (len(sys.argv) > 1 and sys.argv[1] == "del") else add())
