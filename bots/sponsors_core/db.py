"""Общая БД спонсорского ядра: data/sponsors.db (WAL)."""
import json
import os
import aiosqlite
from pathlib import Path

from .models import SubscriptionEvent

DB_PATH = Path(os.getenv("SPONSORS_DB_PATH", "data/sponsors.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS services (
    code        TEXT PRIMARY KEY,
    name        TEXT NOT NULL DEFAULT '',
    enabled     INTEGER NOT NULL DEFAULT 1,
    api_url     TEXT DEFAULT '',
    api_key_env TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sponsors (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    source     TEXT NOT NULL,
    ext_id     TEXT DEFAULT '',
    title      TEXT NOT NULL DEFAULT '',
    url        TEXT NOT NULL,
    chat_id    TEXT DEFAULT '',
    reward     REAL DEFAULT 0,
    enabled    INTEGER DEFAULT 1,
    meta_json  TEXT DEFAULT '{}',
    updated_at TEXT DEFAULT (datetime('now')),
    UNIQUE(source, url)
);
CREATE INDEX IF NOT EXISTS idx_sponsors_chat ON sponsors(chat_id);

CREATE TABLE IF NOT EXISTS user_subscriptions (
    user_id    INTEGER NOT NULL,
    sponsor_id INTEGER NOT NULL,
    source     TEXT NOT NULL,
    bot_name   TEXT DEFAULT '',
    status     TEXT NOT NULL,             -- issued / subscribed / unsubscribed
    ext_id     TEXT DEFAULT '',           -- per-user id у сервиса (traffy assignment_id)
    revenue    REAL DEFAULT 0,
    updated_at TEXT DEFAULT (datetime('now')),
    UNIQUE(user_id, sponsor_id, bot_name)
);
CREATE INDEX IF NOT EXISTS idx_usubs_user ON user_subscriptions(user_id, bot_name);

CREATE TABLE IF NOT EXISTS subscription_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    user_id     INTEGER NOT NULL,
    sponsor_id  INTEGER,
    url         TEXT DEFAULT '',
    chat_id     TEXT DEFAULT '',
    action      TEXT NOT NULL,            -- subscribed / unsubscribed
    revenue     REAL DEFAULT 0,
    payout      REAL DEFAULT 0,
    bot_name    TEXT DEFAULT '',
    client_id   TEXT DEFAULT '',
    raw_json    TEXT DEFAULT '{}',
    created_at  TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_sevents_user ON subscription_events(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_sevents_source ON subscription_events(source, created_at);

-- Штрафы за отписку: живут в ядре, боты только проверяют флаг.
-- При subscribed-статусе по url штраф снимается автоматически (sync_penalties).
CREATE TABLE IF NOT EXISTS user_penalties (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    bot_name   TEXT NOT NULL,
    user_id    INTEGER NOT NULL,
    source     TEXT NOT NULL,
    url        TEXT DEFAULT '',
    status     TEXT NOT NULL DEFAULT 'active',  -- active / cleared
    created_at TEXT DEFAULT (datetime('now')),
    cleared_at TEXT,
    UNIQUE(bot_name, user_id, source, url)
);
CREATE INDEX IF NOT EXISTS idx_penalties_user ON user_penalties(bot_name, user_id, status);

-- Подённая статистика сервисов, у которых API отдаёт данные только за день (tgrass).
-- Накопление даёт all-time earned/subs/unsubs.
CREATE TABLE IF NOT EXISTS daily_stats (
    source      TEXT NOT NULL,
    date        TEXT NOT NULL,             -- YYYY-MM-DD (UTC)
    subs_count  INTEGER DEFAULT 0,
    unsubs_count INTEGER DEFAULT 0,
    income      REAL DEFAULT 0,
    PRIMARY KEY (source, date)
);
"""


async def connect():
    db = await aiosqlite.connect(DB_PATH)
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA busy_timeout=5000")
    return db


async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA busy_timeout=5000")
        await db.executescript(SCHEMA)
        try:
            await db.execute("ALTER TABLE user_subscriptions ADD COLUMN ext_id TEXT DEFAULT ''")
        except Exception:
            pass
        await db.commit()


async def upsert_sponsor(sp) -> int:
    """Вставить/обновить спонсора, вернуть row id. Дедуп: UNIQUE(source, url)."""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO sponsors (source, ext_id, title, url, chat_id, reward, enabled, meta_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(source, url) DO UPDATE SET
                   ext_id=excluded.ext_id, title=excluded.title, chat_id=excluded.chat_id,
                   reward=excluded.reward, enabled=excluded.enabled,
                   meta_json=excluded.meta_json, updated_at=datetime('now')""",
            (sp.source, sp.ext_id, sp.title, sp.url, sp.chat_id, sp.reward,
             1 if sp.enabled else 0, json.dumps(sp.meta or {})))
        await db.commit()
        return cur.lastrowid


async def find_sponsor_id(source: str, url: str) -> int | None:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT id FROM sponsors WHERE source = ? AND url = ?", (source, url))
        row = await cur.fetchone()
        return row[0] if row else None


async def mark_issued(bot_name: str, user_id: int, source: str, url: str, ext_id: str = "") -> None:
    """Отметить выдачу спонсора юзеру (status='issued'). Не перезаписывает
    существующий статус (subscribed/unsubscribed); при повторной выдаче
    обновляет per-user ext_id (у traffy assignment_id персональный)."""
    sponsor_id = await find_sponsor_id(source, url)
    if not sponsor_id:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO user_subscriptions
               (user_id, sponsor_id, source, bot_name, status, ext_id)
               VALUES (?, ?, ?, ?, 'issued', ?)
               ON CONFLICT(user_id, sponsor_id, bot_name)
               DO UPDATE SET ext_id=excluded.ext_id, updated_at=datetime('now')""",
            (user_id, sponsor_id, source, bot_name, ext_id))
        await db.commit()


_SPONSOR_SHOWN_DDL = """CREATE TABLE IF NOT EXISTS sponsor_shown (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    bot_name   TEXT NOT NULL,
    user_id    INTEGER NOT NULL,
    source     TEXT NOT NULL,
    url        TEXT NOT NULL,
    surface    TEXT NOT NULL,             -- tab / ad / penalty / ...
    created_at TEXT DEFAULT (datetime('now'))
)"""


async def record_shown(bot_name: str, user_id: int, source: str, url: str, surface: str) -> None:
    """Лог показа спонсора на конкретной поверхности (только статистика, не влияет на метрики)."""
    if not url:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_SPONSOR_SHOWN_DDL)
        await db.execute(
            "INSERT INTO sponsor_shown (bot_name, user_id, source, url, surface) VALUES (?, ?, ?, ?, ?)",
            (bot_name, user_id, source, url, surface))
        await db.commit()


async def record_event(ev: SubscriptionEvent) -> int:
    """Записать событие + обновить текущий статус юзера. Возвращает id события."""
    sponsor_id = ev.sponsor_row_id or await find_sponsor_id(ev.source, ev.url)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """INSERT INTO subscription_events
               (source, user_id, sponsor_id, url, chat_id, action, revenue, payout, bot_name, client_id, raw_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ev.source, ev.user_id, sponsor_id, ev.url, ev.chat_id, ev.action,
             ev.revenue, ev.payout, ev.bot_name, ev.client_id, json.dumps(ev.raw or {})))
        if sponsor_id:
            await db.execute(
                """INSERT INTO user_subscriptions (user_id, sponsor_id, source, bot_name, status, revenue, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                   ON CONFLICT(user_id, sponsor_id, bot_name) DO UPDATE SET
                       status=excluded.status,
                       revenue=CASE WHEN excluded.revenue <> 0 THEN excluded.revenue
                                    ELSE user_subscriptions.revenue END,
                       updated_at=datetime('now')""",
                (ev.user_id, sponsor_id, ev.source, ev.bot_name, ev.action, ev.revenue))
        await db.commit()
        return cur.lastrowid


async def get_penalty_metrics(bot_name: str) -> dict:
    """Получить метрики штрафов для бота: отписки, возвраты, активные штрафы.
    Считает ТОЛЬКО PIARFLOW события."""
    async with aiosqlite.connect(DB_PATH) as db:
        # Отписки PIARFLOW (всего)
        cur = await db.execute(
            """SELECT COUNT(*) FROM subscription_events 
               WHERE source = 'piarflow' AND action = 'unsubscribed' AND bot_name = ?""",
            (bot_name,)
        )
        unsubscribed_total = (await cur.fetchone())[0] or 0
        
        # Возвраты: subscribed после unsubscribed того же спонсора тем же юзером
        cur = await db.execute(
            """SELECT COUNT(*) FROM subscription_events se1
               WHERE se1.source = 'piarflow' AND se1.action = 'subscribed' AND se1.bot_name = ?
                 AND EXISTS (
                     SELECT 1 FROM subscription_events se2
                     WHERE se2.source = 'piarflow' AND se2.action = 'unsubscribed'
                       AND se2.user_id = se1.user_id AND se2.sponsor_id = se1.sponsor_id
                       AND se2.bot_name = se1.bot_name
                       AND se2.created_at < se1.created_at
                 )""",
            (bot_name,)
        )
        returned_total = (await cur.fetchone())[0] or 0
    return {
        "unsubscribed_total": unsubscribed_total,
        "returned_total": returned_total,
    }


_DAILY_STATS_DDL = """CREATE TABLE IF NOT EXISTS daily_stats (
    source      TEXT NOT NULL,
    date        TEXT NOT NULL,
    subs_count  INTEGER DEFAULT 0,
    unsubs_count INTEGER DEFAULT 0,
    income      REAL DEFAULT 0,
    PRIMARY KEY (source, date)
)"""


async def upsert_daily_stat(source: str, date: str, subs: int = 0, unsubs: int = 0, income: float = 0.0) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_DAILY_STATS_DDL)
        await db.execute(
            """INSERT INTO daily_stats (source, date, subs_count, unsubs_count, income)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(source, date) DO UPDATE SET
                   subs_count=excluded.subs_count, unsubs_count=excluded.unsubs_count, income=excluded.income""",
            (source, date, subs, unsubs, income))
        await db.commit()


