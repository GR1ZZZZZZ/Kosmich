"""Адаптер Flowly (flowly.guru) — спонсорские задания.

API: https://flowly.guru/api/v1 (предположительно по паттернам остальных)
- POST /sponsors/issue {user_id, chat_id, limit} -> выдача спонсоров
- POST /sponsors/check {user_id, links} -> проверка статусов
- Webhook (unsubscribe): POST JSON {user_id, link, status: "unsubscribed", chat_id, bot_id}

Auth: Bot API key (Bearer) для traffic endpoints.
Статусы: subscribed / unsubscribed / not_counted
"""
import asyncio
import os

import aiohttp

from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register

API_URL = "https://flowly.guru/api/v1"


class FlowlyAdapter(BaseAdapter):
    code = "flowly"
    has_webhooks = True

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._webhook_secret = (cfg or {}).get("webhook_secret")
        self._proxy = (cfg or {}).get("proxy")

    async def _sess(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = None
            if self._proxy and self._proxy.startswith("socks5://"):
                from aiohttp_socks import ProxyConnector
                connector = ProxyConnector.from_url(
                    self._proxy,
                    ssl=False,
                    limit=10,
                    limit_per_host=5,
                    rdns=True,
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
        """Bot-ключ per-bot: FLOWLY_API_KEY_{BOT_NAME} -> FLOWLY_API_KEY."""
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"FLOWLY_API_KEY_{bot}", "")
            if k:
                return k
        return self.cfg.get("api_key", "")

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        s = await self._sess()
        headers = {
            "Authorization": f"Bearer {self._api_key()}",
            "Content-Type": "application/json",
        }
        for attempt in range(3):
            try:
                async with s.request(method, f"{API_URL}{path}", json=payload, headers=headers) as r:
                    if r.status in (404, 403):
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
        """Выдать спонсоров юзеру: POST /sponsors/issue."""
        payload = {"user_id": user_id}
        if chat_id:
            payload["chat_id"] = chat_id
        if limit:
            payload["max_sponsors"] = limit
        data = await self._request("POST", "/sponsors/issue", payload)
        out = []
        for s in data.get("sponsors", []):
            link = s.get("link")
            if not link:
                continue
            out.append(Sponsor(
                source=self.code,
                url=link,
                title=s.get("title") or "Задание",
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

    # --- Вебхуки ---

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """Нормализация webhook payload -> SubscriptionEvent.
        Payload: {user_id, link, status, chat_id, bot_id, test}.
        """
        user_id = payload.get("user_id")
        url = payload.get("link", "")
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
            sponsor_row_id=None,
            bot_name="",
            raw=payload,
        )]

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """Проверка обязательных полей.
        Ожидаемый формат: X-Flowly-Signature: sha256=<hmac>
        """
        required = ("user_id", "link", "status")
        if not all(k in payload for k in required):
            return False

        # TODO: Когда Flowly дадут секрет/подпись — раскомментировать:
        # secret = self._webhook_secret or os.getenv("FLOWLY_WEBHOOK_SECRET")
        # if secret:
        #     import hmac, hashlib
        #     signature = request.headers.get("X-Flowly-Signature", "")
        #     if not signature.startswith("sha256="):
        #         return False
        #     expected = hmac.new(secret.encode(), await request.read(), hashlib.sha256).hexdigest()
        #     return hmac.compare_digest(signature[7:], expected)

        return True


# --- статистика ---

    async def get_stats(self, date: str | None = None) -> dict:
        """Статистика Flowly: баланс и заработок через /profile/statistics."""
        # Профиль с балансом
        prof = await self._request("GET", "/profile")
        # Статистика за 24h или общая
        stats = await self._request("GET", "/profile/statistics")
        
        # Извлекаем нужные поля: total_earned (рубли), available (рубли)
        total_earned = 0.0
        available = 0.0
        
        if isinstance(stats, dict):
            result = stats.get("result") or stats
            total_earned = float(result.get("total_earned") or result.get("earned") or 0)
            available = float(result.get("available") or result.get("balance") or 0)
        
        return {
            "total_earned_rub": total_earned,
            "available_rub": available,
            "profile": prof,
            "statistics": stats,
        }


register(FlowlyAdapter)