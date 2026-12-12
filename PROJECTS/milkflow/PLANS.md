# Планы MilkFlow

Отметки: `[x]` — сделано, `[/]` — в работе, `[ ]` — не сделано.

## Ф0 — Ядро sponsors_core (готово)
- [x] Схема data/sponsors.db + db.py (services, sponsors, user_subscriptions, subscription_events; upsert_sponsor, record_event)
- [x] models.py: Sponsor, SubscriptionEvent
- [x] base.py: BaseAdapter (issue_sponsors, check_subscriptions, poll_events)
- [x] webhooks.py: aiohttp-сервер на 8080 (POST /sponsors/webhook/{service}, fast-ack, обработка в фоне) + авто-init_db
- [x] config.py: 9 источников, ключи в env, WEBHOOK_PORT / WEBHOOK_BASE_URL
- [x] adapters/piarflow.py — эталон: issue_sponsors, check_subscriptions, verify_subscription, ретраи/маппинг ошибок
- [x] Проверка: health endpoint OK, webhook endpoint отвечает (piarflow = no webhooks — ожидаемо)

## Ф1 — Адаптеры остальных 8 сервисов
- [ ] flyer — проверить доки: есть API выдачи/вебхуки/статистика?
- [ ] subgram
- [ ] linkni
- [ ] traffy
- [ ] tgrass
- [ ] botohub
- [ ] trafsly
- [ ] mgram

## Ф1 — Адаптеры 9 сервисов (по одному за итерацию)
- [ ] piarflow (эталон — перенос существующей логики из ботов в адаптер)
- [ ] flyer
- [ ] subgram
- [ ] linkni
- [ ] traffy
- [ ] tgrass
- [ ] botohub
- [ ] trafsly
- [ ] mgram
- Примечание: для каждого проверить доки — вебхуки или опрос API; формат статистики (доход/подписки/отписки) через API

## Ф2 — Пул
- [ ] Сбор из всех включённых источников, дедуп по chat_id/url
- [ ] Выдача юзеру с учётом истории (не показывать уже подписанное/выданное)
- [ ] Статистика по каждому source через API сервисов
- [ ] Конфиг включения/отключения источников (вплоть до «только milkflow»)

## Ф3 — Интеграция hearts.py (полигон)
- [ ] BotIntegration: show_sponsors / check_subscriptions / on_subscription_event
- [ ] Замена текущей piarflow-логики в hearts на ядро

## Ф4 — Перенос в miner.py и krug.py
- [ ] miner
- [ ] krug
- [ ] Удаление дублированной piarflow-логики из ботов

## Ф5 — MilkFlow MVP (будущее)
- [ ] API для сторонних проектов (выдача спонсоров, приём событий подписок)
- [ ] Личный кабинет партнёра: баланс, начисление 70% по факту через API
- [ ] Attribution по client_id, выплаты

## Ф6 — Рекламодатели MilkFlow
- [ ] Покупка подписок (пакеты, например «10 запусков бота»)
- [ ] source='milkflow' в общем пуле
- [ ] Режим «только мои рекламодатели» (все 9 отключены)

## Ф7 — Прочие системы MilkFlow
- [ ] Система рассылок
- [ ] Обязательные подписки
- [ ] Показы
