"""Единые определения метрик спонсоров для всех ботов.

Источник истины:
- PiarFlow (проданные/незасчитанные подписки, заработок, баланс) — только API через SponsorIntegration.
- События подписки/отписки, штрафы, возвраты — sponsors.db (subscription_events, user_penalties).
- Выдача спонсоров и уникальные юзеры — локальная subscription_stats бота.
"""
import aiosqlite

from .db import DB_PATH


def num(v) -> float:
    """API отдаёт числа строками ('12.50') — int() на них падает."""
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


async def piarflow_metrics(si) -> dict:
    d = await si.get_piarflow_stats()
    bot = d.get("bot") if isinstance(d.get("bot"), dict) else {}
    bal = d.get("balance") if isinstance(d.get("balance"), dict) else {}
    totals = d.get("totals") if isinstance(d.get("totals"), dict) else {}
    sold = int(num(bot.get("sold_subs")))
    not_counted = int(num(bot.get("not_counted")))
    earned_raw = bot.get("earned")
    # Debug logging
    import logging
    logger = logging.getLogger("sponsors.stats")
    if d.get("error"):
        logger.warning("PIARFLOW API error: %s", d.get("error"))
    logger.debug("PIARFLOW stats: sold=%s, not_counted=%s, earned=%s, available=%s",
                 sold, not_counted, earned_raw, bal.get("available_to_withdraw"))
    return {
        "ok": bool(d.get("ok")) and "error" not in bot,
        "sold_subs": sold,
        "not_counted": not_counted,
        "counted": max(0, sold - not_counted),
        "earned": num(earned_raw),
        "earned_all_time": num(totals.get("earned_all_time")),
        "available": num(bal.get("available_to_withdraw")),
    }


async def local_metrics(conn) -> dict:
    """conn — открытое соединение с БД бота (aiosqlite), таблица subscription_stats."""
    cur = await conn.execute(
        "SELECT COUNT(*), COUNT(DISTINCT user_id) FROM subscription_stats "
        "WHERE type='own' AND action IN ('subscribed','issued')")
    own_total, own_unique = await cur.fetchone()
    cur = await conn.execute(
        "SELECT COUNT(*) FROM subscription_stats WHERE type='own' AND action='issued'")
    own_issued = (await cur.fetchone())[0]
    cur = await conn.execute(
        "SELECT COUNT(DISTINCT user_id) FROM subscription_stats "
        "WHERE type='piarflow' AND action IN ('subscribed','completed')")
    pf_unique = (await cur.fetchone())[0]
    cur = await conn.execute(
        "SELECT COUNT(*) FROM subscription_stats WHERE type='piarflow' AND action='issued'")
    pf_issued = (await cur.fetchone())[0]
    return {"own_total": own_total or 0, "own_issued": own_issued or 0, "own_unique": own_unique or 0,
            "pf_unique": pf_unique or 0, "pf_issued": pf_issued or 0}


