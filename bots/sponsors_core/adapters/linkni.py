"""Linkni — реф-линк на мини-апп, НЕ issue-задачи.

Ссылка: https://telegram.me/linknibot/app?startapp=x_{sell_code}_{sub_code}
sub_code кодирует бота и слот кнопки: krug_1/krug_2, hearts_1..., miner_1...

Webhook (POST JSON):
  {user_id, status: subscribed|not_subscribed|no_sponsors, sell_code, sub_code}
  Подписи подтверждаются через API на момент «Проверить» — вебхук идёт
  в статистику. Штрафов за отписку у Linkni нет.

API:
  GET https://go.linkni.me/api/subscriptions?code={sell}&user_id={uid}
  -> [{user_id, status, sub_code, timestamp}]

Конфиг: LINKNI_SELL_CODE (default 439tk), LINKNI_WEBHOOK_SECRET (опц.).
"""
import json
import logging
import os

import aiosqlite
import aiohttp

from pathlib import Path

from ..base import BaseAdapter
from ..models import SubscriptionEvent
from . import register
from .traffy import _usd_rub_rate

logger = logging.getLogger("sponsors.linkni")

API_URL = "https://go.linkni.me/api/subscriptions"
SELL_CODE = os.getenv("LINKNI_SELL_CODE", "439tk")
WEBHOOK_SECRET = os.getenv("LINKNI_WEBHOOK_SECRET", "")
SLOTS = 1  # число linkni-кнопок на экран (вторая кнопка — под другой адаптер позже)
PAY_PER_SUB_USD = float(os.getenv("LINKNI_PAY_PER_SUB_USD", "0.006"))

# Cache for subscribed_events: {user_id: (timestamp, events_list)}
_LINKNI_CACHE: dict[int, tuple[float, list[dict]]] = {}
_LINKNI_RAW: dict[int, tuple[float, list[dict]]] = {}
_LINKNI_TTL = 10.0  # seconds


def sub_codes(bot_name: str) -> list[str]:
    return [f"{bot_name}_{i}" for i in range(1, SLOTS + 1)]


def link_for(sub_code: str) -> str:
    return f"https://telegram.me/linknibot/app?startapp=x_{SELL_CODE}_{sub_code}"


def links_for_bot(bot_name: str) -> list[str]:
    return [link_for(sc) for sc in sub_codes(bot_name)]


def event_key(e: dict) -> str:
    return str(e.get("timestamp") or "") or json.dumps(e, sort_keys=True)


async def fetch_events(user_id: int) -> list[dict]:
    """Все события подписок юзера за последний час (API Linkni)."""
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as sess:
        async with sess.get(API_URL, params={"code": SELL_CODE, "user_id": user_id}) as r:
            if r.status != 200:
                logger.info("linkni api user=%s -> HTTP %s", user_id, r.status)
                return []
            data = await r.json(content_type=None)
    if isinstance(data, dict):
        data = data.get("subscriptions") or data.get("data") or []
    return [e for e in data if isinstance(e, dict)] if isinstance(data, list) else []


async def subscribed_events(user_id: int, bot_name: str) -> list[dict]:
    """Subscribed-события юзера по этому боту (sub_code = '{bot}_*').
    Фильтр по sub_code: события других ботов/слотов не трогаем. С кэшем TTL."""
    import time
    now = time.time()
    cached = _LINKNI_CACHE.get(user_id)
    if cached and (now - cached[0]) < _LINKNI_TTL:
        return cached[1]
    
    try:
        events = await fetch_events(user_id)
    except Exception:
        logger.exception("linkni fetch_events failed for user %s", user_id)
        return []
    out = []
    for e in events:
        if e.get("status") != "subscribed":
            continue
        sc = str(e.get("sub_code") or "")
        if sc != bot_name and not sc.startswith(bot_name + "_"):
            continue
        out.append(e)
    out = list({event_key(e): e for e in out}.values())
    _LINKNI_CACHE[user_id] = (now, out)
    return out


async def raw_events(user_id: int) -> list[dict]:
    """Все события юзера без фильтров (кэш TTL)."""
    import time
    now = time.time()
    cached = _LINKNI_RAW.get(user_id)
    if cached and (now - cached[0]) < _LINKNI_TTL:
        return cached[1]
    try:
        events = await fetch_events(user_id)
    except Exception:
        logger.exception("linkni raw_events failed for user %s", user_id)
        return []
    _LINKNI_RAW[user_id] = (now, events)
    return events


def _sc_match(sc: str, bot_name: str) -> bool:
    bot = bot_name.lower()
    return sc == bot or sc.startswith(bot + "_")


async def billable_events(user_id: int, bot_name: str) -> list[dict]:
    """События, за которые положено начисление: переход sub_code в
    'subscribed' из любого другого статуса.

    Linkni API пишет событие на КАЖДУЮ проверку подписки — одна реальная
    подписка даёт серию subscribed-событий с разными timestamp. Поэтому
    дедуп по event_key дублирует начисления. Состояние streak'а хранится
    в sponsors.db (linkni_state), переживает скользящее окно API.
    """
    from .. import db as sdb
    events = await raw_events(user_id)
    by_sc: dict[str, list[dict]] = {}
    for e in events:
        sc = str(e.get("sub_code") or "")
        if _sc_match(sc, bot_name):
            by_sc.setdefault(sc, []).append(e)
    out = []
    for sc, evs in by_sc.items():
        evs.sort(key=lambda e: str(e.get("timestamp") or ""))
        # Начало текущей серии subscribed: первое subscribed после
        # последнего не-subscribed события в окне API.
        streak_start = None
        for e in evs:
            if str(e.get("status") or "") == "subscribed":
                if streak_start is None:
                    streak_start = e
            else:
                streak_start = None
        latest_status = str(evs[-1].get("status") or "") if evs else ""
        try:
            row = await sdb.get_linkni_state(user_id, bot_name, sc)
        except Exception:
            row = None
        prev = row["last_status"] if row else ""
        rewarded = bool(row["rewarded"]) if row else False
        # Новая подписка = серия subscribed, которой не было в сохранённом
        # состоянии (prev != 'subscribed'). Начисляем один раз за серию.
        if streak_start is not None and latest_status == "subscribed" \
                and prev != "subscribed":
            out.append(streak_start)
            await sdb.set_linkni_state(user_id, bot_name, sc, "subscribed", True)
        else:
            await sdb.set_linkni_state(
                user_id, bot_name, sc, latest_status,
                rewarded if latest_status == "subscribed" else False)
    return out


