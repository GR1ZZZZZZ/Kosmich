# Аудит спонсорской логики — 2026-11 (этап «ядро → единственный источник правды»)

Цель: весь код, связанный со спонсорами, свести к `sponsors_core` + тонкие интеграционные точки в ботах. Документ фиксирует всё найденное для рефактора.

## 1. sponsors_core — текущее состояние

Модули: `__init__.py` (SponsorIntegration), `config.py`, `db.py`, `integration.py`, `penalty.py`, `stats.py`, `webhooks.py`, `adapters/` — 7 адаптеров: flyer, mgram, piarflow, tgrass, traffy, trafsly, botohub. **subgram и linkni из ARCHITECTURE.md отсутствуют** — либо не реализованы, либо выпали из пула (сверить с PLANS.md S6).

### API поверхность (используется ботами)
`startup`, `shutdown`, `get_sponsors_for_user`, `check_user_subscriptions`, `is_penalized`/`has_active_penalty`, `get_service_stats`, `get_piarflow_stats`, `record_subscription_event`, `apply_own_penalty_on_unsubscribe`, `get_full_stats`, `pool_metrics`, `piarflow_metrics`, `local_metrics`, `sponsors_earned`, `sponsor_task_counts`, `user_sponsor_stats`, `get_penalty_metrics`.

### Проблемы ядра
- `webhooks.py` — aiohttp-сервер стартует **внутри hearts.on_startup** на localhost:8080. miner/krug сервер НЕ поднимают → если hearts лежит, вебхуки всех сервисов мертвы; если два бота запущены на одной машине — конфликт порта. Нужен отдельный процесс/точка запуска.
- `_resolve_bot_name` по сервисам разный: tgrass/traffy/mgram — `?bot=` query, trafsly — bot_id, flyer — key_number, piarflow — bot_id. Хрупкая маршрутизация, стоит унифицировать (service + client token → bot_name).
- `legacy apply_penalty_immediate` (piarflow unsub) до сих пор пишет в **локальный users.db** бота — двойная запись штрафов.
- `get_full_stats` возвращает только own+piarflow — устарело после появления multi-service.
- `integration_patch_hearts.py` (70 строк в корне репо) — забытый патч-файл, удалить.
- `subscription_events` пишется не всеми сервисами/не всеми путями → метрики вынуждены делать union с `user_subscriptions`. Нужен инвариант: каждое подтверждённое состояние подписки → событие.
- own-спонсоры (обязательная подписка-гейт) полностью ВНЕ ядра: `own_sponsors.db`, `own_orders.db`, своя механика наград/штрафов — дублирована в каждом боте (см. §3).

## 2. Двойной трекинг — корень всех «через жопу» багов

Два параллельных хранилища фактов подписок:

| Слой | Таблицы | Что пишет | Кто читает |
|---|---|---|---|
| Legacy (per-bot) | `subscription_stats` (user_id,type,action,link), `users.sponsor_links`, `users.pending_sponsor_links`, `users.unsubscribed_links`, `users.sponsor_penalty_notified`, `users.sponsor_statuses`, `users.sponsors_completed_links`, `users.own_active`, `users.sponsors_*` счётчики | insert'ы размазаны по ботам (~21 в miner, ~18 hearts, ~6 krug), свой check-flow | help-статистика, топы, админ-блоки, гейты |
| Core | `sponsors.db`: `user_subscriptions`, `subscription_events`, `user_penalties` | `record_subscription_event`, `check_user_subscriptions`, вебхуки | новые метрики (pool_metrics, sponsor_task_counts, user_sponsor_stats) |

Следствия уже исправленных багов: unique_users=0 (считалось по неполному events), «подписок только piarflow» в топах/помощи, дубли строк в админке, «Вернулись» занижено.

**Решение:** legacy `subscription_stats` type='piarflow'/service-* — вывести из чтения для спонсорской статистики; оставить ТОЛЬКО для own (own — не спонсоры, остаётся локальным) и для `/check <url>` per-link диагностики (или перенести per-link историю в core events — предпочтительно). Колонки `users.sponsor_*` для pf — постепенно заменить чтением core (penalty state уже в `user_penalties`, но `sponsor_penalty_notified`/`unsubscribed_links` всё ещё дублируют `user_penalties` + legacy webhook-запись).

## 3. Дублированная логика в ботах (почти идентичный код ×3)

