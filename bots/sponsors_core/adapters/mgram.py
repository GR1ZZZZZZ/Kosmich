"""Адаптер MGRAM (api.mgram.biz) — задания за подписки/старты ботов.

Bot API (https://api.mgram.biz, Authorization: Bearer <bot_key>):
- POST /tasks            {user_id, limit} -> {skip, tasks: [{id,title,link,button_text,reward,status}]}
- POST /tasks/check      {user_id}        -> то же + earned/reward_pending (RUB)
- GET  /earnings                          -> {today, pending, total_earned} RUB
- GET  /balance                           -> {balance, held_balance} RUB
- POST /tasks/webhook  {url}              -> {secret, events} — вебхук регистрируется на бота

Вебхуки на /sponsors/webhook/mgram:
- task.completed — задание выполнено (subscribed, reward в payload)
- task.refunded  — возврат за задание (72ч холд: юзер отписался -> unsubscribed)

Подпись: X-MGRAM-Signature = HMAC-SHA256(secret, "{timestamp}.{raw_body}").
Секрет per-bot: MGRAM_WEBHOOK_SECRET_{BOT}. Таймстамп — из заголовка
X-MGRAM-Timestamp (или поля timestamp в теле, на всякий случай).

Маппинг:
- Sponsor.url = task.link; reward = task.reward (RUB); ext_id = task.id.
- check_subscriptions: POST /tasks/check, матч по link; completed->subscribed,
  refunded->unsubscribed, прочие статусы пропускаем.
- Ключ per-bot: MGRAM_API_KEY_{BOT_NAME} -> MGRAM_API_KEY.
"""
import hashlib
import hmac
import json
import logging
import os

import aiohttp

from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register

logger = logging.getLogger("sponsors.mgram")

API_URL = "https://api.mgram.biz"


def _dig(d: dict, *keys):
    """Достать первое непустое значение по списку ключей из dict или вложенного data."""
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None