async def pool_metrics(bot_name: str) -> dict:
    """Сводная статистика внешних спонсоров из sponsors.db по ВСЕМ сервисам.

    Возвращает {"total": {...}, "by_source": {source: {...}}}.
    Поля: subscribed, unique_users, unsubscribed, returned, active_penalties,
    earned_est (сумма reward подписанных пар — оценка заработка в ₽).
    """
    def _blank():
        return {"issued": 0, "subscribed": 0, "unique_users": 0, "unsubscribed": 0,
                "returned": 0, "active_penalties": 0, "earned_est": 0.0}

    by_source: dict[str, dict] = {}

    def slot(src: str) -> dict:
        return by_source.setdefault(src, _blank())

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA busy_timeout=5000")
        cur = await db.execute(
            """SELECT source, action, COUNT(*), COUNT(DISTINCT user_id)
               FROM subscription_events WHERE bot_name = ? GROUP BY source, action""",
            (bot_name,))
        for src, action, cnt, uniq in await cur.fetchall():
            s = slot(src)
            if action == "unsubscribed":
                s["unsubscribed"] += cnt

        # Подтверждённые подписки — из user_subscriptions (status='subscribed'),
        # т.к. subscription_events для части сервисов пишется не полностью.
        cur = await db.execute(
            """SELECT source, COUNT(*) FROM user_subscriptions
               WHERE bot_name = ? AND status = 'subscribed' GROUP BY source""",
            (bot_name,))
        for src, cnt in await cur.fetchall():
            slot(src)["subscribed"] += cnt

        cur = await db.execute(
            """SELECT se1.source, COUNT(*) FROM subscription_events se1
               WHERE se1.action = 'subscribed' AND se1.bot_name = ?
                 AND EXISTS (
                     SELECT 1 FROM subscription_events se2
                     WHERE se2.action = 'unsubscribed'
                       AND se2.user_id = se1.user_id AND se2.sponsor_id = se1.sponsor_id
                       AND se2.bot_name = se1.bot_name AND se2.source = se1.source
                       AND se2.created_at < se1.created_at)
               GROUP BY se1.source""",
            (bot_name,))
        for src, cnt in await cur.fetchall():
            slot(src)["returned"] += cnt

        cur = await db.execute(
            """SELECT source, COUNT(*) FROM user_penalties
               WHERE bot_name = ? AND status = 'active' GROUP BY source""",
            (bot_name,))
        for src, cnt in await cur.fetchall():
            slot(src)["active_penalties"] += cnt

        # Оценка заработка за всё время: события subscribed (факт revenue
        # или цена задания по sponsors.reward) + активные подписки без события.
        from . import pricing
        cur = await db.execute("SELECT id, reward FROM sponsors")
        rewards = {i: r for i, r in await cur.fetchall()}
        cur = await db.execute(
            """SELECT source, user_id, sponsor_id, revenue FROM subscription_events
               WHERE bot_name = ? AND action = 'subscribed'""",
            (bot_name,))
        est_events = await cur.fetchall()
        est_keys = {(u, s) for _, u, s, _ in est_events}
        cur = await db.execute(
            """SELECT source, user_id, sponsor_id, revenue FROM user_subscriptions
               WHERE bot_name = ? AND status = 'subscribed'""",
            (bot_name,))
        est_usubs = [r for r in await cur.fetchall() if (r[1], r[2]) not in est_keys]
        est_by_src: dict[str, float] = {}
        for src, _uid, sid, rev in est_events:
            amt = num(rev) or pricing.native_price(src or "", num(rewards.get(sid)))
            est_by_src[src or "?"] = est_by_src.get(src or "?", 0.0) + amt
        for src, _uid, _sid, rev in est_usubs:
            amt = num(rev) or pricing.native_price(src or "", 0.0)
            est_by_src[src or "?"] = est_by_src.get(src or "?", 0.0) + amt
        for src, total in est_by_src.items():
            slot(src)["earned_est"] += total

        # «Выдано» = реально показанные спонсоры (sponsor_shown), а не все
        # user_subscriptions: пул фетчится в резервуар и mark_issued срабатывает
        # на выданные в пул, даже если юзеру их не показывали (источник
        # раздувания счётчика при смене кэша пула).
        await db.execute("""CREATE TABLE IF NOT EXISTS sponsor_shown (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bot_name TEXT NOT NULL, user_id INTEGER NOT NULL, source TEXT NOT NULL,
            url TEXT NOT NULL, surface TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')))""")
        cur = await db.execute(
            """SELECT source, COUNT(*) FROM sponsor_shown
               WHERE bot_name = ? GROUP BY source""",
            (bot_name,))
        for src, cnt in await cur.fetchall():
            slot(src)["issued"] += cnt

        # Уникальные юзеры — UNION событий и текущих подписок: user_subscriptions
        # покрывает только спонсоров из реестра sponsors, события — все вебхуки.
        cur = await db.execute(
            """SELECT source, COUNT(DISTINCT user_id) FROM (
                   SELECT source, user_id FROM subscription_events
                   WHERE bot_name = ? AND action = 'subscribed'
                   UNION
                   SELECT source, user_id FROM user_subscriptions
                   WHERE bot_name = ? AND status = 'subscribed'
               ) GROUP BY source""",
            (bot_name, bot_name))
        for src, uniq in await cur.fetchall():
            slot(src)["unique_users"] = uniq
        cur = await db.execute(
            """SELECT COUNT(DISTINCT user_id) FROM (
                   SELECT user_id FROM subscription_events
                   WHERE bot_name = ? AND action = 'subscribed'
                   UNION
                   SELECT user_id FROM user_subscriptions
                   WHERE bot_name = ? AND status = 'subscribed'
               )""",
            (bot_name, bot_name))
        total_unique = (await cur.fetchone())[0] or 0

    total = _blank()
    for s in by_source.values():
        for k in ("issued", "subscribed", "unsubscribed", "returned", "active_penalties"):
            total[k] += s[k]
        total["unique_users"] += s["unique_users"]
        total["earned_est"] += s["earned_est"]
    total["unique_users"] = total_unique  # distinct по всем сервисам, не сумма

    return {"total": total, "by_source": by_source}