async def subscribed_keys(user_id: int, bot_name: str) -> list[str]:
    return [event_key(e) for e in await subscribed_events(user_id, bot_name)]


class LinkniAdapter(BaseAdapter):
    code = "linkni"
    has_webhooks = True

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg)

    async def close(self):
        pass

    async def get_stats(self, date: str | None = None) -> dict:
        """Оценка заработка: $0.006 за подписку (тариф Linkni) × курс ЦБ.
        Считаем подтверждённые подписки из sponsors.db — ботонезависимо
        (tasks не пишет локальную subscription_stats, поэтому старый
        подсчёт через _BOT_DB давал 0)."""
        from ..db import DB_PATH
        bot = (self.cfg.get("bot_name") or "").lower()
        subs = 0
        try:
            async with aiosqlite.connect(DB_PATH) as d:
                await d.execute("PRAGMA busy_timeout=5000")
                cur = await d.execute(
                    """SELECT COUNT(*) FROM (
                         SELECT user_id, sponsor_id FROM subscription_events
                          WHERE source='linkni' AND bot_name=?
                            AND action IN ('subscribed','no_sponsors')
                            AND sponsor_id IS NOT NULL
                         UNION
                         SELECT user_id, sponsor_id FROM user_subscriptions
                          WHERE source='linkni' AND bot_name=? AND status='subscribed')""",
                    (bot, bot))
                subs = (await cur.fetchone())[0] or 0
                cur = await d.execute(
                    """SELECT COUNT(*) FROM subscription_events
                       WHERE source='linkni' AND bot_name=?
                         AND action IN ('subscribed','no_sponsors')
                         AND sponsor_id IS NULL""",
                    (bot,))
                subs += (await cur.fetchone())[0] or 0
        except Exception:
            logger.exception("linkni get_stats count failed (bot=%s)", bot)
        # Локальная правда бота: вебхуки linkni могут не доходить (нет
        # sponsor_server), поэтому completions живут в БД бота.
        # tasks пишет в credits(url LIKE 'linkni://%'), остальные — в
        # subscription_stats(type='linkni', action='completed').
        subs_local = 0
        try:
            db_env = os.getenv(f"DB_PATH_{bot.upper()}", "")
            path = Path(db_env) if db_env else Path(f"data/{bot}_users.db")
            if not path.is_absolute():
                path = Path(__file__).resolve().parents[2] / path
            if path.exists():
                async with aiosqlite.connect(path) as d:
                    cur = await d.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'")
                    tables = {r[0] for r in await cur.fetchall()}
                    if "subscription_stats" in tables:
                        cur = await d.execute(
                            "SELECT COUNT(*) FROM subscription_stats "
                            "WHERE type='linkni' AND action='completed'")
                        subs_local = (await cur.fetchone())[0] or 0
                    elif "credits" in tables:
                        cur = await d.execute(
                            "SELECT COUNT(*) FROM credits "
                            "WHERE url LIKE 'linkni://%' AND status != 'clawed'")
                        subs_local = (await cur.fetchone())[0] or 0
        except Exception:
            logger.exception("linkni local stats count failed (bot=%s)", bot)
        subs = max(subs, subs_local)
        rate = 0.0
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as sess:
                rate = await _usd_rub_rate(sess)
        except Exception:
            pass
        if not rate:
            rate = float(os.getenv("LINKNI_USD_RUB_RATE", "0") or 0)
        earned_usd = subs * PAY_PER_SUB_USD
        return {
            "total_subs": subs,
            "pay_per_sub_usd": PAY_PER_SUB_USD,
            "usd_rub_rate": rate,
            "total_earned_usd": round(earned_usd, 4),
            "total_earned_rub": round(earned_usd * rate, 2),
            "available_usd": 0.0,
            "available_rub": 0.0,
        }

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """{user_id, status, sell_code, sub_code} -> SubscriptionEvent.
        subscribed/no_sponsors записываем в статистику; not_subscribed — пропуск."""
        status = payload.get("status")
        user_id = payload.get("user_id")
        if not user_id or status not in ("subscribed", "no_sponsors"):
            return []
        sub_code = str(payload.get("sub_code") or "")
        return [SubscriptionEvent(
            source=self.code, user_id=int(user_id), action=status,
            url=f"linkni://{sub_code}", chat_id=sub_code, raw=payload)]

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """Секрета у Linkni нет — проверяем sell_code (+ опц. LINKNI_WEBHOOK_SECRET)."""
        if payload.get("sell_code") != SELL_CODE:
            return False
        if WEBHOOK_SECRET:
            return (payload.get("secret") == WEBHOOK_SECRET
                    or request.headers.get("X-Webhook-Secret") == WEBHOOK_SECRET)
        return True


register(LinkniAdapter)
