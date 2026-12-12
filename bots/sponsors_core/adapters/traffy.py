"""Адаптер Traffy (api.traffy.ai) — ОП-задания за подписки, выплаты в USD.

API (https://api.traffy.ai/publisher, заголовок x-publisher-api-key: pk_live_...):
- POST /tasks {telegram_id, limit, language_code?, ...} ->
    {ok, tasks: [{assignment_id(uuid), title, button_text, target_link,
    target_resource_telegram_id, expires_at}]}
  Невыполненные задания переподаются в следующих ответах (expires ~15 мин).
- POST /tasks/check {telegram_id, assignment_ids: [...]} ->
    {results: [{assignment_id, status: completed|pending|rejected|error,
    reason, payout_status, hold_until}]}
  completed=done (rewarded=false — зачислено без выплаты); rejected —
  выплаты не будет (причины разные, НЕ трактуем как отписку).
- GET  /balance -> {available_usd, held_usd, paid_usd}
- GET  /stats -> {stats: {total|today|...: {completions, reward_usd, ...}}}
  total — all-time. Все суммы в USD.

Вебхуки (per-bot URL + secret в Traffy боте -> API -> Вебхуки):
- {type:"retention", status:"unsubscribed"|"paid", telegram_id, bot_id(uuid),
  task_id(=assignment_id), amount_usd, hold_id}
- Только retention-события: отписка в удержании или успешное завершение.
  Подписки подтверждаются через /tasks/check.
- Секрет per-bot: заголовок X-Traffy-Webhook-Secret == TRAFFY_WEBHOOK_SECRET_{BOT}
  (fallback TRAFFY_WEBHOOK_SECRET). Атрибуция — ?bot=<name> в URL вебхука.
- bot_id в payload — uuid ресурса Traffy, НЕ telegram id бота.

Маппинг:
- Sponsor.url = target_link; ext_id = assignment_id; meta = {assignment_id,
  button_text, expires_at, resource_tg_id}.
- check_subscriptions: url -> assignment_id (sponsors.ext_id) -> batch /tasks/check.
  Только completed -> 'subscribed'; остальное — пропуск (отписки — вебхуком).
- Награды за задание в API нет -> reward=0, earned_est не считается.
  get_stats: stats.total.reward_usd + balance.*_usd (USD, per-bot ключ).
- Ключ per-bot: TRAFFY_API_KEY_{BOT_NAME} -> TRAFFY_API_KEY.
"""
import hmac
import json
import logging
import os
from pathlib import Path

import aiosqlite
import aiohttp

from .. import db as sdb
from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register

logger = logging.getLogger("sponsors.traffy")

API_URL = "https://api.traffy.ai/publisher"
CBR_URL = "https://www.cbr-xml-daily.ru/daily_json.js"

_RATE_CACHE = {"rate": 0.0, "ts": 0.0}
_RATE_TTL = 3600  # курс ЦБ раз в день, кэш на час


async def _usd_rub_rate(sess: aiohttp.ClientSession) -> float:
    """Курс USD->RUB: ЦБ → open.er-api.com → env TRAFFY_USD_RUB_RATE."""
    import time
    now = time.time()
    if _RATE_CACHE["rate"] and now - _RATE_CACHE["ts"] < _RATE_TTL:
        return _RATE_CACHE["rate"]
    try:
        async with sess.get(CBR_URL, timeout=aiohttp.ClientTimeout(total=10)) as r:
            data = await r.json(content_type=None)
        rate = float(data["Valute"]["USD"]["Value"])
        _RATE_CACHE["rate"] = rate
        _RATE_CACHE["ts"] = now
        return rate
    except Exception:
        pass
    try:
        async with sess.get("https://open.er-api.com/v6/latest/USD",
                            timeout=aiohttp.ClientTimeout(total=10)) as r:
            data = await r.json(content_type=None)
        rate = float(data["rates"]["RUB"])
        _RATE_CACHE["rate"] = rate
        _RATE_CACHE["ts"] = now
        return rate
    except Exception:
        return float(os.getenv("TRAFFY_USD_RUB_RATE", "0") or 0)