class MgramAdapter(BaseAdapter):
    code = "mgram"
    has_webhooks = True

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._proxy = (cfg or {}).get("proxy")

    def _key(self) -> str:
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"MGRAM_API_KEY_{bot}", "")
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

    async def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._key()}", "Content-Type": "application/json"}

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        """POST/GET к API. Возвращает data-поле ответа или {'error': ...}."""
        s = await self._sess()
        for attempt in range(3):
            try:
                if method == "GET":
                    async with s.get(f"{API_URL}{path}", headers=await self._headers()) as r:
                        data = await r.json(content_type=None)
                else:
                    async with s.post(f"{API_URL}{path}", json=payload or {}, headers=await self._headers()) as r:
                        data = await r.json(content_type=None)
                if isinstance(data, dict) and data.get("ok") is False:
                    return {"error": (data.get("error") or {}).get("code") or "api_error"}
                return (data or {}).get("data") or {}
            except Exception as e:
                if attempt < 2:
                    import asyncio
                    await asyncio.sleep(2 ** attempt)
                    continue
                return {"error": str(e)}
        return {"error": "network"}

    # --- выдача спонсоров ---

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        payload = {"user_id": user_id}
        if limit:
            payload["limit"] = min(int(limit), 10)
        data = await self._request("POST", "/tasks", payload)
        tasks = data.get("tasks")
        if not isinstance(tasks, list):
            return []
        out = []
        for t in tasks:
            url = t.get("link") or ""
            if not url:
                continue
            try:
                reward = float(t.get("reward") or 0)
            except (TypeError, ValueError):
                reward = 0.0
            out.append(Sponsor(
                source=self.code,
                url=url,
                title=t.get("title") or t.get("button_text") or "Задание",
                ext_id=str(t.get("id") or ""),
                reward=reward,
                meta={
                    "task_id": t.get("id"),
                    "button_text": t.get("button_text"),
                    "status": t.get("status"),
                },
            ))
        return out

    # --- проверка подписок ---

    async def _task_statuses(self, user_id: int) -> dict:
        """POST /tasks/check -> {link: status} для всех актуальных заданий юзера."""
        data = await self._request("POST", "/tasks/check", {"user_id": user_id})
        tasks = data.get("tasks")
        if not isinstance(tasks, list):
            return {}
        out = {}
        for t in tasks:
            url = t.get("link") or ""
            st = t.get("status") or t.get("state") or ""
            if url and st:
                out[url] = st
        return out

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        statuses = await self._task_statuses(user_id)
        wanted = set(urls)
        result = {}
        for url, st in statuses.items():
            if url not in wanted:
                continue
            if st == "completed":
                result[url] = "subscribed"
            # refunded/pending/прочие — без перехода, не возвращаем:
            # refunded ≠ отписка юзера, штрафовать нельзя
        return result

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        statuses = await self._task_statuses(user_id)
        return statuses.get(sponsor.url) == "completed"

    # --- статистика ---

    async def get_stats(self, date: str | None = None) -> dict:
        """GET /earnings + /balance — всё в RUB, per-bot (ключ бота)."""
        earnings = await self._request("GET", "/earnings")
        balance = await self._request("GET", "/balance")
        return {"earnings": earnings, "balance": balance}

    # --- вебхуки ---

    def _secrets(self) -> list[tuple[str, str]]:
        """[(bot_name, secret)] — per-bot секреты + общий. bot_name '' = неизвестен."""
        out = []
        for bot in ("KRUG", "MINER", "HEARTS", "TASKS"):
            k = os.getenv(f"MGRAM_WEBHOOK_SECRET_{bot}", "")
            if k:
                out.append((bot.lower(), k))
        k = os.getenv("MGRAM_WEBHOOK_SECRET", "")
        if k:
            out.append(("", k))
        return out

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """X-MGRAM-Signature: HMAC-SHA256(secret, "{timestamp}.{raw_body}").
        Проверяем все известные секреты и варианты таймстампа.
        При совпадении кладём имя бота в payload['_bot_name'] для атрибуции."""
        secrets = self._secrets()
        if not secrets:
            return False
        sig_header = request.headers.get("X-MGRAM-Signature", "")
        if not sig_header:
            return False
        sig = sig_header.split("=", 1)[-1].strip() if "=" in sig_header else sig_header.strip()
        sig = sig.removeprefix("sha256=").strip()
        raw = request.get("raw_body") or ""
        ts_candidates = [
            request.headers.get("X-MGRAM-Timestamp", ""),
            request.headers.get("X-Timestamp", ""),
            str(payload.get("timestamp") or payload.get("ts") or ""),
            "",
        ]
        for bot_name, secret in secrets:
            for ts in ts_candidates:
                for msg in (f"{ts}.{raw}".encode(), raw.encode()):
                    digest = hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()
                    if hmac.compare_digest(digest, sig):
                        if bot_name:
                            payload["_bot_name"] = bot_name
                        return True
        return False

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """События task.completed / task.refunded -> SubscriptionEvent.
        Формат полей у MGRAM не задокументирован детально — достаём defensively."""
        ev_type = _dig(payload, "event", "type", "event_type") or ""
        d = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        task = d.get("task") if isinstance(d.get("task"), dict) else {}
        user_id = _dig(d, "user_id", "tg_user_id", "from_id") or _dig(task, "user_id")
        if not user_id:
            logger.info("mgram webhook: no user_id in payload keys=%s", list(payload.keys()))
            return []
        url = _dig(task, "link", "url") or _dig(d, "link", "url") or ""
        try:
            reward = float(_dig(task, "reward") or _dig(d, "reward") or 0)
        except (TypeError, ValueError):
            reward = 0.0
        if ev_type == "task.completed":
            return [SubscriptionEvent(
                source=self.code, user_id=int(user_id), action="subscribed",
                url=url, revenue=reward, raw=payload)]
        if ev_type == "task.refunded":
            # refunded = возврат задачи рекламодателем (массовые batch-возвраты
            # случаются без отписки юзера) — НЕ отписка, штраф не вешаем.
            return [SubscriptionEvent(
                source=self.code, user_id=int(user_id), action="refunded",
                url=url, revenue=reward, raw=payload)]
        return []


register(MgramAdapter)
