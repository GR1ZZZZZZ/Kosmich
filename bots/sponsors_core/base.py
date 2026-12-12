"""Базовый адаптер источника. Каждый из 9 сервисов реализует этот интерфейс."""
from .models import Sponsor, SubscriptionEvent


class BaseAdapter:
    code: str = ""                # flyer / subgram / ...
    has_webhooks: bool = False    # сервис умеет слать вебхуки или только опрос API

    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or {}

    # --- источники данных (реализуются адаптером) ---

    async def fetch_sponsors(self) -> list[Sponsor]:
        """Статический каталог спонсоров (для сервисов с общим списком)."""
        return []

    async def issue_sponsors(self, user_id: int, chat_id: int | None = None, limit: int | None = None) -> list[Sponsor]:
        """Выдать пачку спонсоров конкретному юзеру (модель PiarFlow-подобных сервисов)."""
        return []

    async def check_subscriptions(self, user_id: int, urls: list[str]) -> dict:
        """Батч-проверка: url -> статус ('subscribed' / 'not_counted' / ...)."""
        return {}

    async def poll_events(self) -> list[SubscriptionEvent]:
        """Опрос API — fallback для сервисов без вебхуков / догон пропущенного."""
        return []

    async def verify_subscription(self, user_id: int, sponsor: Sponsor) -> bool:
        """Подписан ли юзер на спонсора (по запросу, кнопка «Проверить»)."""
        return False

    async def get_stats(self, date: str | None = None) -> dict:
        """Статистика сервиса за день: доход, подписки, отписки."""
        return {}

    # --- вебхуки ---

    async def parse_webhook(self, payload: dict) -> list[SubscriptionEvent]:
        """Нормализация payload сервиса в SubscriptionEvent."""
        return []

    def verify_webhook_signature(self, request, payload: dict) -> bool:
        """Валидация подписи. Без секрета — пропускаем (можно добавить IP-фильтр)."""
        return not self.cfg.get("webhook_secret")