async def events_revenue_usd(bot_name: str) -> tuple[float, dict[str, float]]:
    """Доход от спонсоров по событию подписки, в USD.

    subscription_events.revenue заполнен только у части адаптеров
    (mgram/traffy/trafsly); у остальных берём цену задания
    (sponsors.reward -> pricing.native_price -> pricing.to_usd).
    Активные подписки без события 'subscribed' учитываются один раз.
    """
    from . import pricing

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA busy_timeout=5000")
        cur = await db.execute(
            """SELECT user_id, sponsor_id, source, revenue
               FROM subscription_events
               WHERE bot_name = ? AND action = 'subscribed'""",
            (bot_name,))
        events = await cur.fetchall()
        cur = await db.execute(
            """SELECT us.user_id, us.sponsor_id, us.source, us.revenue, s.reward
               FROM user_subscriptions us
               LEFT JOIN sponsors s ON s.id = us.sponsor_id
               WHERE us.bot_name = ? AND us.status = 'subscribed'""",
            (bot_name,))
        usubs = await cur.fetchall()
        # reward для событий (sponsor_id -> sponsors.reward)
        cur = await db.execute("SELECT id, reward FROM sponsors")
        rewards = {i: r for i, r in await cur.fetchall()}

    event_keys = set()
    rows = []
    for uid, sid, src, rev in events:
        event_keys.add((uid, sid))
        rows.append((src, num(rev), rewards.get(sid)))
    for uid, sid, src, rev, rw in usubs:
        if (uid, sid) in event_keys:
            continue
        rows.append((src, num(rev) or num(rw), rw if num(rev) else None))

    by_src: dict[str, float] = {}
    total = 0.0
    for src, amt_native, rw in rows:
        if amt_native <= 0:
            amt_native = pricing.native_price(src or "", num(rw))
        usd = await pricing.to_usd(src or "", amt_native)
        if usd <= 0:
            continue
        key = src or "?"
        by_src[key] = by_src.get(key, 0.0) + usd
        total += usd
    return total, by_src


