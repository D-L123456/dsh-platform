import asyncio
from app.core.database import engine
from sqlalchemy import text
async def main():
    c = await engine.connect()
    r = await c.execute(text("SELECT id, name, level FROM tasks ORDER BY id"))
    for row in r.fetchall():
        print(f"  {row[0]:4s}  L{row[2]}  {row[1]}")
    await c.close()
asyncio.run(main())