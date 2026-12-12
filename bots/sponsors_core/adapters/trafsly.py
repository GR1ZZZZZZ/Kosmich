"""Адаптер Trafsly (api.trafsly.com) — задания за подписки.

API (https://api.trafsly.com, заголовок Auth: <bot_token> — НЕ Bearer):
- POST /api/v1/get-sponsors {user_id, language_code?, is_premium?, max_sponsors?,
  exclude_links?} -> {status, sponsors: [{ads_id, link, type, name, status,
  source?, provider_pool?}]}
  status задания: 'unsubscribed' — нужно выполнить; 'subscribed'/'notgetted' — пропуск.
- POST /api/v1/confirm-subscription {user_id, ads_id, source?, provider_pool?}
  -> {subscribed, credited (RUB), credit_status, already_credited?}
  subscribed=true -> задание выполнено и ОПЛАЧЕНО (идемпотентно).
  subscribed=false -> НЕ трактуем как отписку (может быть 'not verified',
  'sponsor was not shown' и т.п.) — отписки приходят вебхуком.
- GET  /statistic?action=summary|allbots|days|bots -> per-bot статистика.
  summary.periods.all = all-time {subscribers, revenue} (RUB, без комиссии).

Вебхуки (URL в @TrafslyBot -> Кабинет -> Вебхуки, один на бота):
- {"webhooks": [{webhook_id, ads_id, link, user_id, bot_id, status,
  subscribe_date}]}; status: subscribed | unsubscribed | test.
- bot_id = Telegram ID НАШЕГО бота -> маппинг TRAFSLY_BOT_ID_{BOT}.
- Подпись: заголовок Api-Key = ключ вебхука (TRAFSLY_WEBHOOK_SECRET),
  X-Trafsly-Signature = 'sha256=' + HMAC-SHA256(secret, '<ts>.<raw_body>'),
  X-Trafsly-Timestamp в пределах 300 сек.
- webhook_id повторяется при ретраях — дедупликация in-memory.

Маппинг:
- Sponsor.url = link; ext_id = str(ads_id); meta = {ads_id, source,
  provider_pool} — нужны для confirm (у внешних заданий ads_id неуникален).
- check_subscriptions: url -> meta (ads_id/source/provider_pool) ->
  confirm-subscription. subscribed=true -> 'subscribed', иначе пропуск.
- Ключ per-bot: TRAFSLY_API_KEY_{BOT_NAME} -> TRAFSLY_API_KEY.
"""
import hashlib
import hmac
import json
import logging
import os
import time
from pathlib import Path

import aiosqlite
import aiohttp

from ..base import BaseAdapter
from ..models import Sponsor, SubscriptionEvent
from . import register

logger = logging.getLogger("sponsors.trafsly")

API_URL = "https://api.trafsly.com"

_BOT_DB = {
    "krug": "krug_users.db",
    "miner": "miner_users.db",
    "hearts": "hearts_users.db",
}

_SEEN_WEBHOOKS: set[int] = set()
_SEEN_MAX = 10000