async def sponsors_earned(si, bot_name: str) -> dict[str, float]:
    """All-time заработок по каждому спонсорскому сервису в ₽ (per-bot).

    API all-time totals приоритетнее earned_est; для flyer/botohub/subgram
    all-time API нет — берём earned_est из sponsors.db.
    """
    out = {"piarflow": 0.0, "flyer": 0.0, "subgram": 0.0, "mgram": 0.0,
           "tgrass": 0.0, "trafsly": 0.0, "traffy": 0.0, "botohub": 0.0,
           "linkni": 0.0, "flowly": 0.0}
    try:
        out["piarflow"] = (await piarflow_metrics(si))["earned"]
    except Exception:
        pass
    try:
        pool = await pool_metrics(bot_name)
        est = {s: pool["by_source"].get(s, {}).get("earned_est", 0.0)
               for s in out}
    except Exception:
        est = {s: 0.0 for s in out}

    api_getters = {
        "mgram": lambda st: num((st.get("earnings") or {}).get("total_earned")),
        "tgrass": lambda st: num(st.get("total_earned")),
        "trafsly": lambda st: num(st.get("total_earned")),
        "traffy": lambda st: num(st.get("total_earned_rub")),
        "linkni": lambda st: num(st.get("total_earned_rub")),
        "botohub": lambda st: num(st.get("total_earned_rub")),
        "flowly": lambda st: num(st.get("total_earned_rub")),
    }
    for code, get in api_getters.items():
        val = est.get(code, 0.0)
        try:
            st = await si.get_service_stats(code)
            api_val = get(st)
            if api_val:
                val = api_val
        except Exception:
            pass
        out[code] = val
    for code in ("flyer", "subgram"):
        out[code] = est.get(code, 0.0)
    return out


async def sponsor_task_counts(bot_name: str, since_ts: int | None = None) -> dict:
    """Подтверждённые подписки на спонсоров всех сервисов по юзерам.

    Источник: sponsors.db — union subscription_events(action='subscribed')
    и user_subscriptions(status='subscribed'), дедуп по (user_id, sponsor_id).
    Own-каналы сюда не входят (это обязательные подписки, не спонсоры).
    since_ts — unix timestamp; created_at/updated_at в sponsors.db в UTC.
    """
    tf_e = "AND strftime('%s', created_at) >= ?" if since_ts else ""
    tf_u = "AND strftime('%s', updated_at) >= ?" if since_ts else ""
    params = [bot_name] + ([since_ts] if since_ts else []) + \
             [bot_name] + ([since_ts] if since_ts else [])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA busy_timeout=5000")
        cur = await db.execute(f"""
            SELECT user_id, COUNT(*) FROM (
                SELECT user_id, sponsor_id FROM subscription_events
                 WHERE bot_name = ? AND action = 'subscribed'
                   AND sponsor_id IS NOT NULL {tf_e}
                UNION
                SELECT user_id, sponsor_id FROM user_subscriptions
                 WHERE bot_name = ? AND status = 'subscribed' {tf_u}
            ) GROUP BY user_id""", params)
        return {uid: cnt for uid, cnt in await cur.fetchall()}


async def sponsor_task_counts_all(bot_name: str, conn) -> dict:
    """Кумулятивные подписки на спонсоров: sponsors.db ∪ локальный subscription_stats.

    История до появления ядра живёт только в локальной subscription_stats бота —
    без conn метрика показывает лишь данные после рефактора. Дедуп по url.
    conn — открытое aiosqlite-соединение к users.db бота (может быть None).
    """
    urls: dict[int, set] = {}
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA busy_timeout=5000")
        cur = await db.execute("""
            SELECT user_id, url FROM subscription_events
             WHERE bot_name = ? AND action = 'subscribed'
               AND url IS NOT NULL AND url != ''
            UNION
            SELECT us.user_id, s.url FROM user_subscriptions us
             JOIN sponsors s ON s.id = us.sponsor_id
             WHERE us.bot_name = ? AND us.status = 'subscribed'
               AND s.url IS NOT NULL AND s.url != ''""", (bot_name, bot_name))
        for uid, url in await cur.fetchall():
            urls.setdefault(uid, set()).add(url)
    if conn is not None:
        try:
            cur = await conn.execute("""
                SELECT user_id, link FROM subscription_stats
                 WHERE type = 'piarflow' AND action IN ('subscribed', 'completed')
                   AND link IS NOT NULL AND link != ''""")
            for uid, link in await cur.fetchall():
                urls.setdefault(uid, set()).add(link)
        except Exception:
            pass
    return {uid: len(s) for uid, s in urls.items() if s}


