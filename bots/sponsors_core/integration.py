"""Полная интеграция спонсорской системы: own + внешние сервисы (piarflow + 8).

Боты вызывают ТОЛЬКО эти методы:
    from sponsors_core import sponsor_integration
    
    await sponsor_integration.startup()                    # при старте бота
    sponsors = await sponsor_integration.get_sponsors_for_user(user_id, chat_id)
    statuses = await sponsor_integration.check_user_subscriptions(user_id, urls)
    stats = await sponsor_integration.get_service_stats("piarflow")  # для /stats
    await sponsor_integration.handle_unsubscribe(user_id, url)  # ручной fallback
    await sponsor_integration.shutdown()                   # при остановке
    # Статистика: sponsors_core.stats (pool_metrics/piarflow_metrics/user_sponsor_stats)
"""
import asyncio
import json
import logging
import os
import time
from collections import Counter
from pathlib import Path
from typing import Optional

import aiosqlite

from . import db, config, penalty
from .models import Sponsor, SubscriptionEvent
from .adapters import get_adapter, all_adapters

logger = logging.getLogger("sponsors.integration")


class SponsorIntegration:
    def __init__(self, bot_name: str, webhook_base_url: str = "", piarflow_bot_id: int = 0, proxy: str = ""):
        self.bot_name = bot_name
        self.webhook_base_url = webhook_base_url or config.WEBHOOK_BASE_URL
        # Use bot-specific PIARFLOW_BOT_ID_* env var, fallback to generic PIARFLOW_BOT_ID
        env_bot_id = os.getenv(f"PIARFLOW_BOT_ID_{bot_name.upper()}", os.getenv("PIARFLOW_BOT_ID", "0"))
        self.piarflow_bot_id = piarflow_bot_id or int(env_bot_id)
        self._proxy = proxy
        self._pool_task: Optional[asyncio.Task] = None
        self._own_sponsors_cache: list[dict] = []
        self._adapters: list = []  # Store adapter instances for cleanup
        # Cache for get_sponsors_for_user: {user_id: (timestamp, sponsors_list)}
        self._sponsors_cache: dict[int, tuple[float, list[Sponsor]]] = {}
        self._cache_ttl = 10.0  # seconds

    # ========== LIFECYCLE ==========

    async def startup(self):
        """Инициализация при старте бота: init DB, загрузка own-спонсоров."""
        await db.init_db()
        await self._load_own_sponsors()
        # Pre-create adapters with proxy + bot_name for reuse (per-bot API keys)
        proxy_cfg = {"proxy": self._proxy, "bot_name": self.bot_name} if self._proxy else {"bot_name": self.bot_name}
        self._adapters = all_adapters(proxy_cfg)
        logger.info("[%s] SponsorIntegration started (piarflow_bot_id=%s)", self.bot_name, self.piarflow_bot_id)

    async def shutdown(self):
        if self._pool_task:
            self._pool_task.cancel()
            try:
                await self._pool_task
            except asyncio.CancelledError:
                pass
        for ad in self._adapters:
            await ad.close()
        self._adapters.clear()
        logger.info("[%s] SponsorIntegration stopped", self.bot_name)

    async def _load_own_sponsors(self):
        """Загрузка own-спонсоров из общей БД own_sponsors.db (read-only)."""
        import os
        DATA_DIR = Path(__file__).resolve().parent.parent / "data"
        SPONSORS_DB = os.getenv("OWN_SPONSORS_DB_PATH", str(DATA_DIR / "own_sponsors.db"))
        try:
            async with aiosqlite.connect(SPONSORS_DB) as sdb:
                cur = await sdb.execute(
                    "SELECT sponsor_type, title, url, chat_id, check_required, enabled FROM own_sponsors WHERE enabled=1"
                )
                rows = await cur.fetchall()
                self._own_sponsors_cache = [
                    {"type": r[0], "title": r[1], "url": r[2], "chat_id": r[3], "check_required": r[4], "enabled": r[5]}
                    for r in rows
                ]
                logger.info("[%s] Loaded %d own sponsors", self.bot_name, len(self._own_sponsors_cache))
        except Exception:
            logger.exception("[%s] Failed to load own sponsors", self.bot_name)
            self._own_sponsors_cache = []

    # ========== OWN СПОНСОРЫ (исправленная логика) ==========

    def get_own_sponsors(self) -> list[dict]:
        """Все включённые own-спонсоры (для гейта перед действием)."""
        return [s for s in self._own_sponsors_cache if s["enabled"]]

    def get_own_sponsors_for_check(self, user_id: int) -> list[dict]:
        """Own-спонсоры, на которые нужно проверить подписку (check_required=True и валидный chat_id)."""
        res = []
        for s in self._own_sponsors_cache:
            if not s["enabled"] or not s.get("check_required", True):
                continue
            chat_id = s.get("chat_id", "")
            if chat_id and str(chat_id).lstrip("-").isdigit():
                res.append(s)
        return res

    async def check_own_subscriptions(self, bot, user_id: int) -> tuple[bool, int, list[dict]]:
        """Проверить подписку юзера на own-спонсоры (check_required).
        Возвращает: (all_subscribed, unsub_count, unsubscribed_list).
        """
        sponsors = self.get_own_sponsors_for_check(user_id)
        if not sponsors:
            return True, 0, []
        
        unsub = []
        for s in sponsors:
            try:
                member = await bot.get_chat_member(chat_id=int(s["chat_id"]), user_id=user_id)
                if member.status not in ("member", "administrator", "creator"):
                    unsub.append(s)
            except Exception:
                # ошибка проверки — не считаем отпиской
                pass
        return len(unsub) == 0, len(unsub), unsub

    # ========== ВНЕШНИЕ СЕРВИСЫ (piarflow + 8) ==========

    async def get_sponsors_for_user(self, user_id: int, chat_id: int, limit: int = 6,
                                    surface: str | None = "pool") -> list[Sponsor]:
        """Получить спонсоров для юзера из всех внешних источников (issue_sponsors).
        Использует кэш с TTL для уменьшения вызовов внешних API."""
        now = time.time()
        cached = self._sponsors_cache.get(user_id)
        if cached and (now - cached[0]) < self._cache_ttl:
            return cached[1][:limit]

        service_lists = []
        per_service = []
        eligible = [ad for ad in self._adapters
                    if not (ad.code == "piarflow" and not self.piarflow_bot_id)
                    and hasattr(ad, "issue_sponsors")]

        async def _issue(ad):
            try:
                return ad.code, await ad.issue_sponsors(user_id, chat_id, limit), None
            except Exception:
                logger.exception("[%s] issue_sponsors failed for %s", self.bot_name, ad.code)
                return ad.code, [], "ERR"

        results = await asyncio.gather(*(_issue(ad) for ad in eligible))
        for code, sponsors, err in results:
            for sp in sponsors:
                await db.upsert_sponsor(sp)
            filtered = await self._filter_new_sponsors(user_id, sponsors)
            if filtered:
                service_lists.append(filtered)
            per_service.append(f"{code}={len(sponsors)}->{len(filtered)}" if not err else f"{code}=ERR")
        # Round-robin по сервисам: каждый получает слоты пропорционально наличию
        # офферов, иначе первые адаптеры всегда забивают limit и хвост не показывается.
        shown = []
        round_i = 0
        while len(shown) < limit:
            progressed = False
            for lst in service_lists:
                if round_i < len(lst):
                    shown.append(lst[round_i])
                    progressed = True
                    if len(shown) >= limit:
                        break
            if not progressed:
                break
            round_i += 1
        total = sum(len(l) for l in service_lists)
        logger.info("[%s] get_sponsors user=%s: %s total=%d shown=%d",
                    self.bot_name, user_id, ", ".join(per_service) or "none", total, len(shown))
        for sp in shown:
            try:
                await db.mark_issued(self.bot_name, user_id, sp.source, sp.url, sp.ext_id or "")
                if surface:
                    await db.record_shown(self.bot_name, user_id, sp.source, sp.url, surface)
            except Exception:
                pass
        # Cache the result
        self._sponsors_cache[user_id] = (now, shown)
        return shown

    async def _filter_new_sponsors(self, user_id: int, sponsors: list[Sponsor]) -> list[Sponsor]:
        """Убрать спонсоров, на которых юзер уже подписан или которые уже выдавались этим ботом."""
        if not sponsors:
            return []
        d = await db.connect()
        filtered = []
        for sp in sponsors:
            sid = await db.find_sponsor_id(sp.source, sp.url)
            if sid:
                cur = await d.execute(
                    """SELECT status FROM user_subscriptions
                       WHERE user_id = ? AND sponsor_id = ? AND bot_name = ?""",
                    (user_id, sid, self.bot_name)
                )
                row = await cur.fetchone()
                # 'issued' не блокирует повторную выдачу — только реальные подписки
                if not row or row[0] not in ("subscribed", "unsubscribed"):
                    filtered.append(sp)
        await d.close()
        return filtered

    async def check_user_subscriptions(self, user_id: int, urls: list[str]) -> dict[str, str]:
        """Батч-проверка подписок по URL через все адаптеры. Возвращает url -> status.
        Побочно снимает core-штрафы по url, подтверждённым как subscribed."""
        result = {}
        per_src = {}
        for ad in self._adapters:
            if not hasattr(ad, "check_subscriptions"):
                continue
            try:
                st = await ad.check_subscriptions(user_id, urls)
                result.update(st)
                if st:
                    per_src[ad.code] = dict(Counter(st.values()))
            except Exception:
                logger.exception("[%s] check_subscriptions failed for %s", self.bot_name, ad.code)
        # TTL: issued-спонсоры старше 72ч, по которым адаптеры молчат — мёртвые.
        # Без этого zombie-задания (напр. flyer perform action -> incomplete навсегда)
        # висят в pending у юзера бесконечно. not_counted→subscribed promotion
        # в ботах сохраняет шанс на позднее подтверждение.
        try:
            d = await db.connect()
            cur = await d.execute(
                """SELECT s.url FROM user_subscriptions us
                   JOIN sponsors s ON s.id = us.sponsor_id
                   WHERE us.user_id = ? AND us.bot_name = ? AND us.status = 'issued'
                     AND us.updated_at < datetime('now', '-72 hours')""",
                (user_id, self.bot_name))
            stale = {r[0] for r in await cur.fetchall()}
            await d.close()
            expired = [u for u in stale if u in urls and u not in result]
            for u in expired:
                result[u] = "not_counted"
            if expired:
                per_src["ttl"] = {"not_counted": len(expired)}
        except Exception:
            logger.exception("[%s] stale sponsor expiry failed for user %s", self.bot_name, user_id)
        if urls or result:
            breakdown = ", ".join(f"{k}={v}" for k, v in Counter(result.values()).items()) or "empty"
            srcs = " ".join(f"{c}:{dict(sorted(v.items()))}" for c, v in per_src.items())
            logger.info("[%s] check_subscriptions user=%s: %d urls -> %s | %s",
                        self.bot_name, user_id, len(urls), breakdown, srcs)
        if result:
            try:
                cleared = await penalty.sync_penalties(self.bot_name, user_id, result)
                if cleared:
                    logger.info("[%s] penalties cleared for user %s: %s", self.bot_name, user_id, cleared)
            except Exception:
                logger.exception("[%s] penalty sync failed for user %s", self.bot_name, user_id)
            await self._record_checked_subscriptions(user_id, result)
        return result

    async def _record_checked_subscriptions(self, user_id: int, statuses: dict):
        """Записать события по результатам проверки подписок.
        subscribed — если ещё не subscribed (сервисы без webhook на выполнение).
        unsubscribed — только при переходе subscribed->unsubscribed
        (ловит пропущенные вебхуки; не штрафует за никогда не подписанные)."""
        for url, status in statuses.items():
            if status not in ("subscribed", "unsubscribed"):
                continue
            try:
                d = await db.connect()
                cur = await d.execute(
                    "SELECT id, source FROM sponsors WHERE url = ?", (url,))
                row = await cur.fetchone()
                if not row:
                    await d.close()
                    continue
                sponsor_id, source = row
                cur = await d.execute(
                    """SELECT status FROM user_subscriptions
                       WHERE user_id = ? AND sponsor_id = ? AND bot_name = ?""",
                    (user_id, sponsor_id, self.bot_name))
                r = await cur.fetchone()
                await d.close()
                cur_status = r[0] if r else None
                if status == "subscribed" and cur_status == "subscribed":
                    continue
                if status == "unsubscribed" and cur_status != "subscribed":
                    continue
                await self.record_subscription_event(SubscriptionEvent(
                    source=source, user_id=user_id, url=url,
                    action=status, sponsor_row_id=sponsor_id))
            except Exception:
                logger.exception("[%s] record checked subscription failed for user %s", self.bot_name, user_id)

    # ========== ШТРАФЫ (ядро) ==========

    async def is_penalized(self, user_id: int) -> bool:
        """Активен ли штраф за отписку (любой внешний сервис) в этом боте."""
        return await penalty.is_penalized(self.bot_name, user_id)

    async def active_penalties(self, user_id: int) -> list[dict]:
        return await penalty.active_penalties(self.bot_name, user_id)

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        """Проверить подписку на конкретного спонсора."""
        # Reuse cached adapter
        ad = next((a for a in self._adapters if a.code == sponsor.source), None)
        if ad and hasattr(ad, "verify_subscription"):
            return await ad.verify_subscription(user_id, sponsor)
        return False

    # ========== СОБЫТИЯ (вебхуки + ручные) ==========

    async def handle_unsubscribe(self, user_id: int, url: str, source: str = ""):
        """Обработать отписку (ручной fallback, если вебхук не сработал)."""
        # Reuse cached adapter
        ad = next((a for a in self._adapters if a.code == source), None) if source else None
        if not ad:
            d = await db.connect()
            cur = await d.execute("SELECT source FROM sponsors WHERE url = ?", (url,))
            row = await cur.fetchone()
            await d.close()
            if row:
                ad = next((a for a in self._adapters if a.code == row[0]), None)
        if ad and hasattr(ad, "parse_webhook"):
            events = await ad.parse_webhook({
                "tg_user_id": user_id,
                "offer_link": url,
                "status": "unsubscribed",
                "chat_id": "",
                "bot_id": self.piarflow_bot_id if ad.code == "piarflow" else 0,
                "_bot_name": self.bot_name,
            })
            for ev in events:
                ev.bot_name = self.bot_name
                prior_sub = ev.action == "unsubscribed" and await penalty.was_subscribed(
                    self.bot_name, ev.user_id, ev.source, ev.url)
                await db.record_event(ev)
                if ev.action == "unsubscribed":
                    if prior_sub:
                        await penalty.apply_penalty(self.bot_name, ev.user_id, ev.source, ev.url)
                elif ev.action == "subscribed" and ev.url:
                    await penalty.clear_penalty(self.bot_name, ev.user_id, url=ev.url, source=ev.source)

    async def record_subscription_event(self, event: SubscriptionEvent):
        """Записать событие подписки/отписки (из вебхука или ручной проверки)."""
        event.bot_name = self.bot_name
        prior_sub = event.action == "unsubscribed" and await penalty.was_subscribed(
            self.bot_name, event.user_id, event.source, event.url)
        await db.record_event(event)
        if event.action == "unsubscribed":
            if prior_sub:
                await penalty.apply_penalty(self.bot_name, event.user_id, event.source, event.url)
        elif event.action == "subscribed" and event.url:
            await penalty.clear_penalty(self.bot_name, event.user_id, url=event.url, source=event.source)

    async def apply_own_penalty_on_unsubscribe(self, user_id: int, url: str, penalty_callback):
        """При отписке от own-спонсора: записать событие + вызвать penalty_callback(bot, user_id).
        penalty_callback — функция бота, которая выдаёт штраф (останавливает майнер/кружки и т.д.).
        """
        await self.handle_unsubscribe(user_id, url, source="own")
        # penalty_callback вызывается в боте после этого метода

    # ========== СТАТИСТИКА (для /stats) ==========

    async def get_service_stats(self, source: str) -> dict:
        """Статистика произвольного сервиса через его адаптер (get_stats)."""
        ad = next((a for a in self._adapters if a.code == source), None)
        if not ad or not hasattr(ad, "get_stats"):
            return {"ok": False, "error": f"{source} stats unavailable"}
        try:
            return {"ok": True, **await ad.get_stats()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    async def get_piarflow_stats(self) -> dict:
        """Статистика PiarFlow: bot_stats + balance."""
        if not self.piarflow_bot_id:
            return {"ok": False, "error": "PIARFLOW_BOT_ID not set"}
        
        # Reuse cached adapter instead of creating new one
        ad = None
        for a in self._adapters:
            if a.code == "piarflow":
                ad = a
                break
        if not ad or not hasattr(ad, "get_bot_stats"):
            return {"ok": False, "error": "piarflow adapter not available"}
        
        try:
            bot_stats = await ad.get_bot_stats(self.piarflow_bot_id)
            balance = await ad.get_balance()
            # API возвращает обёртки {"status":"ok","bot":{...}} и {"balance":{...},"totals":{...}} — разворачиваем
            if isinstance(bot_stats.get("bot"), dict):
                bot_stats = bot_stats["bot"]
            totals = balance.get("totals", {})
            if isinstance(balance.get("balance"), dict):
                balance = balance["balance"]
            return {"ok": True, "bot": bot_stats, "balance": balance, "totals": totals}
        except Exception as e:
            return {"ok": False, "error": str(e)}