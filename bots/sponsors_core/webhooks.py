"""aiohttp-сервер вебхуков: POST /sponsors/webhook/{service}.

Запуск: python -m sponsors_core.webhooks  (порт 8080, снаружи — через ngrok/localtunnel).
"""
import asyncio
import json
import logging
import os

from aiohttp import web

from . import db, penalty
from .adapters import get_adapter
from .config import WEBHOOK_PORT

logger = logging.getLogger("sponsors.webhooks")

# bot_id -> bot_name mapping from env vars
_PIARFLOW_BOT_ID_MAP = {
    int(os.getenv("PIARFLOW_BOT_ID_KRUG", "0")): "krug",
    int(os.getenv("PIARFLOW_BOT_ID_MINER", "0")): "miner",
    int(os.getenv("PIARFLOW_BOT_ID_HEARTS", "0")): "hearts",
    int(os.getenv("PIARFLOW_BOT_ID_TASKS", "0")): "tasks",
    int(os.getenv("PIARFLOW_BOT_ID", "0")): "krug",  # fallback
}
_KNOWN_BOTS = ("krug", "miner", "hearts", "tasks")

async def handle_webhook(request: web.Request) -> web.Response:
    service = request.match_info["service"]
    adapter = get_adapter(service)
    if adapter is None or not adapter.has_webhooks:
        return web.json_response({"ok": False, "error": "unknown service"}, status=404)
    raw = await request.text()
    try:
        payload = json.loads(raw)
    except Exception:
        payload = {"raw": raw}
    request["raw_body"] = raw  # для HMAC-проверок (mgram и др.)
    if not adapter.verify_webhook_signature(request, payload):
        return web.json_response({"ok": False, "status": False, "error": "bad signature"}, status=403)
    # ?bot=<name> в URL вебхука — атрибуция для сервисов без bot_id в payload (tgrass и др.)
    qb = request.query.get("bot", "")
    if qb in _KNOWN_BOTS:
        payload["_bot_name"] = qb
    # быстрый ack — обработка в фоне, сервисы не любят долгие ответы
    asyncio.create_task(_process(adapter, payload, service))
    # Flyer валидирует вебхук тестовым событием и ждёт именно {"status": true}
    return web.json_response({"ok": True, "status": True})


def _resolve_bot_name(payload: dict, service: str = "") -> str:
    """Extract bot identifier from payload and map to bot_name.
    piarflow -> bot_id (env PIARFLOW_BOT_ID_*), flyer -> key_number (env FLYER_KEY_NUMBER_*)."""
    if service == "tgrass":
        bn = payload.get("_bot_name")
        if bn in _KNOWN_BOTS:
            return bn
        return "krug"
    if service == "traffy":
        bn = payload.get("_bot_name")
        if bn in _KNOWN_BOTS:
            return bn
        return "krug"
    if service == "mgram":
        # Секрет вебхука per-bot: verify_webhook_signature кладёт '_bot_name'
        bn = payload.get("_bot_name")
        if bn in _KNOWN_BOTS:
            return bn
        return "krug"
    if service == "linkni":
        # bot attribution через sub_code: '{bot}_{slot}'
        sc = str(payload.get("sub_code") or "")
        bot = sc.split("_", 1)[0]
        if bot in _KNOWN_BOTS:
            return bot
        return "krug"
    if service == "trafsly":
        # bot_id = Telegram ID нашего бота внутри webhooks[0]
        wh = payload.get("webhooks") or []
        bid = wh[0].get("bot_id") if wh else payload.get("bot_id")
        if bid is not None:
            for bot in ("KRUG", "MINER", "HEARTS", "TASKS"):
                try:
                    if int(os.getenv(f"TRAFSLY_BOT_ID_{bot}", "0")) == int(bid):
                        return bot.lower()
                except (ValueError, TypeError):
                    pass
        return "krug"
    if service == "flyer":
        kn = payload.get("key_number")
        if kn is not None:
            for bot in ("KRUG", "MINER", "HEARTS", "TASKS"):
                try:
                    if int(os.getenv(f"FLYER_KEY_NUMBER_{bot}", "0")) == int(kn):
                        return bot.lower()
                except (ValueError, TypeError):
                    pass
        return "krug"
    if service == "flowly":
        # bot attribution через bot_id в payload
        bot_id = payload.get("bot_id")
        if bot_id:
            for bot in ("KRUG", "MINER", "HEARTS", "TASKS"):
                try:
                    if int(os.getenv(f"FLOWLY_BOT_ID_{bot}", "0")) == int(bot_id):
                        return bot.lower()
                except (ValueError, TypeError):
                    pass
        return "krug"
    bot_id = payload.get("bot_id")
    if bot_id:
        try:
            return _PIARFLOW_BOT_ID_MAP.get(int(bot_id), "krug")
        except (ValueError, TypeError):
            pass
    return "krug"  # default fallback


async def _process(adapter, payload: dict, service: str = ""):
    try:
        bot_name = _resolve_bot_name(payload, service)
        payload["_bot_name"] = bot_name  # адаптеры могут использовать при разборе (tgrass)
        events = await adapter.parse_webhook(payload)
        for ev in events:
            ev.bot_name = bot_name
            prior_sub = False
            if ev.action == "unsubscribed":
                prior_sub = await penalty.was_subscribed(bot_name, ev.user_id, ev.source, ev.url)
            await db.record_event(ev)
            # Штраф/снятие — только в ядре (user_penalties). Legacy-флаги в users.db
            # ботов зеркалирует сам бот через penalty.sync_legacy_flags в своём цикле.
            if ev.action == "unsubscribed":
                if prior_sub:
                    await penalty.apply_penalty(bot_name, ev.user_id, ev.source, ev.url)
                    logger.info("Applied penalty for user %d from %s webhook (bot=%s, url=%s)", ev.user_id, ev.source, bot_name, ev.url)
                else:
                    logger.info("Skip penalty for user %d from %s webhook: never subscribed (bot=%s, url=%s)", ev.user_id, ev.source, bot_name, ev.url)
            elif ev.action == "subscribed" and ev.url:
                await penalty.clear_penalty(bot_name, ev.user_id, url=ev.url, source=ev.source)
        if events:
            logger.info("%s webhook: %d events (bot=%s)", adapter.code, len(events), bot_name)
    except Exception:
        logger.exception("webhook processing failed for %s", adapter.code)


async def _init_db(app: web.Application):
    await db.init_db()


async def health(request: web.Request) -> web.Response:
    return web.json_response({"ok": True})


def build_app() -> web.Application:
    app = web.Application()
    app.on_startup.append(_init_db)
    app.router.add_get("/", health)
    app.router.add_post("/sponsors/webhook/{service}", handle_webhook)
    return app


def main():
    logging.basicConfig(level=logging.INFO)
    web.run_app(build_app(), port=WEBHOOK_PORT)


if __name__ == "__main__":
    main()
