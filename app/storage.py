import aiosqlite
from typing import List, Dict

async def init_db(path: str):
    async with aiosqlite.connect(path) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS access_users (
                user_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, role)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS pending_invites (
                invite_link TEXT PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

async def upsert_user(path: str, user_id: int, role: str, status: str):
    async with aiosqlite.connect(path) as db:
        await db.execute(
            """INSERT INTO access_users(user_id, role, status)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id, role) DO UPDATE SET status=excluded.status""",
            (user_id, role, status)
        )
        await db.commit()

async def remove_user(path: str, user_id: int, role: str):
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "UPDATE access_users SET status='revoked' WHERE user_id=? AND role=?",
            (user_id, role)
        )
        await db.execute(
            "DELETE FROM pending_invites WHERE user_id=? AND role=?",
            (user_id, role)
        )
        await db.commit()

async def save_invite(path: str, invite_link: str, chat_id: int, user_id: int, role: str):
    async with aiosqlite.connect(path) as db:
        await db.execute(
            """INSERT OR REPLACE INTO pending_invites(invite_link, chat_id, user_id, role)
               VALUES (?, ?, ?, ?)""",
            (invite_link, chat_id, user_id, role)
        )
        await db.commit()

async def consume_invite(path: str, invite_link: str, chat_id: int, user_id: int):
    async with aiosqlite.connect(path) as db:
        cur = await db.execute(
            """SELECT role FROM pending_invites
               WHERE invite_link=? AND chat_id=? AND user_id=?""",
            (invite_link, chat_id, user_id)
        )
        row = await cur.fetchone()
        if not row:
            return None
        await db.execute("DELETE FROM pending_invites WHERE invite_link=?", (invite_link,))
        await db.commit()
        return row[0]

async def list_users(path: str) -> List[Dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT user_id, role, status, created_at FROM access_users ORDER BY created_at DESC"
        )
        rows = await cur.fetchall()
        return [dict(row) for row in rows]

async def get_user(path: str, user_id: int, role: str):
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT * FROM access_users WHERE user_id=? AND role=?",
            (user_id, role)
        )
        row = await cur.fetchone()
        return dict(row) if row else None
