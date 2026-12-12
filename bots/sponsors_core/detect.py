"""Общая детекция отписок спонсоров для всех ботов.

Бот передаёт свои активные ссылки и локальные статусы — ядро опрашивает
сервисы через SponsorIntegration и возвращает переходы:
  - penalty_unsub: local 'subscribed' -> API 'unsubscribed' (штраф)
  - free_unsub:    local 'not_counted' -> API иной статус (без штрафа)
"""
import logging

logger = logging.getLogger("sponsors.detect")


async def check_links(integration, user_id: int, links: list[str],
                      local_statuses: dict) -> dict:
    """Проверить ссылки юзера через сервисы.

    Возвращает {"status_map": {url: status}, "penalty_unsub": [url],
               "free_unsub": [url]}. При 429 от API возвращает пустой
    status_map (пропуск цикла), как раньше делали боты.
    """
    out = {"status_map": {}, "penalty_unsub": [], "free_unsub": []}
    if not links:
        return out
    try:
        status_map = await integration.check_user_subscriptions(user_id, links)
    except RuntimeError as e:
        if "429" in str(e):
            logger.info("check_links user=%s: rate limited, skip", user_id)
            return out
        raise
    out["status_map"] = status_map
    for l in links:
        local = local_statuses.get(l)
        st = status_map.get(l)
        if local == "subscribed" and st == "unsubscribed":
            out["penalty_unsub"].append(l)
        elif local == "not_counted" and st and st not in ("subscribed", "not_counted"):
            out["free_unsub"].append(l)
    return out
