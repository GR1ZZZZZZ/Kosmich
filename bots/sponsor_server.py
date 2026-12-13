"""sponsor_server.py — отдельный процесс спонсорского ядра.

Запуск:  python sponsor_server.py   (из каталога bots/, нужен .env рядом)

Содержит:
- aiohttp webhook-сервер POST /sponsors/webhook/{service} (порт WEBHOOK_PORT, default 8080)
- GET / — healthcheck

Боты НЕ поднимают webhook-сервер у себя — только этот процесс.
ngrok/localtunnel направляется на WEBHOOK_PORT этой машины.

TODO(этап 3+): сюда же переедут bot-agnostic polling-воркеры ядра
(сейчас stats/penalty воркеры остаются в ботах — они зависят от
users.db и UI конкретного бота).
"""
import asyncio
import logging
import sys
from pathlib import Path

# .env лежит в корне репо (на уровень выше bots/)
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
try:
    from dotenv import load_dotenv
    load_dotenv(_ENV_PATH)
except ImportError:
    for line in _ENV_PATH.read_text(encoding="utf-8").splitlines() if _ENV_PATH.exists() else []:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            import os
            os.environ.setdefault(k.strip(), v.strip())

sys.path.insert(0, str(Path(__file__).resolve().parent))

from aiohttp import web  # noqa: E402

from sponsors_core.webhooks import build_app  # noqa: E402
from sponsors_core.config import WEBHOOK_PORT  # noqa: E402
from sponsors_core import own  # noqa: E402


async def _extra_workers(app: web.Application):
    """Фоновые задачи ядра (пока пусто — задел под polling-воркеры)."""
    return


async def _init_own_db(app: web.Application):
    """Инициализация own_sponsors.db + own_orders.db."""
    await own.init_dbs()


async def on_startup(app: web.Application):
    await _extra_workers(app)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = build_app()
    app.on_startup.append(on_startup)
    app.on_startup.append(_init_own_db)
    web.run_app(app, host="0.0.0.0", port=WEBHOOK_PORT, print=None)


if __name__ == "__main__":
    main()
