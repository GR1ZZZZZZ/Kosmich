"""Адаптер Flyer (api.flyerhubs.com) — задания/обязательная подписка.

Bot API (POST api.flyerhubs.com, {"key": ...}):
- /get_me            — данные ключа (type, key_number, bot_id)
- /get_tasks         — выдача заданий юзеру {user_id, limit} -> [{signature, task, price, links[], name, status, resource_id}]
- /check_task        — статус задания по signature -> incomplete/abort/waiting/complete/unavailable

Вебхуки (POST на наш /sponsors/webhook/flyer):
- {"type":"test"}
- {"type":"sub_completed","key_number":N,"data":{"user_id":ID}} — пройдена обязательная подписка
- {"type":"new_status","key_number":N,"data":{"status":"abort","user_id":ID,"signature":"...","link":"https://t.me/..."}} — отписка от канала задания

Отправитель вебхуков: IP 192.146.138.60 (единственная проверка подписи).

Маппинг на спонсорскую модель:
- Sponsor.url = первая ссылка задания (links[0]); ext_id/signature в meta.
- check_subscriptions работает по signature (не по url) — сигнатуры хранятся в sponsors.meta_json.
- Статусы: complete/waiting -> subscribed, abort/incomplete/unavailable -> unsubscribed.

Client API (api.flyerhubs.com/client, ключ клиента FLYER_CLIENT_KEY) — статистика/баланс,
не привязан к bot-ключам.
"""
import os

import aiosqlite
import aiohttp

from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register

API_URL = "https://api.flyerhubs.com"
WEBHOOK_IP = "192.146.138.60"

# check_task status -> наш статус
_STATUS_MAP = {
    "complete": "subscribed",
    "waiting": "subscribed",  # выполнено, ожидает оплаты — как у piarflow: зачитываем сразу, abort снимет
    "abort": "unsubscribed",
    "unavailable": "not_counted",  # задание мертво — не блокируем и не штрафуем
}


