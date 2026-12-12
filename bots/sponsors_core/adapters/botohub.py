"""Адаптер BotoHub (botohub.me) — спонсоры/задания за подписки.

API (https://botohub.me, заголовок Auth: <uuid_token> — НЕ Bearer):
- POST /get-tasks-extended {chat_id, max_op?, only_has_check, excluded_ids?, gender?, age?}
    -> {tasks: [{url, resource_id, completed}], completed, skip, fake?}
  Основной эндпоинт: completed-флаги по каждому спонсору, выполненные не пропадают.
- POST /get-tasks {chat_id, is_task:true, skip} — режим «по одному заданию» (не используем).

Привязка спонсоров к юзеру — 5 минут: повторные запросы возвращают тот же список
с актуальными completed. Вебхуков и API статистики/баланса НЕТ —
has_webhooks=False, отписки ловятся только поллингом check_subscriptions.

Маппинг:
- Sponsor.url = task.url; ext_id/chat_id = resource_id; reward = 0 (цены в API нет).
- check_subscriptions: повторный /get-tasks-extended -> completed=true => subscribed,
  completed=false => unsubscribed (core отфильтрует «никогда не подписанные»).
- Ключ per-bot: BOTOHUB_API_KEY_{BOT_NAME} -> BOTOHUB_API_KEY.
"""
import logging
import os

import aiosqlite
import aiohttp

from .. import db as sdb
from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register
from .traffy import _usd_rub_rate

logger = logging.getLogger("sponsors.botohub")

API_URL = "https://botohub.me"
# Ставка за подписку — в кабинете @botohubbot (по умолчанию ₽, можно USD через env)
PAY_PER_SUB_RUB = float(os.getenv("BOTOHUB_PAY_PER_SUB_RUB", "0.8"))
PAY_PER_SUB_USD = float(os.getenv("BOTOHUB_PAY_PER_SUB_USD", "0") or 0)


class BotoHubAdapter(BaseAdapter):
    code = "botohub"
    has_webhooks = False

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._proxy = (cfg or {}).get("proxy")

    def _key(self) -> str:
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"BOTOHUB_API_KEY_{bot}", "")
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

    async def _request(self, path: str, payload: dict) -> dict:
        s = await self._sess()
        headers = {"Auth": self._key(), "Content-Type": "application/json"}
        for attempt in range(3):
            try:
                async with s.post(f"{API_URL}{path}", json=payload, headers=headers) as r:
                    try:
                        return await r.json(content_type=None)
                    except Exception:
                        if attempt < 2:
                            import asyncio
                            await asyncio.sleep(2 ** attempt)
                            continue
                        return {"error": f"http {r.status}"}
            except Exception as e:
                if attempt < 2:
                    import asyncio
                    await asyncio.sleep(2 ** attempt)
                    continue
                return {"error": str(e)}
        return {"error": "network"}

    async def _tasks(self, user_id: int) -> list[dict]:
        """POST /get-tasks-extended -> список {url, resource_id, completed}.
        only_has_check=true без max_op — иначе API форсит only_has_check=false."""
        data = await self._request("/get-tasks-extended", {
            "chat_id": int(user_id),
            "only_has_check": True,
        })
        tasks = data.get("tasks")
        return tasks if isinstance(tasks, list) else []

    # --- выдача спонсоров ---

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        tasks = await self._tasks(user_id)
        out = []
        for t in tasks:
            url = t.get("url") or ""
            if not url or not url.startswith(("http://", "https://")) or t.get("completed"):
                continue
            out.append(Sponsor(
                source=self.code,
                url=url,
                title=url,
                ext_id=str(t.get("resource_id") or ""),
                chat_id=str(t.get("resource_id") or ""),
                reward=PAY_PER_SUB_USD if PAY_PER_SUB_USD else PAY_PER_SUB_RUB,
                meta={"resource_id": t.get("resource_id"), "completed": t.get("completed")},
            ))
            if limit and len(out) >= int(limit):
                break
        return out

    # --- проверка подписок ---

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        """url -> status по completed-флагам /get-tasks-extended."""
        wanted = set(urls)
        result = {}
        for t in await self._tasks(user_id):
            url = t.get("url") or ""
            if url not in wanted:
                continue
            result[url] = "subscribed" if t.get("completed") else "unsubscribed"
        return result

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        for t in await self._tasks(user_id):
            if (t.get("url") or "") == sponsor.url:
                return bool(t.get("completed"))
        return False

    # --- статистика / вебхуки ---

    async def get_stats(self, date: str | None = None) -> dict:
        """API статистики/баланса у BotoHub нет — оцениваем заработок:
        DISTINCT (user_id, url) subscribed-событий × BOTOHUB_PAY_PER_SUB_USD × курс ЦБ.
        Цену подписки задаёт покупатель — реальный чек смотри в ЛК, скорректируй env."""
        bot = (self.cfg.get("bot_name") or "").lower()
        subs = 0
        try:
            async with aiosqlite.connect(sdb.DB_PATH) as db:
                cur = await db.execute(
                    """SELECT COUNT(*) FROM (
                           SELECT DISTINCT user_id, url FROM subscription_events
                           WHERE source='botohub' AND action='subscribed' AND bot_name=?)""",
                    (bot,))
                subs = (await cur.fetchone())[0] or 0
        except Exception:
            logger.exception("botohub get_stats count failed (bot=%s)", bot)
        rate = 0.0
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as sess:
                rate = await _usd_rub_rate(sess)
        except Exception:
            pass
        if not rate:
            rate = float(os.getenv("BOTOHUB_USD_RUB_RATE", "0") or 0)
        if PAY_PER_SUB_USD:
            earned_usd = subs * PAY_PER_SUB_USD
            earned_rub = earned_usd * rate
        else:
            earned_rub = subs * PAY_PER_SUB_RUB
            earned_usd = earned_rub / rate if rate else 0.0
        return {
            "total_subs": subs,
            "pay_per_sub_usd": PAY_PER_SUB_USD or (PAY_PER_SUB_RUB / rate if rate else 0),
            "pay_per_sub_rub": PAY_PER_SUB_RUB,
            "usd_rub_rate": rate,
            "total_earned_usd": round(earned_usd, 4),
            "total_earned_rub": round(earned_rub, 2),
            # API баланса нет — считаем выведенным всё заработанное (похер на точность)
            "available_usd": round(earned_usd, 4),
            "available_rub": round(earned_rub, 2),
        }

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        return False

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        return []


register(BotoHubAdapter)
