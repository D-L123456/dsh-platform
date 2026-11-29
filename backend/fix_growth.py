import asyncio, asyncpg, json

async def main():
    conn = await asyncpg.connect('postgresql://postgres:Zhai130zhai!@localhost:5432/opengauss_training')

    rows = await conn.fetch(
        "SELECT u.id, u.name, u.progress, u.growth_data FROM users u WHERE u.role = 'student'"
    )

    for row in rows:
        uid = row['id']
        progress = row['progress'] or 0
        gd = row['growth_data'] or '[]'

        try:
            growth = json.loads(gd)
        except:
            growth = []

        if not growth and progress > 0:
            completed = await conn.fetch(
                "SELECT task_id FROM user_tasks WHERE user_id = $1 AND is_correct = true ORDER BY completed_at", uid
            )
            if completed:
                step = progress / len(completed)
                growth = [round(step * (i + 1)) for i in range(len(completed))]
                await conn.execute(
                    "UPDATE users SET growth_data = $1 WHERE id = $2",
                    json.dumps(growth), uid
                )
                print(f"User {uid} ({row['name']}): growth = {growth}")
            else:
                print(f"User {uid} ({row['name']}): no completed tasks")
        else:
            print(f"User {uid} ({row['name']}): already has growth data ({len(growth)} points)")

    await conn.close()

asyncio.run(main())