import asyncio
from app.core.database import engine
from sqlalchemy import text

async def main():
    c = await engine.connect()
    r = await c.execute(text(
        "SELECT u.name, u.progress, u.stars, u.sql_exec_count, u.consecutive_days "
        "FROM class_members cm JOIN users u ON u.id=cm.user_id "
        "JOIN classes cl ON cl.id=cm.class_id WHERE cl.code='OHRKOS' ORDER BY u.progress DESC"
    ))
    for row in r.fetchall():
        print(f"  {row[0]:6s}  进度={row[1]:3d}%  星星={row[2]:2d}  SQL={row[3]:3d}  连续={row[4]}天")
    await c.close()

asyncio.run(main())