async def daily_stat_dates(source: str) -> set:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_DAILY_STATS_DDL)
        cur = await db.execute("SELECT date FROM daily_stats WHERE source = ?", (source,))
        return {r[0] for r in await cur.fetchall()}


async def daily_stats_sum(source: str) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_DAILY_STATS_DDL)
        cur = await db.execute(
            "SELECT COALESCE(SUM(subs_count),0), COALESCE(SUM(unsubs_count),0), COALESCE(SUM(income),0) FROM daily_stats WHERE source = ?",
            (source,))
        row = await cur.fetchone()
    return {"subs": row[0] or 0, "unsubs": row[1] or 0, "income": row[2] or 0.0}


_LINKNI_STATE_DDL = """
CREATE TABLE IF NOT EXISTS linkni_state (
    user_id    INTEGER NOT NULL,
    bot_name   TEXT NOT NULL,
    sub_code   TEXT NOT NULL,
    last_status TEXT DEFAULT '',
    rewarded   INTEGER DEFAULT 0,
    updated_at TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, bot_name, sub_code)
);
"""


async def get_linkni_state(user_id: int, bot_name: str, sub_code: str) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_LINKNI_STATE_DDL)
        cur = await db.execute(
            "SELECT last_status, rewarded FROM linkni_state WHERE user_id=? AND bot_name=? AND sub_code=?",
            (user_id, bot_name, sub_code))
        row = await cur.fetchone()
    return {"last_status": row[0], "rewarded": bool(row[1])} if row else None


async def set_linkni_state(user_id: int, bot_name: str, sub_code: str,
                           status: str, rewarded: bool) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_LINKNI_STATE_DDL)
        await db.execute(
            """INSERT INTO linkni_state (user_id, bot_name, sub_code, last_status, rewarded, updated_at)
               VALUES (?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(user_id, bot_name, sub_code) DO UPDATE SET
                   last_status=excluded.last_status, rewarded=excluded.rewarded,
                   updated_at=excluded.updated_at""",
            (user_id, bot_name, sub_code, status, int(rewarded)))
        await db.commit()
