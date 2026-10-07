import os, time
import aiosqlite
from .config import cfg

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
  source TEXT, created_at INTEGER,
  gift_at INTEGER, tested_at INTEGER, paid_until INTEGER,
  f_test INTEGER DEFAULT 0, f_feedback INTEGER DEFAULT 0, f_final INTEGER DEFAULT 0,
  blocked INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, currency TEXT,
  charge_id TEXT, recurring INTEGER, expires_at INTEGER, created_at INTEGER
);
CREATE TABLE IF NOT EXISTS feedback(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT, created_at INTEGER
);
"""


def now() -> int:
    return int(time.time())


async def connect() -> aiosqlite.Connection:
    os.makedirs(os.path.dirname(cfg.db_path) or ".", exist_ok=True)
    db = await aiosqlite.connect(cfg.db_path)
    db.row_factory = aiosqlite.Row
    await db.executescript(SCHEMA)
    await db.commit()
    return db


async def upsert_user(db, u, source: str | None):
    await db.execute(
        "INSERT INTO users(id, username, first_name, source, created_at) VALUES(?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET username=excluded.username, first_name=excluded.first_name, blocked=0",
        (u.id, u.username, u.first_name, source or "direct", now()))
    await db.commit()


async def mark(db, user_id: int, field: str, value=None):
    assert field in {"gift_at", "tested_at", "paid_until", "f_test", "f_feedback", "f_final", "blocked"}
    await db.execute(f"UPDATE users SET {field}=? WHERE id=?", (now() if value is None else value, user_id))
    await db.commit()


async def get_user(db, user_id: int):
    cur = await db.execute("SELECT * FROM users WHERE id=?", (user_id,))
    return await cur.fetchone()


async def add_payment(db, user_id, amount, currency, charge_id, recurring, expires_at):
    await db.execute("INSERT INTO payments(user_id, amount, currency, charge_id, recurring, expires_at, created_at) VALUES(?,?,?,?,?,?,?)",
                     (user_id, amount, currency, charge_id, int(bool(recurring)), expires_at, now()))
    await db.commit()


async def add_feedback(db, user_id, text):
    await db.execute("INSERT INTO feedback(user_id, text, created_at) VALUES(?,?,?)", (user_id, text, now()))
    await db.commit()


async def stats(db) -> dict:
    q = lambda sql: db.execute(sql)
    out = {}
    for key, sql in {
        "users": "SELECT COUNT(*) FROM users",
        "gift": "SELECT COUNT(*) FROM users WHERE gift_at IS NOT NULL",
        "tested": "SELECT COUNT(*) FROM users WHERE tested_at IS NOT NULL",
        "paid_now": f"SELECT COUNT(*) FROM users WHERE paid_until > {now()}",
        "payments": "SELECT COUNT(*) FROM payments",
        "stars": "SELECT COALESCE(SUM(amount),0) FROM payments WHERE currency='XTR'",
        "blocked": "SELECT COUNT(*) FROM users WHERE blocked=1",
    }.items():
        out[key] = (await (await q(sql)).fetchone())[0]
    cur = await db.execute("SELECT source, COUNT(*) c, SUM(gift_at IS NOT NULL) g, SUM(tested_at IS NOT NULL) t, "
                           "SUM(paid_until IS NOT NULL) p FROM users GROUP BY source ORDER BY c DESC LIMIT 20")
    out["by_source"] = [dict(r) for r in await cur.fetchall()]
    return out
