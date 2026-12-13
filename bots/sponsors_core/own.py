"""Own-спонсоры и own-заказы: единый слой для всех ботов пула.

Две общие БД в data/:
  - own_sponsors.db — обязательные подписки (гейт перед целевым действием)
  - own_orders.db   — заказы на подписки (/add URL --limit N), продажа трафика

Боты НЕ пишут SQL сами — только вызывают функции этого модуля.
Награды и users-таблица остаются на стороне бота (разные per bot).
"""
import asyncio
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

logger = logging.getLogger("sponsors.own")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SPONSORS_DB = str(DATA_DIR / "own_sponsors.db")
ORDERS_DB = str(DATA_DIR / "own_orders.db")

# Override with env for local development
import os
SPONSORS_DB = os.getenv("OWN_SPONSORS_DB_PATH", "bots/data/own_sponsors.db")
ORDERS_DB = os.getenv("OWN_ORDERS_DB_PATH", "bots/data/own_orders.db")

SPONSOR_HOLD_SECONDS = 86400  # hold -> confirmed через 24ч


def _conn(path):
    return aiosqlite.connect(path)


async def _connect(path):
    db = await _conn(path)
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA busy_timeout=5000")
    return db


@asynccontextmanager
async def _session(path):
    """Connection с PRAGMA + гарантированным close.
    ВАЖНО: нельзя `async with _session()` — aiosqlite Connection
    уже запущен после await, повторный __aenter__ падает с
    'threads can only be started once'."""
    db = await _connect(path)
    try:
        yield db
    finally:
        await db.close()


def is_channel_id(value) -> bool:
    """True для числовых chat_id (канал/группа), False для @username/ботов."""
    s = str(value or "").strip()
    if s.startswith("-"):
        s = s[1:]
    return s.isdigit() and len(s) > 0


# ========== INIT / LOAD ==========