class FlyerAdapter(BaseAdapter):
    code = "flyer"
    has_webhooks = True

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._proxy = (cfg or {}).get("proxy")

    def _key(self) -> str:
        """Bot-ключ per-bot: FLYER_API_KEY_{BOT_NAME} -> FLYER_API_KEY."""
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"FLYER_API_KEY_{bot}", "")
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

    async def _request(self, path: str, payload: dict | None = None) -> dict:
        """POST к bot API. Возвращает распарсенный json или {'error': ...}."""
        s = await self._sess()
        body = {"key": self._key()}
        if payload:
            body.update(payload)
        for attempt in range(3):
            try:
                async with s.post(f"{API_URL}{path}", json=body) as r:
                    if r.status in (429, 502) and attempt < 2:
                        import asyncio
                        await asyncio.sleep(2 ** attempt)
                        continue
                    try:
                        return await r.json()
                    except Exception:
                        if attempt < 2:
                            import asyncio
                            await asyncio.sleep(2 ** attempt)
                            continue
                        return {"error": f"http {r.status}"}
            except aiohttp.ClientError:
                if attempt < 2:
                    import asyncio
                    await asyncio.sleep(2 ** attempt)
                    continue
                return {"error": "network"}
        return {"error": "network"}

    async def _client_request(self, path: str, payload: dict | None = None) -> dict:
        """POST к client API — нужен FLYER_CLIENT_KEY (аккаунт владельца ботов)."""
        key = os.getenv("FLYER_CLIENT_KEY", "")
        if not key:
            return {"error": "no FLYER_CLIENT_KEY"}
        s = await self._sess()
        body = {"key": key}
        if payload:
            body.update(payload)
        try:
            async with s.post(f"{API_URL}/client{path}", json=body) as r:
                return await r.json()
        except Exception as e:
            return {"error": str(e)}

    # --- выдача спонсоров ---

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        payload = {"user_id": user_id}
        if limit:
            payload["limit"] = min(int(limit), 10)
        data = await self._request("/get_tasks", payload)
        tasks = data.get("result")
        if not isinstance(tasks, list):
            return []
        out = []
        for t in tasks:
            # «perform action» — API-задания без подписки: price=0, check_task вечно
            # incomplete, ссылка ведёт на api.flyerpartners.com (в браузере мертва)
            if str(t.get("task") or "").strip().lower() == "perform action":
                continue
            links = t.get("links") or []
            url = links[0] if links else ""
            if not url or not url.startswith(("http://", "https://")):
                continue
            out.append(Sponsor(
                source=self.code,
                url=url,
                title=t.get("name") or t.get("task") or "Задание",
                ext_id=str(t.get("signature") or ""),
                chat_id=str(t.get("resource_id") or ""),
                reward=float(t.get("price") or 0),
                meta={
                    "signature": t.get("signature"),
                    "task": t.get("task"),
                    "links": links,
                    "status": t.get("status"),
                    "resource_id": t.get("resource_id"),
                },
            ))
        return out

    # --- проверка подписок ---

    async def _signature_for_url(self, url: str) -> str:
        """Найти signature задания по url в общей БД sponsors."""
        try:
            from .. import db as sdb
            async with aiosqlite.connect(sdb.DB_PATH) as d:
                cur = await d.execute(
                    "SELECT meta_json FROM sponsors WHERE source = 'flyer' AND url = ?", (url,))
                row = await cur.fetchone()
            if row:
                import json
                meta = json.loads(row[0] or "{}")
                return meta.get("signature") or ""
        except Exception:
            pass
        return ""

    async def _signature_for_user(self, user_id: int, url: str) -> str:
        """Signature из user_subscriptions.ext_id — она персональна для (bot_key, user_id).
        Глобальный sponsors.meta_json хранит подпись последнего выдавшего — чужая не работает."""
        bot = (self.cfg.get("bot_name") or "")
        try:
            from .. import db as sdb
            async with aiosqlite.connect(sdb.DB_PATH) as d:
                cur = await d.execute(
                    """SELECT us.ext_id FROM user_subscriptions us
                       JOIN sponsors s ON s.id = us.sponsor_id
                       WHERE us.user_id = ? AND us.bot_name = ? AND us.source = 'flyer' AND s.url = ?
                       ORDER BY us.updated_at DESC LIMIT 1""",
                    (user_id, bot, url))
                row = await cur.fetchone()
            if row and row[0]:
                return row[0]
        except Exception:
            pass
        return await self._signature_for_url(url)

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        """url -> status через /check_task по per-user signature."""
        result = {}
        for url in urls:
            sig = await self._signature_for_user(user_id, url)
            if not sig:
                continue
            data = await self._request("/check_task", {"user_id": user_id, "signature": sig})
            if "result" not in data:
                continue  # транспортная ошибка — не трогаем статус
            st = data.get("result")
            if st is None:
                # signature incorrect/expired — задание мертво, не штрафуем
                result[url] = "not_counted"
                continue
            if st == "incomplete":
                continue  # задание не выполнено: не блокируем, продолжаем проверять
            result[url] = _STATUS_MAP.get(st, "unsubscribed")
        return result

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        sig = (sponsor.meta or {}).get("signature") or sponsor.ext_id
        if not sig:
            return False
        data = await self._request("/check_task", {"user_id": user_id, "signature": sig})
        return _STATUS_MAP.get(data.get("result"), "unsubscribed") == "subscribed"

    # --- статистика (client API) ---

    async def get_stats(self, date: str | None = None) -> dict:
        """Профиль клиента: balance/retention/free + статистика amount за 24h."""
        prof = await self._client_request("/profile")
        stats = await self._client_request("/profile/statistics", {"type": "amount", "period": "24h"})
        return {"profile": prof, "stats_24h": stats}

    # --- вебхуки ---

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """{type, key_number, data:{...}} -> SubscriptionEvent."""
        etype = payload.get("type")
        data = payload.get("data") or {}
        if etype == "test":
            return []
        user_id = data.get("user_id")
        if not user_id:
            return []
        if etype == "sub_completed":
            # Обязательная подписка пройдена; ссылки нет — событие без url
            return [SubscriptionEvent(
                source=self.code, user_id=int(user_id), action="subscribed",
                url="", raw=payload)]
        if etype == "new_status" and data.get("status") == "abort":
            return [SubscriptionEvent(
                source=self.code, user_id=int(user_id), action="unsubscribed",
                url=data.get("link", ""), chat_id=str(data.get("resource_id") or ""),
                raw=payload)]
        return []

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """У Flyer нет секретной подписи — доверяем только IP отправителя.
        Через ngrok реальный IP приходит в X-Forwarded-For."""
        xff = request.headers.get("X-Forwarded-For", "")
        remote = (xff.split(",")[0].strip() if xff else "") or (request.remote or "")
        return remote == WEBHOOK_IP


register(FlyerAdapter)