class TrafslyAdapter(BaseAdapter):
    code = "trafsly"
    has_webhooks = True

    def __init__(self, cfg: dict | None = None):
        super().__init__(cfg or {})
        self._session: aiohttp.ClientSession | None = None
        self._proxy = (cfg or {}).get("proxy")

    def _key(self) -> str:
        bot = (self.cfg.get("bot_name") or "").upper()
        if bot:
            k = os.getenv(f"TRAFSLY_API_KEY_{bot}", "")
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
        return {"user_id": user_id, "language_code": lang, "is_premium": False}

    # --- выдача спонсоров ---

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        payload = await self._user_ctx(user_id)
        if limit:
            payload["max_sponsors"] = min(int(limit), 20)
        data = await self._request("POST", "/api/v1/get-sponsors", payload)
        sponsors = data.get("sponsors")
        if not isinstance(sponsors, list):
            return []
        out = []
        for o in sponsors:
            if o.get("status") != "unsubscribed":
                continue
            url = o.get("link") or ""
            if not url:
                continue
            out.append(Sponsor(
                source=self.code,
                url=url,
                title=o.get("name") or o.get("type") or "Задание",
                ext_id=str(o.get("ads_id") or ""),
                meta={
                    "ads_id": o.get("ads_id"),
                    "source": o.get("source"),
                    "provider_pool": o.get("provider_pool"),
                    "type": o.get("type"),
                },
            ))
        return out

    # --- проверка подписок ---

    async def _meta_for_urls(self, urls: list[str]) -> dict:
        """url -> meta_json для спонсоров этого сервиса."""
        if not urls:
            return {}
        try:
            from .. import db as sdb
            marks = ",".join("?" for _ in urls)
            async with aiosqlite.connect(sdb.DB_PATH) as d:
                cur = await d.execute(
                    f"SELECT url, meta_json FROM sponsors WHERE source = 'trafsly' AND url IN ({marks})",
                    urls)
                rows = await cur.fetchall()
            return {r[0]: json.loads(r[1] or "{}") for r in rows}
        except Exception:
            return {}

    async def _confirm(self, user_id: int, meta: dict) -> dict:
        payload = {"user_id": user_id, "ads_id": meta.get("ads_id")}
        if meta.get("source"):
            payload["source"] = meta["source"]
        if meta.get("provider_pool"):
            payload["provider_pool"] = meta["provider_pool"]
        return await self._request("POST", "/api/v1/confirm-subscription", payload)

    async def _record_credited(self, user_id: int, url: str, data: dict):
        """credited (RUB) из confirm-subscription -> revenue-событие,
        чтобы tasks-бот считал долю юзера от реальной суммы."""
        try:
            credited = float(data.get("credited") or 0)
        except (TypeError, ValueError):
            credited = 0.0
        bot = self.cfg.get("bot_name") or ""
        if credited <= 0 or not bot:
            return
        try:
            from .. import db as sdb
            await sdb.record_event(SubscriptionEvent(
                source=self.code, user_id=user_id, action="subscribed",
                url=url, revenue=credited, bot_name=bot,
                raw={"credited": credited}))
        except Exception:
            logger.exception("trafsly: credited record failed user=%s url=%s", user_id, url)

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        """url -> 'subscribed' только при subscribed=true. Остальное — пропуск."""
        metas = await self._meta_for_urls(urls)
        result = {}
        for url, meta in metas.items():
            if meta.get("ads_id") is None:
                continue
            data = await self._confirm(user_id, meta)
            if data.get("subscribed") is True:
                result[url] = "subscribed"
                await self._record_credited(user_id, url, data)
        return result

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        meta = sponsor.meta or {}
        if meta.get("ads_id") is None:
            metas = await self._meta_for_urls([sponsor.url])
            meta = metas.get(sponsor.url) or {}
        if meta.get("ads_id") is None:
            return False
        data = await self._confirm(user_id, meta)
        if data.get("subscribed") is True:
            await self._record_credited(user_id, sponsor.url, data)
            return True
        return False

    # --- статистика ---
    # /statistic — АККАУНТ-уровень (все боты аккаунта, включая чужие проекты).
    # Per-bot earned/subs берём из action=allbots по bot_username.

    _BOT_USERNAME = {
        "krug": "KRUG_rebot",
        "miner": "stars_hourly_bot",
        "hearts": "HeartsGameRobot",
    }

    async def _account_request(self, method: str, path: str, payload: dict | None = None) -> dict:
        """Запросы аккаунт-токеном (Authorization: Bearer ft_...)."""
        token = os.getenv("TRAFSLY_API_TOKEN", "")
        if not token:
            return {"error": "no account token"}
        s = await self._sess()
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        url = f"{API_URL}{path}"
        try:
            if method == "GET":
                async with s.get(url, headers=headers) as r:
                    return await r.json(content_type=None)
            async with s.post(url, json=payload or {}, headers=headers) as r:
                return await r.json(content_type=None)
        except Exception as e:
            return {"error": str(e)}

    async def get_stats(self, date: str | None = None) -> dict:
        """allbots -> per-bot {subscribers, revenue} all-time + баланс аккаунта."""
        data = await self._request("GET", "/statistic?action=allbots")
        bots = data.get("bots") or []
        bot_name = (self.cfg.get("bot_name") or "").lower()
        username = os.getenv(f"BOT_USERNAME_{bot_name.upper()}", "") or self._BOT_USERNAME.get(bot_name, "")
        mine = next((b for b in bots if str(b.get("bot_username", "")).lower() == username.lower().lstrip("@")), None)
        # баланс: аккаунт-уровень. /v1/balance (Bearer) -> available_to_withdraw;
        # fallback — POST /api/v1/get-balance по bot Auth (balance - hold_balance).
        bal = {"available_to_withdraw": 0.0}
        acc = await self._account_request("GET", "/v1/balance")
        acc_bal = (acc.get("balance") or {})
        if acc_bal:
            try:
                bal["available_to_withdraw"] = float(acc_bal.get("available_to_withdraw") or 0)
            except (TypeError, ValueError):
                pass
            bal["raw"] = acc_bal
        else:
            gb = await self._request("POST", "/api/v1/get-balance", {})
            try:
                bal["available_to_withdraw"] = max(0.0, float(gb.get("balance") or 0) - float(gb.get("hold_balance") or 0))
            except (TypeError, ValueError):
                pass
            bal["raw"] = gb
        return {
            "balance": bal,
            "total_earned": float((mine or {}).get("revenue") or 0),
            "total_subs": int((mine or {}).get("total_subscribers") or 0),
            "bot_username": username,
            "all_bots": bots,
        }

    # --- вебхуки ---

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """Api-Key header == TRAFSLY_WEBHOOK_SECRET + HMAC-подпись тела."""
        secret = os.getenv("TRAFSLY_WEBHOOK_SECRET", "")
        if not secret:
            return False
        if not hmac.compare_digest(request.headers.get("Api-Key", ""), secret):
            return False
        ts = request.headers.get("X-Trafsly-Timestamp", "")
        sig = request.headers.get("X-Trafsly-Signature", "")
        raw = request.get("raw_body") or ""
        if not ts.isdigit() or abs(time.time() - int(ts)) > 300:
            return False
        expected = "sha256=" + hmac.new(
            secret.encode(), ts.encode() + b"." + raw.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected)

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """{"webhooks": [{webhook_id, ads_id, link, user_id, bot_id, status}]}."""
        events = payload.get("webhooks")
        if not isinstance(events, list):
            return []
        out = []
        # webhook link — финальный t.me URL, а в sponsors хранится go?token редирект.
        # Резолвим канонический url через ext_id=ads_id, иначе record_event не найдёт
        # sponsor_id и user_subscriptions не обновится (статистика «Подписок» = 0).
        ads_ids = [str(e.get("ads_id") or "") for e in events if e.get("ads_id") is not None]
        url_by_ads = {}
        if ads_ids:
            try:
                from .. import db as sdb
                marks = ",".join("?" for _ in ads_ids)
                async with aiosqlite.connect(sdb.DB_PATH) as d:
                    cur = await d.execute(
                        f"SELECT ext_id, url FROM sponsors WHERE source = 'trafsly' AND ext_id IN ({marks})",
                        ads_ids)
                    url_by_ads = {str(r[0]): r[1] for r in await cur.fetchall()}
            except Exception:
                pass
        for e in events:
            wid = e.get("webhook_id")
            if wid is not None:
                wid = int(wid)
                if wid in _SEEN_WEBHOOKS:
                    continue
                _SEEN_WEBHOOKS.add(wid)
                if len(_SEEN_WEBHOOKS) > _SEEN_MAX:
                    _SEEN_WEBHOOKS.clear()
            status = e.get("status")
            if status not in ("subscribed", "unsubscribed"):
                continue  # test и прочее
            try:
                uid = int(e.get("user_id"))
            except (TypeError, ValueError):
                continue
            url = url_by_ads.get(str(e.get("ads_id") or "")) or e.get("link") or ""
            out.append(SubscriptionEvent(
                source=self.code, user_id=uid, action=status,
                url=url, raw=e))
        return out


register(TrafslyAdapter)
