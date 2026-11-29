import asyncio, asyncpg, hashlib

async def main():
    conn = await asyncpg.connect('postgresql://postgres:Zhai130zhai!@localhost:5432/opengauss_training')
    pwd_hash = hashlib.md5(b'test123').hexdigest()
    await conn.execute("UPDATE users SET password_hash = $1 WHERE username = $2", pwd_hash, 'tester')
    print(f"Updated hash: {pwd_hash}")
    
    row = await conn.fetchrow("SELECT id, name, progress FROM users WHERE username = $1", 'tester')
    if row:
        print(f"User: id={row['id']}, name={row['name']}, progress={row['progress']}%")
    else:
        print("User not found!")
    await conn.close()

asyncio.run(main())