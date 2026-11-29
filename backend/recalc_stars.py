import asyncio, asyncpg

TASK_REWARDS = {
    '1.1': 70, '1.2': 75, '1.3': 100, '1.4': 105,
    '2.1': 120, '2.2': 125, '2.3': 125,
    '3.1': 150, '3.2': 150, '3.3': 150, '3.4': 155,
    '4.1': 190, '4.2': 190,
    '5.1': 250, '5.2': 250,
}

async def main():
    conn = await asyncpg.connect('postgresql://postgres:Zhai130zhai!@localhost:5432/opengauss_training')

    rows = await conn.fetch(
        "SELECT u.id, u.name, u.stars as current_stars FROM users u WHERE u.role = 'student' ORDER BY u.id"
    )

    for row in rows:
        uid = row['id']
        current_stars = row['current_stars'] or 0

        completed = await conn.fetch(
            "SELECT task_id FROM user_tasks WHERE user_id = $1 AND is_correct = true", uid
        )
        completed_ids = [r['task_id'] for r in completed]

        earned = sum(TASK_REWARDS.get(tid, 100) for tid in completed_ids)

        if earned != current_stars:
            await conn.execute("UPDATE users SET stars = $1 WHERE id = $2", earned, uid)
            print(f"User {uid} ({row['name']}): {current_stars} -> {earned} ({len(completed_ids)} tasks)")
        else:
            print(f"User {uid} ({row['name']}): OK ({earned})")

    await conn.close()

asyncio.run(main())