"""Штрафы за отписку от спонсоров — живут в общей sponsors.db.

Боты НЕ пишут штраф сами: webhook-сервер вызывает apply_penalty при событии
unsubscribed любого сервиса. Боты проверяют is_penalized() в точках,
где блокируется целевое действие (просмотр кружков, запуск майнера и т.д.).

Снятие: sync_penalties() вызывается из SponsorIntegration.check_user_subscriptions —
как только сервис подтверждает resubscribe по url, штраф закрывается.
"""
import json
import re

import aiosqlite

from .db import DB_PATH

_OID_RE = re.compile(r'([?&])of_id=[^&]+(&|$)')


def canon_url(url: str) -> str:
    """Канонический url спонсора: выкидывает per-issue параметры (of_id у tgrass),
    чтобы дубли одного оффера схлопывались в одну кнопку/штраф."""
    return _OID_RE.sub(lambda m: m.group(1) if m.group(2) == '&' else '', url or '')


async def _conn():
    db = await aiosqlite.connect(DB_PATH)
    await db.execute("PRAGMA busy_timeout=5000")
    return db


async def apply_penalty(bot_name: str, user_id: int, source: str, url: str = "") -> None:
    """Поставить/переактивировать штраф за отписку (webhook или ручной fallback)."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO user_penalties (bot_name, user_id, source, url, status)
               VALUES (?, ?, ?, ?, 'active')
               ON CONFLICT(bot_name, user_id, source, url) DO UPDATE SET
                   status='active', cleared_at=NULL, created_at=datetime('now')""",
            (bot_name, user_id, source, url))
        await db.commit()


async def was_subscribed(bot_name: str, user_id: int, source: str, url: str) -> bool:
    """Была ли у юзера подтверждённая подписка (status='subscribed') на этот url.
    Штраф ставим только при реальном переходе subscribed->unsubscribed:
    сервисы шлют unsubscribed и за never-subscribed ссылки (flyer abort,
    протухшие офферы), за которые штрафовать нельзя."""
    if not url:
        return False
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                """SELECT 1 FROM user_subscriptions us
                   JOIN sponsors s ON s.id = us.sponsor_id
                   WHERE us.user_id = ? AND us.bot_name = ? AND us.status = 'subscribed'
                     AND s.url = ? AND s.source = ? LIMIT 1""",
                (user_id, bot_name, url, source))
            return await cur.fetchone() is not None
    except Exception:
        return False


async def is_penalized(bot_name: str, user_id: int) -> bool:
    """Есть ли у юзера хотя бы один активный штраф в этом боте."""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                "SELECT 1 FROM user_penalties WHERE bot_name = ? AND user_id = ? AND status = 'active' LIMIT 1",
                (bot_name, user_id))
            return await cur.fetchone() is not None
    except Exception:
        return False


async def active_penalties(bot_name: str, user_id: int) -> list[dict]:
    """Активные штрафы юзера: [{source, url, created_at}]."""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                """SELECT source, url, created_at FROM user_penalties
                   WHERE bot_name = ? AND user_id = ? AND status = 'active'""",
                (bot_name, user_id))
            return [{"source": r[0], "url": r[1], "created_at": r[2]} for r in await cur.fetchall()]
    except Exception:
        return []


async def clear_penalty(bot_name: str, user_id: int, url: str = "", source: str = "") -> int:
    """Снять штраф(ы). url/source пустые — снять все активные. Возвращает кол-во."""
    q = "UPDATE user_penalties SET status='cleared', cleared_at=datetime('now') WHERE bot_name=? AND user_id=? AND status='active'"
    args = [bot_name, user_id]
    if url:
        q += " AND url=?"
        args.append(url)
    if source:
        q += " AND source=?"
        args.append(source)
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(q, args)
        await db.commit()
        return cur.rowcount


async def sync_penalties(bot_name: str, user_id: int, statuses: dict) -> list[str]:
    """Снять штрафы по url, которые сервис подтвердил как subscribed.
    statuses — {url: status} из check_user_subscriptions. Возвращает снятые url."""
    if not statuses:
        return []
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """SELECT id, url FROM user_penalties
               WHERE bot_name = ? AND user_id = ? AND status = 'active'""",
            (bot_name, user_id))
        rows = await cur.fetchall()
        cleared = []
        for pid, url in rows:
            # 'not_counted' = подписка есть, но событие не засчитано — штраф тоже снимаем
            if url and statuses.get(url) in ("subscribed", "not_counted"):
                await db.execute(
                    "UPDATE user_penalties SET status='cleared', cleared_at=datetime('now') WHERE id=?",
                    (pid,))
                cleared.append(url)
        if cleared:
            await db.commit()
        return cleared


