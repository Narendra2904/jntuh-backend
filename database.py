import json

import aiosqlite

DB_PATH = "results.db"

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS results_v2 (
            hall_ticket TEXT PRIMARY KEY,
            version TEXT,
            data TEXT
        )
        """)
        await db.commit()


async def get_result_from_db(htno: str, version: str):
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT data FROM results_v2 WHERE hall_ticket = ? AND version = ?",
            (htno, version)
        )
        row = await cursor.fetchone()
        return None if not row else row[0]


async def save_result_to_db(htno: str, version: str, data):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR REPLACE INTO results_v2 VALUES (?, ?, ?)",
            (htno, version, json.dumps(data))
        )
        await db.commit()