async def sponsor_task_counts_detail(bot_name: str, since_ts: int | None = None) -> dict:
    """Как sponsor_task_counts, но с разбивкой по сервисам: {uid: {source: cnt}}."""
    tf_e = "AND strftime('%s', created_at) >= ?" if since_ts else ""
    tf_u = "AND strftime('%s', updated_at) >= ?" if since_ts else ""
    params = [bot_name] + ([since_ts] if since_ts else []) + \
             [bot_name] + ([since_ts] if since_ts else [])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA busy_timeout=5000")
        cur = await db.execute(f"""
            SELECT user_id, source, COUNT(*) FROM (
                SELECT user_id, sponsor_id, source FROM subscription_events
                 WHERE bot_name = ? AND action = 'subscribed'
                   AND sponsor_id IS NOT NULL {tf_e}
                UNION
                SELECT user_id, sponsor_id, source FROM user_subscriptions
                 WHERE bot_name = ? AND status = 'subscribed' {tf_u}
            ) GROUP BY user_id, source""", params)
        out: dict[int, dict[str, int]] = {}
        for uid, src, cnt in await cur.fetchall():
            out.setdefault(uid, {})[src] = cnt
        return out


async def user_sponsor_stats(bot_name: str, user_id: int) -> dict:
    """Подписки юзера на спонсоров всех сервисов (sponsors.db).

    total — уникальные спонсоры, когда-либо подтверждённые (events subscribed
    ∪ user_subscriptions subscribed/unsubscribed); active — текущие subscribed;
    unsubscribed — уникальные спонсоры с событием отписки; returned — спонсоры,
    на которые юзер вернулся после отписки; active_penalties — штрафы;
    by_source — активные подписки по сервисам.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA busy_timeout=5000")
        cur = await db.execute("""
            SELECT COUNT(*) FROM (
                SELECT sponsor_id FROM subscription_events
                 WHERE bot_name = ? AND user_id = ? AND action = 'subscribed'
                   AND sponsor_id IS NOT NULL
                UNION
                SELECT sponsor_id FROM user_subscriptions
                 WHERE bot_name = ? AND user_id = ?
                   AND status IN ('subscribed', 'unsubscribed')
            )""", (bot_name, user_id, bot_name, user_id))
        total = (await cur.fetchone())[0] or 0

        cur = await db.execute(
            """SELECT COUNT(*) FROM user_subscriptions
               WHERE bot_name = ? AND user_id = ? AND status = 'subscribed'""",
            (bot_name, user_id))
        active = (await cur.fetchone())[0] or 0

        cur = await db.execute(
            """SELECT COUNT(DISTINCT sponsor_id) FROM subscription_events
               WHERE bot_name = ? AND user_id = ? AND action = 'unsubscribed'""",
            (bot_name, user_id))
        unsub = (await cur.fetchone())[0] or 0

        cur = await db.execute("""
            SELECT COUNT(DISTINCT se1.sponsor_id) FROM subscription_events se1
            WHERE se1.action = 'subscribed' AND se1.bot_name = ? AND se1.user_id = ?
              AND EXISTS (
                  SELECT 1 FROM subscription_events se2
                  WHERE se2.action = 'unsubscribed' AND se2.user_id = se1.user_id
                    AND se2.sponsor_id = se1.sponsor_id AND se2.bot_name = se1.bot_name
                    AND se2.source = se1.source AND se2.created_at < se1.created_at)""",
            (bot_name, user_id))
        returned = (await cur.fetchone())[0] or 0

        cur = await db.execute(
            """SELECT COUNT(*) FROM user_penalties
               WHERE bot_name = ? AND user_id = ? AND status = 'active'""",
            (bot_name, user_id))
        penalties = (await cur.fetchone())[0] or 0

        cur = await db.execute(
            """SELECT source, COUNT(*) FROM user_subscriptions
               WHERE bot_name = ? AND user_id = ? AND status = 'subscribed'
               GROUP BY source""", (bot_name, user_id))
        by_source = {src: cnt for src, cnt in await cur.fetchall()}

    return {"total": total, "active": active, "unsubscribed": unsub,
            "returned": returned, "active_penalties": penalties,
            "by_source": by_source}