async def is_active(user_db_path: str, bot_name: str, user_id: int) -> bool:
    """Штраф активен: ядро (user_penalties) ИЛИ legacy-флаги users.db бота
    (sponsor_penalty_notified / unsubscribed_links). Замена has_active_penalty ×3."""
    if await is_penalized(bot_name, user_id):
        return True
    try:
        async with aiosqlite.connect(user_db_path) as db:
            await db.execute("PRAGMA busy_timeout=5000")
            cur = await db.execute(
                "SELECT sponsor_penalty_notified, unsubscribed_links FROM users WHERE user_id=?",
                (user_id,))
            row = await cur.fetchone()
    except Exception:
        return False
    if not row:
        return False
    if row[0]:
        return True
    try:
        return bool(json.loads(row[1] or "[]"))
    except Exception:
        return bool(row[1])


async def active_penalty_rows(bot_name: str, source: str = "") -> list[tuple[int, str]]:
    """(user_id, url) всех активных штрафов бота, опционально по source."""
    q = "SELECT user_id, url FROM user_penalties WHERE bot_name=? AND status='active'"
    args: list = [bot_name]
    if source:
        q += " AND source=?"
        args.append(source)
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(q, args)
            return await cur.fetchall()
    except Exception:
        return []


async def sync_legacy_flags(user_db_path: str, bot_name: str, add_urls: str = "orphans") -> int:
    """Отразить активные штрафы ядра в legacy-поля users.db бота
    (sponsor_penalty_notified=1 + url в unsubscribed_links).

    Замена бывшего webhook->apply_penalty_immediate: сервер не пишет
    в users.db, каждый бот сам зеркалирует штрафы у себя (все источники).
    Аддитивно: ничего не удаляет и не снимает флаги — снятие идёт через
    обычный флоу «Проверить»/resubscribe в боте. Ghost-юзеров не создаёт.

    add_urls:
      "all"     — каждый url штрафа добавляется в unsubscribed_links
                  (krug: у него нет detect-фазы, url нужен для кнопок);
      "orphans" — url добавляется только если его нет в sponsor_links
                  (miner/hearts: url из sponsor_links добавит detect-фаза
                  sponsor_penalty_loop — иначе known_set «съест» нарушение
                  и штраф не применится: ни сообщения, ни bookkeeping).
    Возвращает число затронутых пользователей."""
    rows = await active_penalty_rows(bot_name)
    if not rows:
        return 0
    n = 0
    try:
        async with aiosqlite.connect(user_db_path) as db:
            await db.execute("PRAGMA busy_timeout=5000")
            for uid, url in rows:
                cur = await db.execute(
                    "SELECT unsubscribed_links, sponsor_links, sponsor_statuses FROM users WHERE user_id=?", (uid,))
                row = await cur.fetchone()
                if not row:
                    continue  # юзера нет в этом боте — не создаём
                links = json.loads(row[0]) if row[0] else []
                if not isinstance(links, list):
                    links = []
                if url and url not in links:
                    # url добавляем, только если detect-фаза сама его не обработает:
                    # не «all» и ссылка не в статусе subscribed (detect штрафует
                    # только subscribed-ссылки из sponsor_links).
                    detect_will_handle = False
                    if add_urls != "all":
                        try:
                            sl = json.loads(row[1] or "[]")
                            st = json.loads(row[2] or "{}")
                            detect_will_handle = url in sl and st.get(url) == "subscribed"
                        except Exception:
                            detect_will_handle = False
                    if not detect_will_handle:
                        links.append(url)
                await db.execute(
                    "UPDATE users SET sponsor_penalty_notified=1, unsubscribed_links=? "
                    "WHERE user_id=?",
                    (json.dumps(links, ensure_ascii=False), uid))
                n += 1
            await db.commit()
    except Exception:
        pass
    return n
