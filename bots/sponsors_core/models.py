"""Единые модели спонсорского ядра — нормализованный формат для всех источников."""
from dataclasses import dataclass, field


@dataclass
class Sponsor:
    """Спонсор из любого источника (9 сервисов / milkflow)."""
    source: str                    # flyer / subgram / ... / milkflow
    url: str                       # ссылка подписки для юзера
    title: str = ""
    ext_id: str = ""               # id внутри сервиса-источника
    chat_id: str = ""              # id канала, если известен
    reward: float = 0.0            # сколько источник платит за подписку (₽)
    enabled: bool = True
    meta: dict = field(default_factory=dict)


@dataclass
class SubscriptionEvent:
    """Событие подписки/отписки (вебхук или поллинг)."""
    source: str
    user_id: int
    action: str                    # subscribed / unsubscribed
    url: str = ""                  # ссылка, на которую подписались
    chat_id: str = ""
    sponsor_row_id: int | None = None
    revenue: float = 0.0           # сколько источник заплатил за подписку (X)
    payout: float = 0.0            # 70% от revenue (MilkFlow, будущее)
    bot_name: str = ""             # attribution: hearts / miner / krug / ...
    client_id: str = ""            # attribution чужих проектов (будущее)
    raw: dict = field(default_factory=dict)
