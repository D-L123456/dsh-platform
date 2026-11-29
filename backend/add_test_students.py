import asyncio
import hashlib
import random
from app.core.database import engine
from sqlalchemy import text

def md5(s):
    return hashlib.md5(s.encode()).hexdigest()

STUDENTS = [
    ("stu_zhao", "赵明", 85, 12, 45, 8, 7),
    ("stu_qian", "钱芳", 72, 10, 38, 6, 5),
    ("stu_sun",  "孙伟", 58, 8, 28, 12, 4),
    ("stu_li",   "李娜", 45, 6, 20, 3, 3),
    ("stu_zhou", "周强", 33, 4, 14, 1, 2),
    ("stu_wu",   "吴静", 92, 13, 52, 15, 10),
    ("stu_zheng","郑磊", 20, 3, 8, 0, 1),
    ("stu_wang2","王丽", 67, 9, 32, 9, 6),
    ("stu_feng", "冯涛", 13, 1, 5, 0, 1),
    ("stu_chen", "陈雪", 50, 7, 24, 5, 4),
]

async def main():
    async with engine.connect() as conn:
        r = await conn.execute(text("SELECT id, teacher_id FROM classes WHERE code = 'OHRKOS'"))
        row = r.fetchone()
        if not row:
            print("Class OHRKOS not found!")
            return
        class_id, teacher_id = row
        print(f"Class ID: {class_id}, Teacher: {teacher_id}")

        for username, name, progress, stars, sql_exec, completed_tasks, consec_days in STUDENTS:
            r = await conn.execute(text("SELECT id FROM users WHERE username = :u"), {"u": username})
            existing = r.fetchone()
            if existing:
                uid = existing[0]
                print(f"  {username} exists (id={uid}), updating...")
                await conn.execute(text(
                    "UPDATE users SET progress=:p, stars=:s, sql_exec_count=:sq, consecutive_days=:d WHERE id=:id"
                ), {"p": progress, "s": stars, "sq": sql_exec, "d": consec_days, "id": uid})
            else:
                print(f"  Creating {username} ({name})...")
                r = await conn.execute(text(
                    "INSERT INTO users (username, name, password_hash, role, progress, stars, sql_exec_count, consecutive_days, direction) "
                    "VALUES (:u, :n, :pw, 'student', :p, :s, :sq, :d, '数据库开发') RETURNING id"
                ), {"u": username, "n": name, "pw": md5("123456"), "p": progress, "s": stars, "sq": sql_exec, "d": consec_days})
                uid = r.fetchone()[0]

            r = await conn.execute(text(
                "SELECT id FROM class_members WHERE class_id=:c AND user_id=:u"
            ), {"c": class_id, "u": uid})
            if not r.fetchone():
                await conn.execute(text(
                    "INSERT INTO class_members (class_id, user_id) VALUES (:c, :u)"
                ), {"c": class_id, "u": uid})
                print(f"    Joined class")

            r = await conn.execute(text("SELECT id FROM tasks"))
            all_tasks = [row[0] for row in r.fetchall()]
            random.seed(hash(username))
            done_tasks = random.sample(all_tasks, min(completed_tasks, len(all_tasks)))
            for tid in done_tasks:
                r = await conn.execute(text(
                    "SELECT id FROM user_tasks WHERE user_id=:u AND task_id=:t"
                ), {"u": uid, "t": tid})
                if not r.fetchone():
                    await conn.execute(text(
                        "INSERT INTO user_tasks (user_id, task_id, sql_code, is_correct) VALUES (:u, :t, 'SELECT 1', true)"
                    ), {"u": uid, "t": tid})

        await conn.commit()
        print("\nDone! 10 students added to class OHRKOS with varied progress.")

asyncio.run(main())