"""Адаптер PiarFlow — эталон для остальных сервисов.

API: https://piarflow.com/v1
- POST /sponsors  {user_id, chat_id} -> {status, sponsors: [{link, status, price, ...}]} — выдача пачки юзеру
- POST /sponsors/check {user_id, links} -> {sponsors: [{link, status}]} — статусы подписок
- Webhook (unsubscribe): POST JSON {tg_user_id, offer_link, status: "unsubscribed", chat_id, bot_id, test}

Auth: Bot API key (Bearer) для traffic endpoints.
Статусы: subscribed / unsubscribed / not_counted
"""
import asyncio
import os

import aiohttp

from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register

API_URL = "https://piarflow.com/v1"


class PiarFlowAdapter(BaseAdapter):
    code = "piarflow"
    has_webhooks = True  # ЕСТЬ unsubscribe webhook

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._webhook_secret = (cfg or {}).get("webhook_secret")  # опционально, если добавят подпись
        self._proxy = (cfg or {}).get("proxy")  # SOCKS5/HTTP proxy URL

    async def _sess(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = None
            if self._proxy and self._proxy.startswith("socks5://"):
                from aiohttp_socks import ProxyConnector
                # Disable SSL for proxy connection to avoid DECRYPTION_FAILED_OR_BAD_RECORD_MAC
                connector = ProxyConnector.from_url(
                    self._proxy,
                    ssl=False,  # Don't verify proxy SSL
                    limit=10,
                    limit_per_host=5,
                    rdns=True,  # Resolve DNS through proxy
                )
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=aiohttp.ClientTimeout(total=30, connect=10)
            )
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    def _api_key(self) -> str:
        """Bot-ключ per-bot: PIARFLOW_API_KEY_{BOT_NAME} -> PIARFLOW_API_KEY.
        Без per-bot ключа все боты атрибутируются к одному pf-боту."""
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"PIARFLOW_API_KEY_{bot}", "")
            if k:
                return k
        return self.cfg.get("api_key", "")

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        """Ретраи + маппинг ошибок на 'empty'."""
        s = await self._sess()
        headers = {
            "Authorization": f"Bearer {self._api_key()}",
            "Content-Type": "application/json",
        }
        for attempt in range(3):
            try:
                async with s.request(method, f"{API_URL}{path}", json=payload, headers=headers) as r:
                    if r.status in (404, 403):  # 403 = blocked account → нет спонсоров
                        return {"status": "empty", "sponsors": []}
                    if r.status in (429, 502) and attempt < 2:
                        await asyncio.sleep(2 ** attempt)
                        continue
                    try:
                        data = await r.json()
                    except Exception:
                        if attempt < 2:
                            await asyncio.sleep(2 ** attempt)
                            continue
                        return {"status": "empty", "sponsors": []}
                    if r.status != 200 or data.get("status") == "error":
                        return {"status": "empty", "sponsors": []}
                    return data
            except aiohttp.ClientError:
                if attempt < 2:
                    await asyncio.sleep(2 ** attempt)
                    continue
                return {"status": "empty", "sponsors": []}
        return {"status": "empty", "sponsors": []}

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        """Выдать спонсоров юзеру: POST /sponsors."""
        payload = {"user_id": user_id}
        if chat_id:
            payload["chat_id"] = chat_id
        if limit:
            payload["max_sponsors"] = limit
        data = await self._request("POST", "/sponsors", payload)
        out = []
        for s in data.get("sponsors", []):
            link = s.get("link")
            if not link:
                continue
            out.append(Sponsor(
                source=self.code,
                url=link,
                title=s.get("title") or "Кликни",
                ext_id=str(s.get("id") or ""),
                reward=float(s.get("price") or 0),
                meta={k: v for k, v in s.items() if k not in ("link", "title", "id", "price", "status")},
            ))
        return out

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        """Батч-проверка: POST /sponsors/check. Возвращает url -> status."""
        if not urls:
            return {}
        data = await self._request("POST", "/sponsors/check", {"user_id": user_id, "links": list(urls)})
        return {s["link"]: s.get("status", "") for s in data.get("sponsors", []) if s.get("link")}

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        st = await self.check_subscriptions(user_id, [sponsor.url])
        return st.get(sponsor.url) == "subscribed"

    async def get_bot_stats(self, bot_id: int) -> dict:
        """Получить статистику конкретного бота через Factory API (user-level API token).
        Возвращает: sold_subs, not_counted, earned, is_active, max_sponsors, api_key, etc.
        """
        from ..config import api_token
        import logging
        logger = logging.getLogger("sponsors.piarflow")
        api_tok = api_token("piarflow")
        if not api_tok:
            logger.warning("PIARFLOW_API_TOKEN not set in env")
            return {"error": "no PIARFLOW_API_TOKEN in env"}
        headers = {"Authorization": f"Bearer {api_tok}", "Content-Type": "application/json"}
        s = await self._sess()
        try:
            logger.info("PIARFLOW get_bot_stats: bot_id=%s, url=%s/factory/bots/%s", bot_id, API_URL, bot_id)
            async with s.request("GET", f"{API_URL}/factory/bots/{bot_id}", headers=headers) as r:
                logger.info("PIARFLOW get_bot_stats response: status=%s", r.status)
                if r.status != 200:
                    body = await r.text()
                    logger.warning("PIARFLOW get_bot_stats failed: %s - %s", r.status, body)
                    return {"error": f"http {r.status}"}
                data = await r.json()
                logger.info("PIARFLOW get_bot_stats data: %s", data)
                return data
        except aiohttp.ClientError as e:
            logger.exception("PIARFLOW get_bot_stats network error")
            return {"error": str(e)}

    async def get_balance(self) -> dict:
        """Общий баланс пользователя: deposited, earned, available_to_withdraw, max_order_charge, bots[]."""
        from ..config import api_token
        import logging
        logger = logging.getLogger("sponsors.piarflow")
        api_tok = api_token("piarflow")
        if not api_tok:
            logger.warning("PIARFLOW_API_TOKEN not set in env")
            return {"error": "no PIARFLOW_API_TOKEN in env"}
        headers = {"Authorization": f"Bearer {api_tok}", "Content-Type": "application/json"}
        s = await self._sess()
        try:
            logger.info("PIARFLOW get_balance: url=%s/balance", API_URL)
            async with s.request("GET", f"{API_URL}/balance", headers=headers) as r:
                logger.info("PIARFLOW get_balance response: status=%s", r.status)
                if r.status != 200:
                    body = await r.text()
                    logger.warning("PIARFLOW get_balance failed: %s - %s", r.status, body)
                    return {"error": f"http {r.status}"}
                data = await r.json()
                logger.info("PIARFLOW get_balance data: %s", data)
                return data
        except aiohttp.ClientError as e:
            logger.exception("PIARFLOW get_balance network error")
            return {"error": str(e)}

    # --- Вебхуки ---

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """Нормализация webhook payload -> SubscriptionEvent.
        Payload: {tg_user_id, offer_link, status, chat_id, bot_id, test}.
        """
        user_id = payload.get("tg_user_id")
        url = payload.get("offer_link", "")
        if payload.get("test") or url == "https://t.me/test":
            return []
        if payload.get("status") != "unsubscribed":
            return []
        chat_id = str(payload.get("chat_id", ""))
        if not user_id or not url:
            return []
        return [SubscriptionEvent(
            source=self.code,
            user_id=int(user_id),
            action="unsubscribed",
            url=url,
            chat_id=chat_id,
            sponsor_row_id=None,  # резолвится в record_event по source+url
            bot_name="",          # заполнит интеграция
            raw=payload,
        )]

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """Пока подписи нет в доках — проверяем обязательные поля.
        Если появятся секрет/подпись — допишем проверку заголовка.
        Ожидаемый формат: X-Piarflow-Signature: sha256=<hmac>
        """
        required = ("tg_user_id", "offer_link", "status")
        if not all(k in payload for k in required):
            return False
        
        # TODO: Когда PiarFlow дадут секрет/подпись — раскомментировать:
        # secret = self._webhook_secret or os.getenv("PIARFLOW_WEBHOOK_SECRET")
        # if secret:
        #     import hmac, hashlib
        #     signature = request.headers.get("X-Piarflow-Signature", "")
        #     if not signature.startswith("sha256="):
        #         return False
        #     expected = hmac.new(secret.encode(), await request.read(), hashlib.sha256).hexdigest()
        #     return hmac.compare_digest(signature[7:], expected)
        
        return True


register(PiarFlowAdapter)
