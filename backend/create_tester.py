import asyncio
import asyncpg
import hashlib
from datetime import datetime, timezone

async def main():
    conn = await asyncpg.connect('postgresql://postgres:Zhai130zhai!@localhost:5432/opengauss_training')

    # Get all task IDs
    tasks = await conn.fetch('SELECT id FROM tasks ORDER BY level, id')
    task_ids = [t['id'] for t in tasks]
    total = len(task_ids)
    print(f"Total tasks: {total}, IDs: {task_ids}")

    # Create test user: tester / test123
    username = 'tester'
    password = 'test123'
    name = '测试达人'
    pwd_hash = hashlib.sha256(password.encode()).hexdigest()

    # Check if user exists
    existing = await conn.fetchrow("SELECT id FROM users WHERE username = $1", username)
    if existing:
        user_id = existing['id']
        print(f"User already exists: id={user_id}")
        # Clean old data
        await conn.execute("DELETE FROM user_tasks WHERE user_id = $1", user_id)
        await conn.execute("DELETE FROM user_achievements WHERE user_id = $1", user_id)
    else:
        row = await conn.fetchrow(
            "INSERT INTO users (username, password_hash, name, role, progress, stars, consecutive_days, total_study_time, direction) VALUES ($1, $2, $3, 'student', 0, 4, 7, 360, '数据库开发') RETURNING id",
            username, pwd_hash, name
        )
        user_id = row['id']
        print(f"Created user: id={user_id}")

    # Complete 80% of tasks (11 out of 14)
    complete_count = 11
    now = datetime.now()
    for i, tid in enumerate(task_ids[:complete_count]):
        await conn.execute(
            "INSERT INTO user_tasks (user_id, task_id, is_correct, completed_at) VALUES ($1, $2, true, $3) ON CONFLICT DO NOTHING",
            user_id, tid, now
        )

    # Update user progress
    pct = round(complete_count / total * 100)
    await conn.execute(
        "UPDATE users SET progress = $1, stars = 4, consecutive_days = 7, total_study_time = 360, sql_exec_count = 85 WHERE id = $2",
        pct, user_id
    )

    print(f"Completed {complete_count}/{total} tasks, progress={pct}%")
    print(f"Login: username={username}, password={password}")
    print(f"User ID: {user_id}")

    await conn.close()

asyncio.run(main())