_BOT_DB = {
    "krug": "krug_users.db",
    "miner": "miner_users.db",
    "hearts": "hearts_users.db",
}


class TraffyAdapter(BaseAdapter):
    code = "traffy"
    has_webhooks = True

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._proxy = (cfg or {}).get("proxy")

    def _key(self) -> str:
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"TRAFFY_API_KEY_{bot}", "")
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
        s = await self._sess()
        headers = {"x-publisher-api-key": self._key(), "Content-Type": "application/json"}
        url = f"{API_URL}{path}"
        for attempt in range(3):
            try:
                if method == "GET":
                    async with s.get(url, headers=headers) as r:
                        return await r.json(content_type=None)
                async with s.post(url, json=payload or {}, headers=headers) as r:
                    return await r.json(content_type=None)
            except Exception as e:
                if attempt < 2:
                    import asyncio
                    await asyncio.sleep(2 ** attempt)
                    continue
                return {"error": str(e)}
        return {"error": "network"}

    async def _user_ctx(self, user_id: int) -> dict:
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
        return {"telegram_id": user_id, "language_code": lang}

    # --- выдача спонсоров ---

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        payload = await self._user_ctx(user_id)
        payload["limit"] = min(int(limit or 5), 10)
        data = await self._request("POST", "/tasks", payload)
        tasks = data.get("tasks")
        if not isinstance(tasks, list):
            return []
        out = []
        for t in tasks:
            url = t.get("target_link") or ""
            aid = t.get("assignment_id") or ""
            if not url or not aid:
                continue
            out.append(Sponsor(
                source=self.code,
                url=url,
                title=t.get("title") or "Задание",
                ext_id=str(aid),
                chat_id=str(t.get("target_resource_telegram_id") or ""),
                meta={
                    "assignment_id": aid,
                    "button_text": t.get("button_text"),
                    "expires_at": t.get("expires_at"),
                },
            ))
        return out

    # --- проверка подписок ---

    async def _assignment_ids_for_urls(self, user_id: int, urls: list[str]) -> dict:
        """url -> assignment_id. Assignment персональный (per telegram_id + per-bot
        ключ), поэтому сначала берём ext_id из user_subscriptions этого юзера;
        fallback — sponsors.ext_id (последний выданный, может быть чужим)."""
        if not urls:
            return {}
        try:
            marks = ",".join("?" for _ in urls)
            bot = (self.cfg.get("bot_name") or "").lower()
            out = {}
            if bot:
                async with aiosqlite.connect(sdb.DB_PATH) as d:
                    cur = await d.execute(
                        f"""SELECT s.url, us.ext_id FROM user_subscriptions us
                            JOIN sponsors s ON s.id = us.sponsor_id
                            WHERE us.user_id = ? AND us.bot_name = ? AND s.source = 'traffy'
                              AND s.url IN ({marks}) AND us.ext_id != ''
                            ORDER BY us.updated_at DESC""",
                        (user_id, bot, *urls))
                    for u, eid in await cur.fetchall():
                        out.setdefault(u, eid)
            if out:
                return out
            async with aiosqlite.connect(sdb.DB_PATH) as d:
                cur = await d.execute(
                    f"SELECT url, ext_id FROM sponsors WHERE source = 'traffy' AND url IN ({marks})",
                    urls)
                rows = await cur.fetchall()
            return {r[0]: r[1] for r in rows if r[1]}
        except Exception:
            return {}

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        """url -> 'subscribed' только при status=completed."""
        id_map = await self._assignment_ids_for_urls(user_id, urls)
        if not id_map:
            return {}
        url_by_aid = {aid: url for url, aid in id_map.items()}
        data = await self._request("POST", "/tasks/check", {
            "telegram_id": user_id,
            "assignment_ids": list(id_map.values()),
        })
        results = data.get("results")
        if not isinstance(results, list):
            return {}
        out = {}
        for r in results:
            if r.get("status") == "completed":
                url = url_by_aid.get(r.get("assignment_id"))
                if url:
                    out[url] = "subscribed"
        return out

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        id_map = await self._assignment_ids_for_urls(user_id, [sponsor.url])
        aid = id_map.get(sponsor.url) or (sponsor.meta or {}).get("assignment_id") or sponsor.ext_id
        if not aid:
            return False
        data = await self._request("POST", "/tasks/check", {
            "telegram_id": user_id, "assignment_id": aid})
        results = data.get("results") or []
        return any(r.get("assignment_id") == aid and r.get("status") == "completed"
                   for r in results)

    # --- статистика (USD, per-bot ключ) ---

    async def get_stats(self, date: str | None = None) -> dict:
        stats = await self._request("GET", "/stats")
        bal = await self._request("GET", "/balance")
        total = ((stats.get("stats") or {}).get("total")) or {}
        b = bal.get("balance") or {}
        rate = await _usd_rub_rate(await self._sess())
        earned_usd = float(total.get("reward_usd") or 0)
        avail_usd = float(b.get("available_usd") or 0)
        held_usd = float(b.get("held_usd") or 0)
        return {
            "total": total,
            "balance": b,
            "usd_rub_rate": rate,
            "total_earned_usd": earned_usd,
            "total_subs": int(total.get("completions") or 0),
            "available_usd": avail_usd,
            "held_usd": held_usd,
            "paid_usd": float(b.get("paid_usd") or 0),
            # ₽-эквиваленты для общей статистики (rate=0 -> нули)
            "total_earned_rub": round(earned_usd * rate, 2),
            "available_rub": round(avail_usd * rate, 2),
            "held_rub": round(held_usd * rate, 2),
        }

    # --- вебхуки ---

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """X-Traffy-Webhook-Secret per-bot: TRAFFY_WEBHOOK_SECRET_{BOT} из ?bot=,
        fallback TRAFFY_WEBHOOK_SECRET."""
        qb = request.query.get("bot", "")
        secret = ""
        if qb in ("krug", "miner", "hearts", "tasks"):
            secret = os.getenv(f"TRAFFY_WEBHOOK_SECRET_{qb.upper()}", "")
        if not secret:
            secret = os.getenv("TRAFFY_WEBHOOK_SECRET", "")
        if not secret:
            return False
        return hmac.compare_digest(request.headers.get("X-Traffy-Webhook-Secret", ""), secret)

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """{type:'retention', status:'unsubscribed'|'paid', telegram_id, task_id,...}.
        Интересует только unsubscribed — url резолвим по sponsors.ext_id=task_id."""
        status = payload.get("status")
        if payload.get("type") != "retention" or status not in ("unsubscribed", "paid"):
            return []
        try:
            uid = int(payload.get("telegram_id"))
        except (TypeError, ValueError):
            return []
        task_id = str(payload.get("task_id") or "")
        url = ""
        if task_id:
            try:
                async with aiosqlite.connect(sdb.DB_PATH) as d:
                    cur = await d.execute(
                        "SELECT url FROM sponsors WHERE source = 'traffy' AND ext_id = ? LIMIT 1",
                        (task_id,))
                    row = await cur.fetchone()
                if row:
                    url = row[0]
            except Exception:
                pass
        if status == "paid":
            # Фактическая выплата по заданию (USD) — пишем как subscribed+revenue,
            # чтобы tasks-бот мог считать долю юзера от реальной суммы.
            try:
                revenue = float(payload.get("amount_usd") or 0)
            except (TypeError, ValueError):
                revenue = 0.0
            return [SubscriptionEvent(
                source=self.code, user_id=uid, action="subscribed",
                url=url, revenue=revenue, raw=payload)]
        return [SubscriptionEvent(
            source=self.code, user_id=uid, action="unsubscribed",
            url=url, raw=payload)]


register(TraffyAdapter)