### miner.py / hearts.py (почти AST-копии)
- `check_sponsors_background` — монстр: читает ~12 колонок users, проверяет own+order+pf, детектит completion/violations/penalties, пишет rewards. ~L2916 miner / ~L3160 hearts.
- `detect_sponsor_violations`, `notify_sponsor_penalty`, `sponsor_penalty_loop` — enforcement-цикл: поллинг отписок → штраф → уведомление.
- `own_orders_loop`, `sync_order_holds`, `award_own_channels_reward`, `check_order_slots`, `count_new_own_subscriptions`, `check_own_channels_subscription`, `own_channels_completed`.
- `sponsors_keyboard`, `combined_sponsors_kb`, `show_subscribe_prompt`, callback-хендлеры спонсоров.
- `format_subscription_stats_block(_async)` — админ-блок (уже частично на core).

### krug.py — свой отдельный мир (own_orders нет, own-каналы есть)
- `get_piarflow_split` (60/40 tab/ad кэш в `users.piarflow_sponsors_json`), `get_piarflow_sponsors`, `get_piarflow_ad_sponsors` — выдача спонсоров в «кружки» (tab) и ad-сообщения после 3 кружков (ad).
- `fetch_piarflow_sponsor_stats`, `update_sponsor_stats_in_db`, `get_sponsor_stats_from_db`, локальная таблица `sponsor_stats`, `piareflow_stats_worker` — **прямые вызовы PiarFlow API в обход ядра**.
- `sponsor_penalty_loop` (L2688), `sponsor_click_callback`, `show_daily_tasks_sponsors`, `ad_sponsors_check_callback` — daily tasks и ad-подписки как отдельные flow со своим `subscription_stats type='piarflow'`.
- TEXTS-ключи `k_*` обязательны для всего user-facing текста (bilingual ru/en).

## 4. Гейты «перед целевым действием» — сейчас размазаны

- miner: перед запуском майнинга — проверка own подписок + pf penalty через `check_sponsors_background`/`sponsor_statuses`.
- hearts: перед броском — аналогично.
- krug: `view_circles` → `has_active_penalty` + `check_sponsors_subscribed` (own only).
- Паттерн «require sponsors ok before action» реализован по-разному в каждом боте, каждый читает свои колонки. → В ядре нужен единый API: `gate_check(user_id, bot_name, context) -> {ok, missing, penalized, message_key}`.

## 5. Что уже централизовано (фундамент есть)

- `pool_metrics`/`piarflow_metrics`/`local_metrics`/`sponsors_earned` — админ-статистика спонсоров (все сервисы, pool-level).
- `sponsor_task_counts(bot_name, since)` — «выполнено заданий» для help/топов/призовых (все сервисы, без own).
- `user_sponsor_stats` — админская карточка юзера по всем сервисам.
- `get_penalty_metrics` — штрафы из `user_penalties`.
- Вебхуки → `record_subscription_event`/`apply_own_penalty_on_unsubscribe`.

## 6. Целевая архитектура (предложение)

```
bots/
├── sponsors_core/           # ЕДИНСТВЕННОЕ место спонсорской логики
│   ├── integration.py       # SponsorIntegration — фасад для ботов
│   ├── pool.py              # выдача спонсоров юзеру (source mix, per-bot quotas)
│   ├── check.py             # verify_subscriptions(user, sponsors) -> статусы
│   ├── gate.py              # NEW: require_ok(user, bot, action) -> GateResult
│   ├── penalty.py           # apply/unsubscribe→penalty, is_penalized, penalty_loop helpers
│   ├── stats.py             # ВСЕ метрики: pool, per-service, per-user, per-bot, tasks
│   ├── webhooks.py          # приём событий → record_* (без записи в users.db ботов)
│   ├── own/                 # NEW?: own-каналы+заказы как плагин ядра (общая механика,
│   │                       #   per-bot конфиг наград: +15мин miner / +3 броска hearts)
│   ├── db.py, config.py, adapters/, models.py
│
├── sponsor_server.py        # NEW: отдельный процесс — webhook-сервер + поллинг-воркеры
│                            #   (не внутри бота! единая точка, один порт)
├── miner.py / hearts.py / krug.py
│   └── тонкие вызовы: on_startup → integration.startup();
│       перед действием → gate.check(); callback'и → integration.*; админка → stats.*
```