async def init_dbs():
    """Создаёт схемы обеих общих БД (идемпотентно)."""
    async with _session(SPONSORS_DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS own_sponsors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sponsor_type TEXT NOT NULL DEFAULT 'channel',
                title TEXT NOT NULL DEFAULT 'Кликни',
                url TEXT NOT NULL,
                chat_id TEXT DEFAULT '',
                check_required INTEGER NOT NULL DEFAULT 1,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at INTEGER NOT NULL DEFAULT 0,
                added_by INTEGER NOT NULL DEFAULT 0,
                task_id INTEGER NOT NULL DEFAULT 0,
                target INTEGER NOT NULL DEFAULT 0
            )
        """)
        # миграции колонок для старых БД
        cur = await db.execute("PRAGMA table_info(own_sponsors)")
        cols = {r[1] for r in await cur.fetchall()}
        for col, ddl in (("task_id", "ALTER TABLE own_sponsors ADD COLUMN task_id INTEGER DEFAULT 0"),
                         ("target", "ALTER TABLE own_sponsors ADD COLUMN target INTEGER DEFAULT 0"),
                         ("disabled_bots", "ALTER TABLE own_sponsors ADD COLUMN disabled_bots TEXT DEFAULT ''")):
            if col not in cols:
                await db.execute(ddl)
        await db.commit()
    async with _session(ORDERS_DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS own_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sponsor_type TEXT NOT NULL DEFAULT 'channel',
                title TEXT NOT NULL DEFAULT 'Кликни',
                url TEXT NOT NULL,
                chat_id TEXT DEFAULT '',
                check_required INTEGER NOT NULL DEFAULT 1,
                target INTEGER NOT NULL,
                price REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active',
                created_at INTEGER NOT NULL DEFAULT 0,
                added_by INTEGER NOT NULL DEFAULT 0,
                completed_at INTEGER NOT NULL DEFAULT 0
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS own_order_subs (
                order_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                bot TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'held',
                held_at INTEGER NOT NULL DEFAULT 0,
                confirmed_at INTEGER NOT NULL DEFAULT 0,
                rewarded_miner INTEGER NOT NULL DEFAULT 0,
                rewarded_hearts INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (order_id, user_id)
            )
        """)
        await db.commit()
    async with _session(SPONSORS_DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS own_user_subs (
                bot_name TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                channel_id TEXT NOT NULL,
                subscribed INTEGER NOT NULL DEFAULT 0,
                updated_at INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (bot_name, user_id, channel_id)
            )
        """)
        await db.execute("CREATE INDEX IF NOT EXISTS idx_own_user_subs_bot ON own_user_subs(bot_name, subscribed)")
        await db.commit()


def _bot_disabled(disabled_csv: str, bot_name: str | None) -> bool:
    return bool(bot_name) and bot_name in {b for b in (disabled_csv or "").split(",") if b}


async def load_sponsors(bot_name: str | None = None) -> list[dict]:
    """Включённые own-спонсоры -> формат CHANNELS ботов.
    bot_name — исключает спонсоры, отключённые для этого бота (disabled_bots)."""
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute(
                "SELECT sponsor_type, title, url, chat_id, check_required, task_id, target, disabled_bots "
                "FROM own_sponsors WHERE enabled=1 ORDER BY id")
            rows = await cur.fetchall()
        return [
            {"chat_id": r[3], "name": r[1], "url": r[2], "check": bool(r[4]),
             "task_id": r[5] or 0, "target": r[6] or 0, "sponsor_type": r[0]}
            for r in rows if not _bot_disabled(r[7], bot_name)
        ]
    except Exception as e:
        logger.exception("load_sponsors failed: %s", e)
        return []


async def load_orders() -> list[dict]:
    """Активные заказы со свободными слотами -> формат ORDER_CHANNELS."""
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute("""
                SELECT id, title, url, chat_id, check_required
                FROM own_orders
                WHERE status='active'
                  AND (SELECT COUNT(*) FROM own_order_subs s
                       WHERE s.order_id = own_orders.id AND s.status IN ('held','confirmed'))
                      < target
                ORDER BY id
            """)
            rows = await cur.fetchall()
        return [
            {"chat_id": r[3], "name": r[1], "url": r[2], "check": bool(r[4]), "order_id": r[0]}
            for r in rows
        ]
    except Exception as e:
        logger.exception("load_orders failed: %s", e)
        return []


async def load_all(bot_name: str | None = None) -> tuple[list, list]:
    return await load_sponsors(bot_name), await load_orders()


# ========== ПРОВЕРКА ПОДПИСОК (нужен bot для get_chat_member) ==========

async def check_subscriptions_detail(bot, user_id: int, channels: list,
                                     timeout: float = 5.0) -> tuple[bool, list, list]:
    """(all_ok, unsubscribed_channels, checked_chat_ids) — check + отписанные + проверенные."""
    unsub = []
    checked = []
    for ch in channels:
        if not ch.get("check", True) or not is_channel_id(ch.get("chat_id")):
            continue
        try:
            member = await asyncio.wait_for(
                bot.get_chat_member(chat_id=int(ch["chat_id"]), user_id=user_id),
                timeout=timeout)
            checked.append(str(ch["chat_id"]))
            if member.status not in ("member", "administrator", "creator"):
                unsub.append(ch)
        except Exception:
            continue  # ошибка проверки — не считаем отпиской
    return not unsub, unsub, checked


async def check_subscriptions(bot, user_id: int, channels: list,
                              timeout: float = 5.0) -> tuple[bool, int]:
    """(all_ok, unsub_count) по проверяемым каналам (check=True, валидный chat_id)."""
    ok, unsub, _ = await check_subscriptions_detail(bot, user_id, channels, timeout)
    return ok, len(unsub)


async def record_subs(bot_name: str, user_id: int, checked: list, unsubscribed: list) -> None:
    """Персистит текущий статус подписок юзера по own-каналам (per-bot)."""
    try:
        unsub_ids = {str(ch.get("chat_id")) for ch in unsubscribed}
        now = int(time.time())
        async with _session(SPONSORS_DB) as db:
            for cid in checked:
                await db.execute(
                    "INSERT INTO own_user_subs (bot_name, user_id, channel_id, subscribed, updated_at) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(bot_name, user_id, channel_id) DO UPDATE SET "
                    "subscribed=excluded.subscribed, updated_at=excluded.updated_at",
                    (bot_name, user_id, cid, 0 if cid in unsub_ids else 1, now))
            await db.commit()
    except Exception as e:
        logger.exception("record_subs failed: %s", e)


async def own_user_counts(bot_name: str) -> dict:
    """{user_id: subscribed_channels} — текущие own-подписки по юзерам."""
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute(
                "SELECT user_id, COUNT(*) FROM own_user_subs "
                "WHERE bot_name = ? AND subscribed = 1 GROUP BY user_id", (bot_name,))
            return {uid: cnt for uid, cnt in await cur.fetchall()}
    except Exception as e:
        logger.exception("own_user_counts failed: %s", e)
        return {}


async def own_metrics(bot_name: str) -> dict:
    """Текущие own-метрики: subs — всего подписок на каналы, unique — юзеров."""
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT user_id) FROM own_user_subs "
                "WHERE bot_name = ? AND subscribed = 1", (bot_name,))
            subs, unique = await cur.fetchone()
        return {"subs": subs or 0, "unique": unique or 0}
    except Exception as e:
        logger.exception("own_metrics failed: %s", e)
        return {"subs": 0, "unique": 0}


async def get_unsubscribed(bot, user_id: int, channels: list) -> list:
    """Каналы, на которые юзер НЕ подписан (только проверяемые)."""
    out = []
    for ch in channels:
        if not ch.get("check", True) or not is_channel_id(ch.get("chat_id")):
            continue
        try:
            member = await bot.get_chat_member(chat_id=int(ch["chat_id"]), user_id=user_id)
            if member.status not in ("member", "administrator", "creator"):
                out.append(ch)
        except Exception:
            pass
    return out


async def subscribed_ids(bot, user_id: int, channels: list) -> set:
    """Множество chat_id каналов, на которые юзер сейчас подписан."""
    out = set()
    for ch in channels:
        cid = ch.get("chat_id")
        if ch.get("check", True) and is_channel_id(cid):
            try:
                member = await bot.get_chat_member(chat_id=int(cid), user_id=user_id)
                if member.status in ("member", "administrator", "creator"):
                    out.add(cid)
            except Exception:
                pass
        elif not ch.get("check", True):
            out.add(cid)  # доверие: check=0 считается подписанным
    return out


# ========== ЗАКАЗЫ: слоты / холды / штраф ==========

async def order_sub_status(order_id: int, user_id: int):
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute(
                "SELECT status FROM own_order_subs WHERE order_id=? AND user_id=?",
                (order_id, user_id))
            row = await cur.fetchone()
        return row[0] if row else None
    except Exception:
        return None


async def user_order_rows(user_id: int) -> list:
    """(order_id, chat_id, check_required, status) всех заказов юзера."""
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute("""
                SELECT s.order_id, o.chat_id, o.check_required, s.status
                FROM own_order_subs s JOIN own_orders o ON o.id = s.order_id
                WHERE s.user_id=? AND o.status='active'
            """, (user_id,))
            return await cur.fetchall()
    except Exception:
        return []


async def check_order_violation(bot, user_id: int) -> bool:
    """True — юзер отписался от канала активного заказа, по которому был слот.
    Штраф назначается ботом; здесь только факт нарушения."""
    rows = await user_order_rows(user_id)
    for _oid, chat_id, check, _st in rows:
        if not check:
            continue
        try:
            if is_channel_id(chat_id):
                member = await bot.get_chat_member(int(chat_id), user_id)
            else:
                member = await bot.get_chat_member(str(chat_id), user_id)
            if member.status not in ("member", "administrator", "creator"):
                return True
        except Exception:
            continue
    return False


async def sync_order_holds(bot, user_id: int, subscribed: set, order_channels: list, bot_name: str):
    """Резервирует слот (held) под каждый активный заказ, на который юзер подписан.
    Атомарно с проверкой capacity — параллельный бот пула не переполнит target."""
    if not order_channels or not subscribed:
        return
    now = int(time.time())
    for ch in order_channels:
        oid = ch.get("order_id")
        if not oid or ch.get("chat_id") not in subscribed:
            continue
        try:
            st = await order_sub_status(oid, user_id)
            if st in ("held", "confirmed"):
                continue
            async with _session(ORDERS_DB) as db:
                if st == "released":
                    await db.execute("""
                        UPDATE own_order_subs
                        SET status='held', held_at=?, bot=?
                        WHERE order_id=? AND user_id=? AND status='released'
                          AND (SELECT status FROM own_orders WHERE id=?) = 'active'
                          AND (SELECT COUNT(*) FROM own_order_subs s
                               WHERE s.order_id=? AND s.status IN ('held','confirmed'))
                             < (SELECT target FROM own_orders WHERE id=?)
                    """, (now, bot_name, oid, user_id, oid, oid, oid))
                else:
                    await db.execute("""
                        INSERT OR IGNORE INTO own_order_subs (order_id, user_id, bot, status, held_at)
                        SELECT ?, ?, ?, 'held', ?
                        WHERE (SELECT status FROM own_orders WHERE id=?) = 'active'
                          AND (SELECT COUNT(*) FROM own_order_subs s
                               WHERE s.order_id=? AND s.status IN ('held','confirmed'))
                             < (SELECT target FROM own_orders WHERE id=?)
                    """, (oid, user_id, bot_name, now, oid, oid, oid))
                await db.commit()
        except Exception:
            continue


async def process_order_holds(bot, user_id: int, now: int) -> bool:
    """Холд заказов одного юзера: отписка до hold → released,
    hold 24ч → confirmed, confirmed>=target → заказ completed.
    True — заказ закрылся в этом проходе."""
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute("""
                SELECT s.order_id, s.held_at, o.chat_id, o.check_required
                FROM own_order_subs s JOIN own_orders o ON o.id = s.order_id
                WHERE s.user_id=? AND s.status='held'
            """, (user_id,))
            rows = await cur.fetchall()
    except Exception:
        return False
    closed = False
    for oid, held_at, chat_id, check in rows:
        try:
            subscribed_now = True
            if check and is_channel_id(chat_id):
                try:
                    member = await bot.get_chat_member(int(chat_id), user_id)
                    subscribed_now = member.status in ("member", "administrator", "creator")
                except Exception:
                    subscribed_now = True  # не можем проверить — не отпускаем
            async with _session(ORDERS_DB) as db:
                if not subscribed_now:
                    await db.execute(
                        "UPDATE own_order_subs SET status='released' "
                        "WHERE order_id=? AND user_id=? AND status='held'",
                        (oid, user_id))
                    await db.commit()
                    continue
                if now - (held_at or 0) < SPONSOR_HOLD_SECONDS:
                    continue
                await db.execute(
                    "UPDATE own_order_subs SET status='confirmed', confirmed_at=? "
                    "WHERE order_id=? AND user_id=? AND status='held'",
                    (now, oid, user_id))
                await db.execute("""
                    UPDATE own_orders SET status='completed', completed_at=?
                    WHERE id=? AND status='active'
                      AND (SELECT COUNT(*) FROM own_order_subs s
                           WHERE s.order_id=? AND s.status='confirmed') >= target
                """, (now, oid, oid))
                cur = await db.execute("SELECT status FROM own_orders WHERE id=?", (oid,))
                orow = await cur.fetchone()
                await db.commit()
                if orow and orow[0] == "completed":
                    closed = True
        except Exception:
            continue
    return closed


async def held_user_ids() -> list[int]:
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute(
                "SELECT DISTINCT user_id FROM own_order_subs WHERE status='held'")
            return [r[0] for r in await cur.fetchall()]
    except Exception:
        return []


async def pending_order_rewards(bot_name: str) -> list[tuple[int, int, int]]:
    """(order_id, user_id, bot) подписки held/confirmed без флага награды для bot_name.
    Награду выдаёт бот через свой reward callback."""
    col = f"rewarded_{bot_name}"
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute(f"""
                SELECT order_id, user_id, bot FROM own_order_subs
                WHERE bot=? AND status IN ('held','confirmed') AND {col}=0
            """, (bot_name,))
            return await cur.fetchall()
    except Exception:
        return []


async def mark_order_rewarded(order_id: int, user_id: int, bot_name: str):
    col = f"rewarded_{bot_name}"
    try:
        async with _session(ORDERS_DB) as db:
            await db.execute(
                f"UPDATE own_order_subs SET {col}=1 WHERE order_id=? AND user_id=? AND {col}=0",
                (order_id, user_id))
            await db.commit()
    except Exception:
        pass


# ========== ADMIN CRUD ==========

async def find_sponsor_by_url_or_chat(url: str, chat_id: str):
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute(
                "SELECT id FROM own_sponsors WHERE url=? OR chat_id=? ORDER BY id LIMIT 1",
                (url, chat_id))
            row = await cur.fetchone()
        return row[0] if row else None
    except Exception:
        return None


async def sponsor_row_by_url_or_chat(url: str, chat_id: str):
    """Полная строка own_sponsor -> (sponsor_type,title,url,chat_id,check_required,enabled) или None."""
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute(
                "SELECT sponsor_type, title, url, chat_id, check_required, enabled "
                "FROM own_sponsors WHERE url=? OR chat_id=? ORDER BY id LIMIT 1",
                (url, chat_id))
            return await cur.fetchone()
    except Exception:
        return None


async def add_sponsor(sponsor_type, title, url, chat_id, check_required,
                      added_by, task_id=0, target=0):
    async with _session(SPONSORS_DB) as db:
        await db.execute(
            "INSERT INTO own_sponsors (sponsor_type, title, url, chat_id, check_required, "
            "enabled, created_at, added_by, task_id, target) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
            (sponsor_type, title, url, chat_id, check_required, int(time.time()),
             added_by, task_id, target))
        await db.commit()


async def del_sponsor(sid: int):
    async with _session(SPONSORS_DB) as db:
        await db.execute("DELETE FROM own_sponsors WHERE id=?", (sid,))
        await db.commit()


async def set_sponsor_enabled(sid: int, enabled: int):
    async with _session(SPONSORS_DB) as db:
        await db.execute("UPDATE own_sponsors SET enabled=? WHERE id=?", (enabled, sid))
        await db.commit()


async def sponsor_by_id(sid: int):
    """Строка спонсора -> dict или None."""
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute(
                "SELECT id, sponsor_type, title, url, chat_id, check_required, enabled, "
                "task_id, target, created_at, added_by, disabled_bots FROM own_sponsors WHERE id=?", (sid,))
            r = await cur.fetchone()
        if not r:
            return None
        return {"id": r[0], "type": r[1], "title": r[2], "url": r[3], "chat_id": r[4],
                "check": r[5], "enabled": r[6], "task_id": r[7], "target": r[8],
                "created_at": r[9], "added_by": r[10], "disabled_bots": r[11] or ""}
    except Exception:
        return None


_SPONSOR_FIELDS = {"sponsor_type", "title", "url", "chat_id", "check_required",
                   "enabled", "task_id", "target", "disabled_bots"}


async def update_sponsor_field(sid: int, field: str, value):
    """Точечное обновление поля own_sponsor (белый список полей)."""
    if field not in _SPONSOR_FIELDS:
        return
    try:
        async with _session(SPONSORS_DB) as db:
            await db.execute(f"UPDATE own_sponsors SET {field}=? WHERE id=?", (value, sid))
            await db.commit()
    except Exception:
        pass


async def set_bot_disabled(sid: int, bot_name: str, disabled: bool):
    """Включить/выключить own-спонсор для конкретного бота (per-bot, не трогает enabled)."""
    sp = await sponsor_by_id(sid)
    if not sp:
        return
    bots = {b for b in (sp.get("disabled_bots") or "").split(",") if b}
    if disabled:
        bots.add(bot_name)
    else:
        bots.discard(bot_name)
    await update_sponsor_field(sid, "disabled_bots", ",".join(sorted(bots)))


async def sponsor_exists(sid: int) -> bool:
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute("SELECT 1 FROM own_sponsors WHERE id=?", (sid,))
            return await cur.fetchone() is not None
    except Exception:
        return False


async def sponsor_counts():
    """(enabled, disabled, check_required_enabled)."""
    try:
        async with _session(SPONSORS_DB) as db:
            e = (await (await db.execute(
                "SELECT COUNT(*) FROM own_sponsors WHERE enabled=1")).fetchone())[0]
            d = (await (await db.execute(
                "SELECT COUNT(*) FROM own_sponsors WHERE enabled=0")).fetchone())[0]
            c = (await (await db.execute(
                "SELECT COUNT(*) FROM own_sponsors WHERE check_required=1 AND enabled=1")).fetchone())[0]
        return e, d, c
    except Exception:
        return 0, 0, 0


async def add_order(sponsor_type, title, url, chat_id, check_required, target, added_by):
    async with _session(ORDERS_DB) as db:
        await db.execute(
            "INSERT INTO own_orders (sponsor_type, title, url, chat_id, check_required, "
            "target, price, created_at, added_by) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)",
            (sponsor_type, title, url, chat_id, check_required, target,
             int(time.time()), added_by))
        await db.commit()


async def order_status(oid: int):
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute("SELECT status FROM own_orders WHERE id=?", (oid,))
            row = await cur.fetchone()
        return row[0] if row else None
    except Exception:
        return None


async def set_order_status(oid: int, status: str):
    async with _session(ORDERS_DB) as db:
        if status == "completed":
            await db.execute(
                "UPDATE own_orders SET status=?, completed_at=? WHERE id=?",
                (status, int(time.time()), oid))
        else:
            await db.execute("UPDATE own_orders SET status=? WHERE id=?", (status, oid))
        await db.commit()


async def del_order(oid: int):
    async with _session(ORDERS_DB) as db:
        await db.execute("DELETE FROM own_order_subs WHERE order_id=?", (oid,))
        await db.execute("DELETE FROM own_orders WHERE id=?", (oid,))
        await db.commit()


async def order_detail(oid: int) -> dict | None:
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute(
                "SELECT id, title, url, chat_id, target, price, status, created_at FROM own_orders WHERE id=?",
                (oid,))
            r = await cur.fetchone()
            if not r:
                return None
            cur = await db.execute(
                "SELECT bot, status, COUNT(*) FROM own_order_subs WHERE order_id=? GROUP BY bot, status",
                (oid,))
            subs = await cur.fetchall()
        return {"id": r[0], "title": r[1], "url": r[2], "chat_id": r[3], "target": r[4],
                "price": r[5], "status": r[6], "created_at": r[7], "subs": subs}
    except Exception:
        return None


async def list_orders() -> list[dict]:
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute(
                "SELECT id, title, url, check_required, target, price, status, created_at "
                "FROM own_orders ORDER BY id")
            return [{"id": r[0], "title": r[1], "url": r[2], "check": r[3], "target": r[4],
                     "price": r[5], "status": r[6], "created_at": r[7]}
                    for r in await cur.fetchall()]
    except Exception:
        return []


async def order_sub_stats() -> list[tuple]:
    """(order_id, bot, status, count) по всем own_order_subs."""
    try:
        async with _session(ORDERS_DB) as db:
            cur = await db.execute(
                "SELECT order_id, bot, status, COUNT(*) FROM own_order_subs "
                "GROUP BY order_id, bot, status")
            return await cur.fetchall()
    except Exception:
        return []


async def list_sponsors() -> list[dict]:
    try:
        async with _session(SPONSORS_DB) as db:
            cur = await db.execute(
                "SELECT id, sponsor_type, title, url, chat_id, check_required, enabled, "
                "task_id, target, created_at, added_by, disabled_bots FROM own_sponsors ORDER BY id")
            return [{"id": r[0], "type": r[1], "title": r[2], "url": r[3], "chat_id": r[4],
                     "check": r[5], "enabled": r[6], "task_id": r[7], "target": r[8],
                     "created_at": r[9], "added_by": r[10], "disabled_bots": r[11] or ""}
                    for r in await cur.fetchall()]
    except Exception:
        return []
