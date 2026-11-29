import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.base import User
from app.services.ability import update_user_progress


async def main():
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.role == 'student'))
        students = result.scalars().all()
        print(f"共 {len(students)} 名学生，开始重算能力值...")
        for user in students:
            progress = await update_user_progress(db, user.id)
            print(f"  {user.name}(id={user.id}): {user.progress} -> {progress}")
        await db.commit()
        print("Done!")


asyncio.run(main())