### Принципы
1. **Один источник правды** — sponsors.db. Боты не пишут subscription-факты в свои users.db (кроме own-наградных флагов, которые являются игровой механикой, не спонсорской).
2. **Событие = факт**: любой переход subscribed/unsubscribed/not_counted → `subscription_events` + `user_subscriptions`. Проверка инварианта в тесте/админ-диагностике.
3. **Единый gate API**: `await gate.require(user_id, bot_name, ctx)` → бот получает готовый результат и рендерит сообщение сам (i18n на стороне бота).
4. **Штрафы только в `user_penalties`**: убрать `sponsor_penalty_notified`/`unsubscribed_links` как источник правды; оставить как кэш-денормализацию ТОЛЬКО если нужен для горячего пути — и тогда синхронизировать из core.
5. **Сервер отдельно**: webhooks+polling в `sponsor_server.py`, боты получают события через sponsors.db (WAL, polling 1-5с) или Redis — без aiohttp внутри ботов.
6. **krug**: `sponsor_stats`/`fetch_piarflow_sponsor_stats`/`piarflow_stats_worker` → перенести в core stats (per-sponsor stats уже должен быть у адаптера piarflow). 60/40 split — это бизнес-правило krug, оставить в krug, но источник пула — core.
7. **own**: решить — либо `sponsors_core/own/` с per-bot reward-конфигом, либо оставить в ботах но с единым shared-модулем `bots/own_core/`. Заказы уже в общей own_orders.db — механика почти идентична, дублирование кода наибольшее именно здесь.

### Порядок миграции (предложение)
- **Этап 1**: sponsor_server.py — вынести webhook+polling из hearts; убрать legacy-запись apply_penalty_immediate.
- **Этап 2**: gate API + переписать 3 call-site'а (miner start, hearts throw, krug view_circles) на него.
- **Этап 3**: единый penalty pipeline: `sponsor_penalty_loop` ×3 → один воркер в sponsor_server, пишущий user_penalties; боты только читают is_penalized.
- **Этап 4**: own_core — слить дублированные own_orders/own_channels блоки.
- **Этап 5**: krug stats worker → core; добить subscription_stats чтения (перевести /check и остатки на events).
- **Этап 6**: удалить мёртвый код: subscription_stats pf-ветки, users.sponsor_* pf-колонки, integration_patch_hearts.py.

## 7. РЕШЕНИЯ ОТ ЗАКАЗЧИКА (2026-11, сессия рефактора)
- **own → sponsors_core**: перенести ВСЮ own-логику в ядро (не own_core отдельно — ядро уже наполовину содержит own в integration.py). Боты вызывают integration. «Ничего не сломать».
- **sponsor_server.py**: ДА, сделать — убрать 3 копии penalty_loop + webhook-сервер из ботов в один процесс.
- **own_orders — КРИТИЧЕСКАЯ НАХОДКА**: заказы (`/add URL --limit N`, продажа подписок) на самом деле лежат в `users.db` КАЖДОГО бота отдельно (`connect_db()` → miner_users.db/hearts_users.db). Общего `own_orders.db` НЕТ, константы ORDERS_DB нет — комментарии «общая БД пула» ВРУТ. «Единый пул» из PLANS.md S1 НЕ работает: заказ из miner невидим для hearts.
  - **РЕШЕНИЕ заказчика**: оставить фичу, сделать реально общим → перенести own_orders в sponsors_core на общий `data/own_orders.db`. Поведение ИЗМЕНИТСЯ (заказы начнут делиться) — это и есть цель.
  - **МИГРАЦИЯ**: существующие own_orders/own_order_subs в miner_users.db + hearts_users.db надо слить в общий own_orders.db с remap order_id (subs ссылаются на order_id — коллизии между БД). Проверить на сервере, есть ли вообще данные (фича могла быть неиспользована).
- **krug own_orders**: у krug заказов нет вообще (0 упоминаний) — only miner+hearts.

## 8. Открытые вопросы
- ~~Миграция own_orders~~: данных нет (заказчик подтвердил) — own_orders.db создан чистым в ядре.
- sponsor_server на том же ПК — чем держать живым? (сейчас: ручной запуск `python sponsor_server.py`)

## 9. ФАКТИЧЕСКИЙ ПРОГРЕСС РЕФАКТОРА — ЗАКРЫТ

**Рефактор завершён (заказчик подтвердил).** Решения по хвостам:
- reads→`subscription_events` миграция — **WONTFIX/отложено**: dual-write рабочий, выгода только архитектурная, риск сломать daily-награды. Ядро = источник правды для штрафов/пула/кросс-бот статистики; локальная `subscription_stats` = per-bot счётчик механик (задачи, топы, /check).
- subgram/linkni адаптеры — **не нужны** (linkni без API, subgram отказывает по проектам заказчика).

**Верификация перед закрытием:**
- Штрафы → только `user_penalties` (ядро) + legacy-зеркало для UI ✓
- Вебхуки → 7 адаптеров через `sponsor_server.py` :8080 ✓
- «Выполнено заданий» в топах/help → `sponsor_task_counts` (union subscription_events + user_subscriptions, все сервисы) — miner L10297/10578/10580/10727, hearts L9888/10241/10243/10396 ✓; у krug спонсорского топа нет (его «Выполнено заданий» — daily_task_completions, другая механика)
- Статистика админ/юзер → `pool_metrics`/`piarflow_metrics`/`local_metrics`/`user_sponsor_stats`/`sponsors_earned` ✓

