"""Единый gate API: можно ли юзеру делать целевое действие.

Бот один раз вызывает check() перед действием (запуск майнера, бросок,
просмотр кружков) и сам рендерит экран по результату — тексты и
клавиатуры остаются на стороне бота (i18n).

    from sponsors_core import gate as sponsor_gate
    g = await sponsor_gate.check(bot, user_id, bot_name=BOT_NAME,
                                 user_db_path=get_db_path(),
                                 channels=CHANNELS, order_channels=ORDER_CHANNELS)
    if g.penalized: ...
    elif not g.own_ok: ...
"""
import logging
from dataclasses import dataclass, field

from . import own as own_core
from . import penalty

logger = logging.getLogger("sponsors.gate")


@dataclass
class GateResult:
    ok: bool = False
    penalized: bool = False            # штраф: ядро + legacy-флаги
    own_ok: bool | None = None         # own-каналы; None — не проверяли
    own_unsubscribed: list = field(default_factory=list)  # отписанные каналы (для кнопок)
    order_ok: bool | None = None       # заказы не нарушены


async def check(bot, user_id: int, *, bot_name: str, user_db_path: str,
                channels: list | None = None, order_channels: list | None = None,
                check_all: bool = False) -> GateResult:
    """Единая проверка перед целевым действием.

    penalized — штраф (user_penalties + legacy-флаги users.db).
    own_ok / own_unsubscribed — обязательные каналы (own_core, Telegram API).
    order_ok — активные заказы не нарушены (own_core).

    check_all=False (default): при активном штрафе own/order не проверяются
    (own_ok=None) — дешевле для экранов «сначала покажи штраф».
    check_all=True: все компоненты считаются всегда — для потоков, которым
    нужны и штраф, и статусы подписок одновременно (check_sponsors_background).
    """
    res = GateResult()
    res.penalized = await penalty.is_active(user_db_path, bot_name, user_id)
    if res.penalized and not check_all:
        return res
    if channels is not None:
        res.own_ok, res.own_unsubscribed, checked = await own_core.check_subscriptions_detail(
            bot, user_id, channels)
        if checked:
            await own_core.record_subs(bot_name, user_id, checked, res.own_unsubscribed or [])
    else:
        res.own_ok = True
    if order_channels:
        res.order_ok = not await own_core.check_order_violation(bot, user_id)
    else:
        res.order_ok = True
    res.ok = (not res.penalized) and bool(res.own_ok) and bool(res.order_ok)
    return res
