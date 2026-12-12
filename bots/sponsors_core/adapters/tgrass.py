"""Адаптер TGrass (tgrass.space) — офферы/задания за подписки.

API (https://tgrass.space, заголовок Auth: <bot_key> — НЕ Bearer):
- POST /tasks   {tg_user_id, is_premium, lang, offers_limit} ->
    {status: ok|not_ok|no_offers, offers: [{name, link, subscribed, type,
    channel_id, offer_id, price}], description}
- POST /check   {tg_user_id, offer_id} -> {status: subscribed|not_subscribed|
    user_not_found|offer_not_found|offer_expired, is_fake}
- POST /reset_offers {tg_user_id}
- GET  /balance -> {balance}
- GET  /statistics?date=YYYY-MM-DD -> {subs_count, unsubs_count, income}

Вебхуки (URL настраивается per-bot в @tgrassbot -> Настройки бота -> Webhook):
- Webhook задания: {tg_user_id, offer_id, offer_link, timestamp} -> subscribed
- Webhook отписки: {tg_user_id, offer_link, status:"unsubscribed", reason} -> unsubscribed
Подписи нет — защита общим секретом в query: ?key=TGRASS_WEBHOOK_SECRET&bot=<name>.

Маппинг:
- Sponsor.url = offer.link; ext_id/reward/meta.offer_id = offer.offer_id;
  reward = offer.price. Уже подписанные (subscribed=true) не выдаём.
- check_subscriptions: offer_id из sponsors.meta_json -> POST /check.
- lang/is_premium обязательны в /tasks: lang из users.language бота
  (fallback 'ru'), is_premium всегда False (TG Premium ботам не виден).
- Ключ per-bot: TGRASS_API_KEY_{BOT_NAME} -> TGRASS_API_KEY.
"""
import hmac
import json
import logging
import os
import re
from pathlib import Path

import aiosqlite
import aiohttp

from .. import db as sdb
from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register

logger = logging.getLogger("sponsors.tgrass")

API_URL = "https://tgrass.space"

_BOT_DB = {
    "krug": "krug_users.db",
    "miner": "miner_users.db",
    "hearts": "hearts_users.db",
}

_TB_RE = re.compile(r"[?&]tb_id=(\d+)")


def _tb_id(url: str) -> str:
    m = _TB_RE.search(url or "")
    return m.group(1) if m else ""