**Итоговые коммиты этапов:** own→core 97eb95a…19ed725; sponsor_server 95224f9; penalty unification 9057a5c+53a12d0; gate API b1f61da; krug dead worker ea8c191; dead code 91105e1.
- **Этап own→core (выполнен)**: `sponsors_core/own.py` — все own-спонсоры и own_orders для 3 ботов; `data/own_orders.db` реально общий; боты держат только users-таблицу (награды/лимиты) и кеши. Коммиты 97eb95a…19ed725.
- **Этап 2 — ЧАСТИЧНО (webhook вынесен)**: `bots/sponsor_server.py` — отдельный процесс с webhook app :8080 (healthcheck + хуки под воркеры). hearts больше НЕ биндит порт. **ОТКЛОНЕНИЕ от плана**: `sponsor_penalty_loop` ×3 НЕ переносится в сервер — это per-bot UI/DB логика (клавиатуры, users.db счётчики, own-награды). Его консолидация возможна только после этапов 3–4 (боты на is_penalized), тогда останется per-bot нотификация. Stats-воркеры тоже bot-specific (krug's — own-sponsors → этап 5).
- **Этап 6 — мёртвый код (выполнен частично, честный итог)**: УДАЛЕНО — `sponsors_core/integration_patch_hearts.py` (разовый патч, 0 ссылок), `integration.get_full_stats` и `get_own_stats` (0 вызовов). **НЕ удалено — живой код, проверено grep'ом**: `subscription_stats` читается `sponsors_core/stats.py::local_metrics` (issued/unique) и krug daily-tasks; `users.sponsor_*` колонки — рабочее legacy-зеркало (penalty loop, клавиатуры, /check). Их удаление = только через миграцию reads→`subscription_events`, которая требует проверки паритета событий по каждому flow — вынесено в отдельную задачу, в AUDIT §ниже.
- **Этап 5 — krug stats worker (выполнен как удаление мёртвого кода)**: `piareflow_stats_worker` был **мёртвым** — итерировал OWN_CHANNELS в поиске `sponsor["id"]`, но krug'овский OWN_CHANNELS не содержит id (поля: type/title/url/chat_id/check) → worker ничего не делал каждые 5 мин. Удалены: worker + create_task, `fetch_piarflow_sponsor_stats`/`update_sponsor_stats_in_db`/`get_sponsor_stats_from_db` (0 вызовов кроме worker), `PIARFLOW_API_TOKEN`/`PIARFLOW_API_BASE`, DDL таблицы `sponsor_stats`. `get_piarflow_split`/`_fetch_sponsor_pool` уже на `sponsor_integration` — ядро, 60/40 split остаётся бизнес-правилом krug. **ОТЛОЖЕНО в этап 6**: перевод чтений `subscription_stats` → `subscription_events` — krug пишет 'issued'/'subscribed'/'completed' локально для daily-tasks прогресса и админки; нужна проверка паритета событий по каждому flow, высокий риск.
- **Этап 4 — gate API (выполнен)**: `sponsors_core/gate.py` — `check()` → `GateResult{ok, penalized, own_ok, own_unsubscribed, order_ok}`; `check_all=False` рано выходит по штрафу (дёшево), `True` считает всё (для check_sponsors_background). `penalty.is_active(db, bot, uid)` = core+legacy одним вызовом — `has_active_penalty` ×3 сведены к делегатам. `own.check_subscriptions_detail` отдаёт список отписанных. Call-site'ы: miner/hearts `check_sponsors_background`-эквивалент (own+order блок) и krug `view_circles` переведены на gate.check. Побочные has_active_penalty-вызовы (bonus/promo кнопки) оставлены — они уже на is_active.
- **Этап 3 — ЧАСТИЧНО (penalty unification)**: `apply_penalty_immediate` удалён — webhook пишет ТОЛЬКО `user_penalties` (ядро), ghost-юзеры больше не создаются. `penalty.sync_legacy_flags(db, bot, add_urls)` зеркалит активные штрафы **всех источников** в legacy-флаги: "orphans" (miner/hearts — url добавляется только если detect-фаза его не обработает: не в sponsor_links или статус != subscribed; иначе known_set «съедал» бы нарушение) / "all" (krug — нет detect-фазы, url нужен для кнопок). Латентность webhook→сообщение: miner/hearts ~30с (SPONSOR_PENALTY_CHECK_INTERVAL=30), krug ~60с (было 180). Блокировка мгновенная через is_penalized(). Коммиты 9057a5c + текущий.