class TgrassAdapter(BaseAdapter):
    code = "tgrass"
    has_webhooks = True

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._proxy = (cfg or {}).get("proxy")

    def _key(self) -> str:
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"TGRASS_API_KEY_{bot}", "")
            if k:
                return k
        return self.cfg.get("api_key", "")

    async def _sess(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = None
            if self._proxy and self._proxy.startswith("socks5://"):
                from aiohttp_socks import ProxyConnector
                connector = ProxyConnector.from_url(self._proxy, ssl=False, limit=10, limit_per_host=5, rdns=True)
            self._session = aiohttp.ClientSession(connector=connector, timeout=aiohttp.ClientTimeout(total=30, connect=10))
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        """POST/GET к API с заголовком Auth. Возвращает json или {'error': ...}."""
        s = await self._sess()
        headers = {"Auth": self._key(), "Content-Type": "application/json"}
        for attempt in range(3):
            try:
                if method == "GET":
                    async with s.get(f"{API_URL}{path}", headers=headers) as r:
                        return await r.json(content_type=None)
                async with s.post(f"{API_URL}{path}", json=payload or {}, headers=headers) as r:
                    return await r.json(content_type=None)
            except Exception as e:
                if attempt < 2:
                    import asyncio
                    await asyncio.sleep(2 ** attempt)
                    continue
                return {"error": str(e)}
        return {"error": "network"}

    async def _user_ctx(self, user_id: int) -> dict:
        """lang/is_premium для /tasks. lang из users.language бота, иначе 'ru'."""
        bot = (self.cfg.get("bot_name") or "").lower()
        db_file = _BOT_DB.get(bot)
        lang = "ru"
        if db_file:
            path = Path(__file__).resolve().parents[2] / "data" / db_file
            try:
                async with aiosqlite.connect(path) as d:
                    cur = await d.execute(
                        "SELECT language FROM users WHERE user_id = ?", (user_id,))
                    row = await cur.fetchone()
                    if row and row[0]:
                        lang = str(row[0])[:8]
            except Exception:
                pass
        return {"tg_user_id": user_id, "is_premium": False, "lang": lang}

    async def _issued_tb_ids(self, user_id: int, bot: str) -> set:
        """tb_id офферов, уже выдававшихся юзеру в этом боте (любой статус).
        TGrass отдаёт один оффер повторно с новым of_id — без дедупа каждый
        issue плодит новый sponsor/url (дубли кнопок, штрафов, наград)."""
        ids = set()
        try:
            from .. import db as sdb
            async with aiosqlite.connect(sdb.DB_PATH) as d:
                cur = await d.execute(
                    """SELECT s.url FROM user_subscriptions us
                       JOIN sponsors s ON s.id = us.sponsor_id
                       WHERE us.user_id = ? AND us.bot_name = ? AND s.source = 'tgrass'""",
                    (user_id, bot))
                for (u,) in await cur.fetchall():
                    t = _tb_id(u)
                    if t:
                        ids.add(t)
        except Exception:
            pass
        return ids

    # --- выдача спонсоров ---

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        payload = await self._user_ctx(user_id)
        if limit:
            payload["offers_limit"] = min(int(limit), 10)
        data = await self._request("POST", "/tasks", payload)
        offers = data.get("offers")
        if not isinstance(offers, list):
            return []
        bot = (self.cfg.get("bot_name") or "").lower()
        seen = await self._issued_tb_ids(user_id, bot)
        out = []
        for o in offers:
            url = o.get("link") or ""
            if not url or o.get("subscribed"):
                continue
            tid = _tb_id(url) or str(o.get("offer_id") or "")
            if tid and tid in seen:
                continue
            if tid:
                seen.add(tid)
            try:
                price = float(o.get("price") or 0)
            except (TypeError, ValueError):
                price = 0.0
            out.append(Sponsor(
                source=self.code,
                url=url,
                title=o.get("name") or o.get("type") or "Оффер",
                ext_id=str(o.get("offer_id") or ""),
                chat_id=str(o.get("channel_id") or ""),
                reward=price,
                meta={
                    "offer_id": o.get("offer_id"),
                    "type": o.get("type"),
                    "channel_id": o.get("channel_id"),
                },
            ))
        return out

    # --- проверка подписок ---

    async def _offer_id_for_url(self, url: str) -> int | None:
        """offer_id оффера по url из sponsors.meta_json."""
        try:
            from .. import db as sdb
            async with aiosqlite.connect(sdb.DB_PATH) as d:
                cur = await d.execute(
                    "SELECT meta_json FROM sponsors WHERE source = 'tgrass' AND url = ?", (url,))
                row = await cur.fetchone()
            if row:
                meta = json.loads(row[0] or "{}")
                oid = meta.get("offer_id")
                if oid is not None:
                    return int(oid)
        except Exception:
            pass
        return None

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        """url -> status через POST /check по offer_id.
        Дубли одного оффера (разные of_id в url) проверяются одним запросом."""
        oid_urls: dict = {}
        for url in urls:
            oid = await self._offer_id_for_url(url)
            if oid is None:
                continue
            oid_urls.setdefault(oid, []).append(url)
        result = {}
        for oid, us in oid_urls.items():
            data = await self._request("POST", "/check", {"tg_user_id": user_id, "offer_id": oid})
            st = data.get("status")
            if st == "subscribed":
                for u in us:
                    result[u] = "subscribed"
            elif st == "not_subscribed":
                for u in us:
                    result[u] = "unsubscribed"
            # user_not_found/offer_not_found/offer_expired — без перехода
        return result

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        oid = (sponsor.meta or {}).get("offer_id")
        if oid is None:
            oid = await self._offer_id_for_url(sponsor.url)
        if oid is None:
            return False
        data = await self._request("POST", "/check", {"tg_user_id": user_id, "offer_id": int(oid)})
        return data.get("status") == "subscribed"

    # --- статистика ---

    async def _fetch_day(self, day: str) -> dict:
        data = await self._request("GET", f"/statistics?date={day}")
        if isinstance(data, dict) and "error" not in data and "subs_count" in data:
            try:
                await sdb.upsert_daily_stat(
                    self.code, day,
                    int(data.get("subs_count") or 0),
                    int(data.get("unsubs_count") or 0),
                    float(data.get("income") or 0))
            except Exception:
                logger.exception("tgrass: failed to store daily stat %s", day)
        return data

    async def _sync_daily_stats(self) -> None:
        """Подтянуть /statistics по дням в daily_stats (all-time накопление).
        Догоняет пропущенные дни от TGRASS_STATS_FROM/TGRASS_STATS_DAYS (default 60)."""
        import datetime
        import asyncio
        today = datetime.datetime.now(datetime.timezone.utc).date()
        today_s = today.isoformat()
        await self._fetch_day(today_s)
        have = await sdb.daily_stat_dates(self.code)
        start_s = os.getenv("TGRASS_STATS_FROM", "")
        if start_s:
            try:
                start = datetime.date.fromisoformat(start_s)
            except ValueError:
                start = today - datetime.timedelta(days=int(os.getenv("TGRASS_STATS_DAYS", "60")))
        else:
            start = today - datetime.timedelta(days=int(os.getenv("TGRASS_STATS_DAYS", "60")))
        missing = []
        d = start
        while d < today:
            ds = d.isoformat()
            if ds not in have:
                missing.append(ds)
            d += datetime.timedelta(days=1)
        # параллельно пачками по 5 — первый запуск ~60 запросов
        for i in range(0, len(missing), 5):
            await asyncio.gather(*(self._fetch_day(ds) for ds in missing[i:i + 5]))

    async def get_stats(self, date: str | None = None) -> dict:
        """GET /balance + накопленная подённая статистика -> all-time totals."""
        balance = await self._request("GET", "/balance")
        try:
            await self._sync_daily_stats()
            totals = await sdb.daily_stats_sum(self.code)
        except Exception:
            logger.exception("tgrass: daily stats sync failed")
            totals = {"subs": 0, "unsubs": 0, "income": 0.0}
        return {
            "balance": balance,
            "total_earned": totals["income"],
            "total_subs": totals["subs"],
            "total_unsubs": totals["unsubs"],
        }

    # --- вебхуки ---

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """Подписи у Tgrass нет — принимаем только с секретом в query ?key=.
        Секрет общий: TGRASS_WEBHOOK_SECRET. ?bot=<name> — атрибуция."""
        secret = os.getenv("TGRASS_WEBHOOK_SECRET", "")
        if not secret:
            return False
        return hmac.compare_digest(request.query.get("key", ""), secret)

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """Webhook задания: {tg_user_id, offer_id, offer_link, timestamp}.
        Webhook отписки: {tg_user_id, offer_link, status:'unsubscribed', reason}."""
        user_id = payload.get("tg_user_id")
        if not user_id:
            return []
        url = payload.get("offer_link") or ""
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return []
        # offer_link — финальный t.me URL, а в sponsors хранится track-ссылка
        # с tb_id=offer_id и tg_user_id. Резолвим канонические url, иначе
        # record_event не найдёт sponsor_id и статус не обновится.
        urls = []
        offer_id = payload.get("offer_id")
        if offer_id is None and url:
            # В webhook отписки offer_id нет — восстанавливаем по offer_link
            # из прошлых subscribed-событий (raw_json.offer_link -> offer_id).
            try:
                from .. import db as sdb
                async with aiosqlite.connect(sdb.DB_PATH) as d:
                    cur = await d.execute(
                        """SELECT json_extract(raw_json, '$.offer_id')
                           FROM subscription_events
                           WHERE source = 'tgrass' AND action = 'subscribed'
                             AND json_extract(raw_json, '$.offer_link') = ?
                           LIMIT 1""", (url,))
                    row = await cur.fetchone()
                if row and row[0] is not None:
                    offer_id = row[0]
            except Exception:
                pass
        if offer_id is not None:
            # Только url, реально выданные юзеру (user_subscriptions) — и в этом
            # боте, если атрибуция известна (?bot=). Иначе webhook размножал
            # событие на все исторические дубли of_id одного оффера.
            bot = payload.get("_bot_name")
            bot = bot if bot in ("krug", "miner", "hearts") else None
            try:
                from .. import db as sdb
                async with aiosqlite.connect(sdb.DB_PATH) as d:
                    if bot:
                        cur = await d.execute(
                            """SELECT s.url FROM sponsors s
                               JOIN user_subscriptions us ON us.sponsor_id = s.id AND us.user_id = ?
                               WHERE s.source = 'tgrass' AND us.bot_name = ?
                                 AND s.url LIKE ? AND s.url LIKE ? LIMIT 20""",
                            (uid, bot, f"%tb_id={offer_id}&%", f"%tg_user_id={uid}&%"))
                    else:
                        cur = await d.execute(
                            """SELECT s.url FROM sponsors s
                               JOIN user_subscriptions us ON us.sponsor_id = s.id AND us.user_id = ?
                               WHERE s.source = 'tgrass'
                                 AND s.url LIKE ? AND s.url LIKE ? LIMIT 20""",
                            (uid, f"%tb_id={offer_id}&%", f"%tg_user_id={uid}&%"))
                    urls = list(dict.fromkeys(r[0] for r in await cur.fetchall()))
            except Exception:
                pass
        if not urls:
            urls = [url]
        action = "unsubscribed" if payload.get("status") == "unsubscribed" else "subscribed"
        if action == "subscribed" and not url and not offer_id:
            return []
        # reason="fake_subscriber" — антифрод TGrass: подписка не подтвердилась
        # на их стороне. Это НЕ отписка юзера — событие пропускаем, иначе
        # каждый fake-флаг превращался в штраф.
        if action == "unsubscribed":
            reason = str(payload.get("reason") or "")
            if reason and reason != "unsubscribed":
                return []
        return [SubscriptionEvent(
            source=self.code, user_id=uid, action=action,
            url=u, raw=payload) for u in urls]


register(TgrassAdapter)
