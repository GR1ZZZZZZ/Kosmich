# SESSION_CONTEXT.md

## Current State Summary
This file serves as a concise summary of the current state across all projects and ongoing tasks to ensure context is maintained in case of session reset or loss.

### Miner
**Key Goals:**
- Довести до отсутствия багов в спонсорской логике.
- Запустить и выйти на 300–500 ₽/день.

**Open Tasks:**
- Проверить реальный сценарий работы с подписками и выплатами.
- Перебалансировать механики серии и топов.

**Last Known State:**
- Последние изменения: исправление логики авто-проверки подписок и дублирующих начислений.
- **2026-11-26**: Админ-панель: «Финансы» — формат krug (Доход / Расход / Прибыль, расход = только выводы), в «Статистике» блок Финансы = Заработано (PIARFLOW) / Выведено / Чистая прибыль; в «Контент» добавлены выданные звёзды и время по промокодам, убран блок «Очередь». Исправлен разбор ответов PiarFlow (`sponsors_core`) — статистика API больше не по нулям. **Исправлена миграция: добавлена колонка `activity_bonus_was_removed` в hearts.py и miner.py (SQLite error on admin_bonus callback).**

### Hearts
**Key Goals:**
- Довести до отсутствия багов в спонсорской логике.
- Проверить и оптимизировать механику выплат.

**Open Tasks:**
- Проверить реальный сценарий работы с подписками и выплатами.
- Перебалансировать механики серии и топов.

**Last Known State:**
- Последние изменения: исправление Stars оплаты — использование create_invoice_link + edit message (как в krug.py) вместо send_invoice. Исправлена ошибка TelegramBadRequest entity parsing. Исправлен process_payment_amount (ручной ввод суммы) — тоже использует create_invoice_link + кнопка оплаты, удаляет сообщение пользователя. deposit_callback сохраняет ID меню, process_payment_amount удаляет старое меню при показе кнопки оплаты (чистка мусора).
- **2026-11-26**: Админ-панель: «Финансы» — формат krug (Доход / Расход / Прибыль, расход = только выводы), в «Статистике» блок Финансы = Пополнения / Заработано (PIARFLOW) / Выведено / Чистая прибыль; в «Контент» добавлен блок промокодов (активных, использований, выдано звёзд и попыток). Исправлен разбор ответов PiarFlow (`sponsors_core`) — статистика API больше не по нулям. Нужна проверка на сервере после перезапуска.

### Cas
**Key Goals:**
- Рефакторинг кода для улучшения архитектуры.
- Доведение до стабильной работы всех механик.

**Open Tasks:**
- Завершить рефакторинг `play_core` и `play_session_core`.
- Проверить и исправить оставшиеся баги.
- Реализовать SHARX статистику и топы.

**Last Known State:**
- Последние изменения: обновлен xRocket API токен; добавлен xrocket_withdraw (1.5% комиссия vs 3% CryptoBot); withdrawal_method пробрасывается через FSM state; cas_host.py синхронизирован. Stars payment в cas_host.py: теперь запрашивает сумму, затем создает invoice link с кнопкой оплаты (как в krug/cas); исправлен xRocket invoice handling (dict vs object). Stars deposit текст показывает точную сумму в $ (например: "100 ⭐ = 1.00 $"). Исправлена логика пополнения: CryptoBot использует USD fiat (не RUB), xRocket — USD≈USDT 1:1 (убрали *2). Пользователь вводит $, инвойс создается в $/USDT. cas.py приведен к единому паттерну с cas_host.py: единый deposit callback, payment_provider в state, единый process_multicurrency_invoice, create_xrocket_invoice helper. Добавлена кнопка "Прямой перевод по адресу" (icon 5312014881677934423, success) во все клавиатуры пополнения/вывода во всех ботах с алертом "Временно недоступно". В krug.py кнопка добавлена после xRocket, перед Stars в всех клавиатурах выбора провайдера (buy_amount_callback, prem_pay_callback, show_amount_selection). В cas.py и cas_host.py клавиатуры deposit/withdraw приведены к тому же порядку: СБП → CryptoBot|xRocket → Прямой перевод → Stars → Назад.

### Krug (NEW)
**Key Goals:**
- MVP для монетизации видео-кружков (video notes)
- Полная поддержка RU/EN языков
- Запуск и получение первых доходов

### Tasks
**Key Goals:**
- Исправить дубликаты задач в очереди при проверке/пропуске
- Довести спонсорскую логику до стабильности

**Open Tasks:**
- Testing: verify duplicate tasks fix works in real scenario
- Verify new sponsors are properly fetched and added to queue

**Last Known State:**
- **2026-12-12**: Fixed help_screen/ref_screen/back_to_card: single edit_message_text with InputRichMessage(html=..., media=[...]) instead of edit_message_media + edit_message_text sequence. Removed fallback sending new message. Rich messages can't be edited from photo messages - must use rich_message with media param. Replaced h1 with bold. task_skip/task_check fetch new sponsors after pos+=1.

**Open Tasks:**
- Тестирование платежей (Stars + coins)
- Настройка модерации контента
- Реферальная программа и вывод средств

**Last Known State:**
- Реализован полный функционал: лента кружков, профиль, магазин, подписки, настройки ленты/языка/уведомлений, правила/FAQ
- Полная билингвальная поддержка (RU/EN) через TEXTS словарь
- Исправлены ошибки: "message is not modified", toast-уведомления, URL-кнопка поддержки
- Создана документация: PROJECTS/krug/ARCHITECTURE.md, PROJECTS/krug/CHANGELOG.md
- Пополнение CryptoBot/xRocket: USD/USDT (конвертация из RUB через живой курс). Консистентно с cas/cas_host.
- **2026-11-21**: Исправлены проблемы редактирования профиля:
  - `process_edit_author_photo`: теперь корректно сохраняет фото и отображает обновлённый профиль через edit_message_caption
  - `process_edit_author_desc`: теперь использует правильный message вместо callback_query, редактирует сообщение через desc_prompt_msg_id
  - `toggle_author_profile_details`: добавлен callback answer для подтверждения кнопки "Подробнее"
  - `show_author_profile_screen`: исправлена неопределённая переменная `desc` в блоке "profile under review"

**Last Known State (2026-12-01):**
- FSM storage migrated from MemoryStorage to SQLite: `SqliteFSMStorage(BaseStorage)` persists all FSM state+data to `fsm_states` table in krug_users.db — all ~70 FSM handlers survive restarts. Active msg IDs already in DB (active_msg_id/lang_msg_id/ad_msg_id). Feed ad = hard gate until sponsor subscribe or ad-free purchase. Daily tasks detection fixed (type mapping, unixepoch dates, per-day dedup). View-fee ordering fixed in next_circle/send_random_circle. Sponsor view rewards count only subscribed links.

**Last Known State (2026-11-28):**
- krug.py: полный i18n-проход — ~900 хардкод-строк заменены на TEXTS[lang]; премиум-перки и 24 дефолтных daily-task имени переводятся через ключи (`render_perks`, `task_name`); транзакции переводятся при отображении (`tx_desc`, `tx_type_label`); исправлено ~60 функций, где lang использовался до присвоения; тексты спонсоров показывают формулу `N × per = total`; добавлено логирование статусов в piarflow:check/ad_sponsors:check. Коммит 332ef48.

**Last Known State (2026-11-23):**
- Fixed media log channel auto-learn to only accept the hardcoded MEDIA_LOG_CHAT_ID
- Added LastActivityMiddleware to track user online status (5 min / 24h / 30d) in admin overview
- Fixed bot.edit_message_text calls to use keyword arguments (chat_id, message_id) instead of positional
- Changed finance stats in admin overview from "today" to "all-time" (topups, premium purchases, author earnings, withdrawals, profit)
- Separated sponsor stats: "Подписок" (completed subscriptions) vs "Выдано просмотров" (issued views) for both OWN and PIARFLOW
- Updated PLANS.md to reflect actual completed status - most phases are done, Phase 11 (balance separation RUB/coins) is next key priority
- All admin panels use pre-formatted <pre> tables with fmt_row/fmt_section helpers

**Last Known State (2026-11-24): SponsorIntegration unified + hearts.py full admin panel**
- Created `bots/sponsors_core/` package with models, DB, base adapter, config, webhooks, PiarFlow adapter, integration layer
- SponsorIntegration class — single entry point for all bots: get_sponsors_for_user(), check_user_subscriptions(), get_full_stats(), handle_unsubscribe(), startup(), shutdown()
- PiarFlow adapter (reference) — issue_sponsors, check_subscriptions, verify_subscription, get_bot_stats, get_balance, webhook parsing
- All three bots (hearts.py, miner.py, krug.py) fully integrated — import SponsorIntegration, create instance with bot_name and piarflow_bot_id, startup/shutdown
- Replaced ALL direct PiarFlow API calls (piarflow_request, check_piarflow_subscriptions, get_piarflow_ad_sponsors, get_piarflow_ad_sponsors) with sponsor_integration methods
- SSL/Proxy fix: PiarFlowAdapter uses SOCKS5 proxy via aiohttp_socks.ProxyConnector with ssl=False. Added proxy parameter to SponsorIntegration, passed PROXY_URL from all three bots. Fixes SSL DECRYPTION_FAILED_OR_BAD_RECORD_MAC errors
- Removed unused global aiohttp.ClientSession() from hearts.py/miner.py on_startup/on_shutdown — adapter sessions managed by SponsorIntegration.shutdown()
- Single webhook server: removed duplicate webhook server startup from miner.py and krug.py (they were all binding to port 8080). Webhook server now runs only in hearts.py. All three bots share SponsorIntegration which handles webhook events
- /stats in hearts.py now shows real PIARFLOW data (sold_subs, balance, etc.)
- Real PIARFLOW_API_TOKEN in .env for Factory API

**2026-11-24: hearts.py full admin panel (krug-style)**
- AdminStates FSM class: broadcast, ban_user, check_user, user_transactions
- /stats command entry point with full inline menu (replaced /admin and old text-based /stats)
- Krug-style pre-formatted `<pre>` tables with fmt_row/fmt_section helpers (monospace, perfect alignment)
- daily_snapshots_worker — hourly background snapshots for delta calculations (+N/-N indicators)
- admin_overview: users, finances, throws, profile bonus, promo codes, PIARFLOW balance, subscriptions (PIARFLOW + OWN)
- admin_users/admin_check: detailed user stats with subscription block (reuse format_subscription_stats_block)
- admin_content: throws activity, gift wins, top rewards
- admin_refs: referral stats, ROI, top 30 referrers
- admin_finance: all-time finances + PIARFLOW balance
- admin_tops: games, tasks, refs, earnings with sub-callbacks (top 30 each)
- admin_moderation: check user, broadcast (media support), promo codes
- admin_sponsors: OWN + PIARFLOW metrics using sponsor_integration.get_full_stats()
- admin_broadcast: HTML + media (photo/video/animation/document/voice/audio) with rate limiting
- admin_promo: list + create promo codes (type stars/throws, amount, max_uses)
- Health indicators for referral conversion
- edit_active_message helper with photo→text transition handling
- All PIARFLOW data now from SponsorIntegration (real API data, not partial local)
- Removed old text-based /stats command (388 lines) — replaced with full interactive admin panel

**2026-11-25: Fixed PiarFlow API integration - PIARFLOW_API_TOKEN not loading**
- Root cause: `python-dotenv` not installed, so `.env` variables never loaded
- Fix: Added fallback `.env` parser in `bots/sponsors_core/config.py` (no external deps)
- Fix: Added same fallback loader to all three bots (krug.py, miner.py, hearts.py)
- Result: `PIARFLOW_API_TOKEN` now loads, `get_bot_stats()` returns real data
- Impact: `pf_sold_subs`, `pf_earned`, `pf_available` now show correct values

**2026-11-25: Fixed SQL syntax error in krug.py**
- Fixed syntax error in admin_overview_callback: removed extra closing parenthesis from query `"SELECT COUNT(*) FROM subscription_stats WHERE type = 'own' AND action = 'issued')"` causing "near `)`: syntax error"
- Added missing "🤝 Спонсоры" button to main admin menu (admin_stats_menu_callback and /stats command) — admin_sponsors_callback existed but was not accessible from menu
- Unified admin menu structure across all 3 bots (krug, hearts, miner): 📊 Статистика, 🎬 Контент, 🔗 Рефералка, 📋 Задания/🎁 Бонус, 💰 Финансы, 🏆 Топы, 🎯 Спонсоры, 🔨 Модерация
- Added `render_subscription_stats` function to krug.py (copied from hearts/miner) for consistent formatting
- Updated `admin_sponsors_callback` in krug.py to use detailed format with PIARFLOW/OWN blocks, CTR, penalties, unsubscribed/returned breakdown
- Updated `admin_overview` in krug.py to include detailed subscription stats
- Unified admin menu layout to match spec: Row1(stats+users), Row2(content+refs), Row3(tasks/bonus+sponsors), Row4(finance+tops), Row5(moderation), Row6(close)
- Simplified sponsor stats in admin_overview and admin_sponsors across all 3 bots to 3-row format per section (Подписок, Выдано спонсоров, Уникальных юзеров) with delta indicators, matching krug's fmt_section style

**2026-11-26: PIARFLOW stats fix + finance panels (all 3 bots)**
- Root cause of zero PIARFLOW stats: Factory API responses are nested (`bot`, `balance`/`totals`), code read top-level keys. The 2026-11-25 "now show correct values" note above was wrong — values stayed zero until this fix. Unwrapped in `SponsorIntegration.get_piarflow_stats()`; per-bot earnings = `bot.earned`, account-wide = `totals.earned_all_time`.
- krug.py admin_finance: expenses = payouts only; profit = topups + PIARFLOW − payouts.
- hearts/miner: finance panels reworked the same way (see their CHANGELOGs).
- Verified with `bots/.venv/Scripts/python.exe` (plain `python` is a 0-byte shim); bots must be restarted and checked on the server.

**2026-11-26 (krug.py): PiarFlow unsubscribe webhook integration**
- Added `sponsor_penalty_loop()` function: periodic task (180s interval) that updates penalty messages for users with `sponsor_penalty_notified=1`.
- Registered `sponsor_penalty_loop()` in `on_startup()`.
- `apply_penalty_immediate(user_id)` in sponsors_core/db.py is called by PiarFlow unsubscribe webhook.
- Penalty system ready: webhook sets flag, view_circles checks penalty, loop updates messages.

**2026-12-10 (tasks.py): Gifts withdrawal system fixes**
- Fixed missing gift_select_10 button in gift_select keyboard
- Added primary style highlighting for selected gifts in all 3 rows
- Added success style to "Purchase gift" button
- Added emoji_fb[10] to match 12 gifts
- Fixed gift_extra to use correct index mapping for primary highlighting
- Added <b> tags to all user-facing text in gift selection
- Fixed gift_buy callback_data format for consistency

**2026-12-08: wd_gifts NameError fix**
- Fixed NameError in wd_gifts function - removed undefined _GIFT_EXTRA variable

**2026-12-08: tasks - piggy results visual errors**
- Fixed place order (1st was showing 3rd winner)
- Fixed username display (removed @ prefix)
- Fixed currency symbol (usdt → $)
- Fixed currency position offset (+5px)
- Fixed piggy results renderer visual errors

**2026-12-08: tasks - piggy results v2 fixes**
- Fixed winners screen: period name lowercase
- Added real users from DB with avatars
- Rendered piggy results now async with real avatar loading
- Major visual tweaks: avatar sizes, text positions, font sizes per place
- Prize with generated star icon
- Bottom panel only numbers with star icon

**2026-12-06: tasks - piggy results v3 visual tweaks**
- Avatar sizes adjusted (1st+1px, 2nd/3rd-5px, 4th/5th-3px)
- Font sizes per place (1st[28,30,30] to 5th[24,20,20])
- Position adjustments (1st tickets/prize up, prize right; 2nd name left, tickets up/left)
- Prize with generated star icon
- Bottom panel only numbers (-17px down, -40px left)
- Prize pool format "15$ / 1000 ⭐" with generated star icon

**2026-12-10: tasks - piggy results visual errors**
- Fixed place order (1st was showing 3rd winner)
- Fixed username display (removed @ prefix)
- Fixed currency symbol (usdt → $)
- Fixed currency position offset (+5px)

**2026-12-10: tasks - piggy results visual fixes continued**
- Fixed place order: 1st shows 1st winner, 2nd shows 2nd winner, etc.
- Fixed username: now shows first_name instead of @username
- Fixed currency symbol: now shows "$" instead of "usdt"
- Fixed currency offset: now positioned 5px lower after the number
- Fixed profile padding: removed extra 15px gap between photo and profile text

**2026-12-10: tasks - piggy rich emoji fix**
- Fixed premium number emoji IDs for place badges
- Used keycap emoji format for place numbers

**2026-12-10: tasks - withdraw card position fixes**
- Amount positioned 55px lower (was too high)
- Time formatted DD.MM.YY with " по МСК" suffix
- User/bot avatar glow+ring accents applied
- Names and usernames positioned correctly

**2026-12-10: tasks - gifts withdrawal system fixes**
- Fixed missing gift_select_10 button in gift_select keyboard
- Added primary style highlighting for selected gifts in all 3 rows
- Added success style to "Purchase gift" button
- Added emoji_fb[10] to match 12 gifts
- Fixed gift_extra to use correct index mapping for primary highlighting
- Added <b> tags to all user-facing text in gift selection
- Fixed gift_buy callback_data format for consistency

**2026-12-08: cas — ref program + top in viewer currency**
- Added `get_penalty_metrics(bot_name)` in `sponsors_core/db.py` — calculates from `subscription_events`:
  - `unsubscribed_total` — all PIARFLOW unsubscribes (webhook events)
  - `returned_total` — resubscribes after unsubscribe (same sponsor/user)
- Updated `admin_sponsors_callback` in krug.py, miner.py, hearts.py with new section:
  - ⚠️ PIARFLOW Штрафы / Отписки / Возвраты
    - Отписалось: N
    - Вернулись: N
    - Активных штрафов: N (local DB: `sponsor_penalty_notified=1`)
- Webhook is the ONLY source for unsubscribes; returns/active penalties calculated locally.

### MilkFlow (NEW — планирование)
**Key Goals:**
- Единое спонсорское ядро (bots/sponsors_core/) для всех своих ботов: пул из 9 сервисов (flyer, subgram, linkni, traffy, tgrass, botohub, trafsly, mgram, piarflow), статистика напрямую через их API
- Будущее: собственный сервис MilkFlow — маркетплейс спонсоров для сторонних проектов (боты/группы) + рассылки, обязательные подписки, показы

**Open Tasks:**
- Ф0: схема data/sponsors.db, models, BaseAdapter, aiohttp-вебхуки (localtunnel для дев)
- Ф1: 9 адаптеров (эталон — piarflow), для каждого проверить доки: вебхуки или опрос API
- Ф3: интеграция в hearts.py (полигон) → Ф4: miner.py, krug.py

**Last Known State:**
- 2026-11-24: Архитектура спроектирована и зафиксирована в PROJECTS/milkflow/ARCHITECTURE.md и PROJECTS/milkflow/PLANS.md. Кода нет. Ключевые решения: экономика 30/70 независимо от источника (внешний сервис или собственные рекламодатели MilkFlow), выплата 70% по факту через API; источники отключаемы вплоть до режима «только мои рекламодатели»; own-спонсоры (гейты обязательной подписки) ВНЕ ядра — остаются в own_sponsors.db; боты не общаются с сервисами напрямую, только через ядро; attribution: bot_name для своих ботов, client_id для чужих проектов.
- 2026-11-29: Финансовые блоки (обзор «💰 Финансы» + кнопка «Финансы») во всех 3 ботах теперь считают заработок по ВСЕМ спонсорским сервисам. Новый хелпер `sponsors_core/stats.py::sponsors_earned(si, bot_name)` → dict {service: RUB}: piarflow/mgram/tgrass/trafsly/traffy — all-time API totals (traffy в ₽ через курс ЦБ), flyer/subgram/botohub — earned_est из sponsors.db. В экране «Финансы» доход разбит по сервисам построчно (PIARFLOW/FLYER/SUBGRAM/MGRAM/TGRASS/TRAFSLY/TRAFFY/BOTOHUB) + Итого. krug: `k_piarflow_zarabotok` переименован в «Спонсоры заработок»/«Sponsor earnings» (ru+en).
- 2026-11-29: Admin "Спонсоры" разбит на 2 страницы (`admin_sponsors` / `admin_sponsors_p2`, кнопки 1/2) во всех 3 ботах — сообщение превышало лимит Telegram 4096 символов после добавления TRAFSLY/TRAFFY. Стр.1: own+all+piarflow+flyer+mgram+tgrass; стр.2: all+botohub+trafsly+traffy.
- 2026-11-29: TRAFFY подключён как 7-й сервис. Адаптер `sponsors_core/adapters/traffy.py`: base https://api.traffy.ai/publisher, заголовок `x-publisher-api-key: pk_live_...` (per-bot `TRAFFY_API_KEY_{BOT}`). issue=POST /tasks {telegram_id, limit≤10, language_code} → tasks[{assignment_id,title,target_link,expires_at~15мин}]; check=POST /tasks/check {telegram_id, assignment_ids[]} → results[].status=completed→subscribed, остальное (pending/rejected/error) пропуск — rejected ≠ отписка. stats=GET /stats (total.reward_usd all-time) + GET /balance → available/held/paid_usd — per-bot, в USD. КОНВЕРТАЦИЯ: курс ЦБ бесплатно https://www.cbr-xml-daily.ru/daily_json.js (кэш 1ч в памяти, fallback env TRAFFY_USD_RUB_RATE) → get_stats отдаёт total_earned_rub/available_rub/held_rub; админка показывает ₽ и включает traffy в earned_all/avail_all как все остальные. ВАЖНО: ключи выданы, но боты 'publisher resource is not active' → нужна модерация в Traffy-боте. Вебхуки per-bot (URL+secret в Traffy→API→Вебхуки): только {type:'retention',status:'unsubscribed'|'paid',telegram_id,task_id=assignment_id} — подписок нет, только отписки в удержании; секрет per-bot TRAFFY_WEBHOOK_SECRET_{BOT} (fallback общий), атрибуция ?bot=<name>; url резолвится из sponsors.ext_id=task_id. Admin таблица TRAFFY во всех 3 ботах со значениями в $ — в ₽-общие суммы (earned_all/avail_all) НЕ включён (другая валюта). krug: k_sponsory_traffy ru+en, формат k_b_p0_sponsory +{p9}. Осталось: linkni.
- 2026-11-29: TRAFSLY подключён как 6-й сервис. Адаптер `sponsors_core/adapters/trafsly.py`: issue=POST /api/v1/get-sponsors (`Auth:` header, per-bot `TRAFSLY_API_KEY_{BOT}`, lang из users.language, is_premium=False), check=POST /api/v1/confirm-subscription — ВАЖНО: confirm не только проверяет, но и НАЧИСЛЯЕТ деньги (subscribed=true → credited RUB, идемпотентно через already_credited); subscribed=false НЕ = отписка (причины разные) → отписки только вебхуком. meta_json хранит ads_id+source+provider_pool (у внешних заданий ads_id неуникален). Stats: /statistic — АККАУНТ-уровень (все боты аккаунта, включая COMET_VPN_ROBOT и др.) → per-bot earned/subs из action=allbots по bot_username (env BOT_USERNAME_{BOT}, fallback хардкод); баланс аккаунт-уровень через /v1/balance (Bearer TRAFSLY_API_TOKEN=ft_...) → available_to_withdraw, fallback POST /api/v1/get-balance (balance-hold). В админке «Доступно к выводу»=available_to_withdraw (одинаковый во всех 3 ботах, как MGRAM/Flyer). ЖИВОЙ ТЕСТ: все 3 ключа 200, get-sponsors отдаёт задания, stats=0 (новый сервис). TODO: юзер берёт ключ вебхука в @TrafslyBot→Кабинет→Вебхуки и прописывает TRAFSLY_WEBHOOK_SECRET + URL `…/sponsors/webhook/trafsly` для каждого бота. Осталось: traffy, linkni.
- 2026-11-28: BOTOHUB подключён как 5-й сервис. Адаптер `sponsors_core/adapters/botohub.py`: POST /get-tasks-extended (Auth: uuid per-bot `BOTOHUB_API_KEY_{BOT}`), completed-флаги на спонсора, привязка 5 мин. ВАЖНО: нет вебхуков (has_webhooks=False — отписки только поллингом), нет API статистики/баланса и нет reward → «Заработано»/«Доступно» в таблице = 0. only_has_check=true передаём без max_op (с max_op API форсит false). Таблица BOTOHUB во всех 3 ботах. Осталось: trafsly, traffy, linkni.
- 2026-11-28: Krug sponsor split 60/40 restored: `get_piarflow_split` caches {tab:60%, ad:40%} of a 10-sponsor pool in `users.piarflow_sponsors_json`/`piarflow_sponsors_ts` (TTL 24h); tab = daily-tasks sponsors, ad = message every 3 circles; `piarflow:check` verifies union. Default issuance limit raised 5→6 (integration.py). TGRASS all-time: adapter accumulates daily `/statistics` into `sponsors.db.daily_stats`.
- 2026-11-28: TGRASS подключён как 4-й внешний сервис. Адаптер `sponsors_core/adapters/tgrass.py`: issue=POST /tasks (offers с offer_id/price, subscribed=true фильтруются), check=POST /check по offer_id из sponsors.meta_json, stats=GET /balance + /statistics?date= (income только за день → «Заработано» = earned_est по price). Auth-заголовок `Auth:` (не Bearer). Webhooks: два URL настраиваются per-bot в @tgrassbot (задание + отписка), подписи нет → защита секретом в query `?key=TGRASS_WEBHOOK_SECRET`, атрибуция бота через `?bot=<name>` (webhooks.py пробрасывает в payload['_bot_name']). Ключи `TGRASS_API_KEY_{BOT}` в .env. ВАЖНО: ключ krug возвращает `Bot is not approved` — нужно одобрение в @tgrassbot; miner/hearts работают. `lang` для /tasks берётся из users.language бота, is_premium всегда False. В админке «Спонсоры» таблица TGRASS + earned_est/balance во всех 3 ботах. All-time earned: у Tgrass нет суммарного API — адаптер копит `/statistics?date=` по дням в `sponsors.db.daily_stats` (backfill 60 дней, env `TGRASS_STATS_FROM`/`TGRASS_STATS_DAYS`), `get_stats` возвращает `total_earned/total_subs/total_unsubs`; первый вызов ~3с, дальше кэш. Осталось: пользователь настраивает webhook URL в @tgrassbot для каждого из 3 ботов: `https://plastic-mantra-bunkbed.ngrok-free.dev/sponsors/webhook/tgrass?key=<SECRET>&bot=<krug|miner|hearts>` (и для задания, и для отписки). Дальше по плану: botohub, trafsly, traffy, linkny.
- 2026-11-28: MGRAM подключён как 3-й внешний сервис (после piarflow, flyer). Адаптер `sponsors_core/adapters/mgram.py`: issue=POST /tasks, check=POST /tasks/check (completed→subscribed, refunded→unsubscribed), stats=GET /earnings+/balance (RUB). Вебхуки task.completed/task.refunded на `/sponsors/webhook/mgram`, подпись X-MGRAM-Signature=HMAC-SHA256(secret, "{ts}.{body}"), секреты per-bot `MGRAM_WEBHOOK_SECRET_{BOT}` в .env (зарегистрированы, проверены). Ключи `MGRAM_API_KEY_{BOT}` per-bot. ВНИМАНИЕ: /balance у MGRAM аккаунт-уровневый — одинаковый во всех 3 ботах (как у Flyer). В admin "Спонсоры" добавлена таблица MGRAM во всех 3 ботах + earned/avail включены в общие суммы и admin_overview. Subgram: krug (18+) не принят → subgram-спонсоры пойдут через PiarFlow-интеграцию; прямой адаптер — только если hearts/miner одобрят. Дальше по плану: linkny, traffy, botohub, trafsly, tgrass — по одному, критерий: webhook + check + per-bot stats API.

**Note:** This file must be kept up-to-date after every significant code edit, plan update, or task completion.

### Sponsor Core Refactor (2026-11-29, in progress)
**Plan:** `projects/milkflow/AUDIT.md` — полный аудит спонсорского кода + этапы миграции.
**Done — Этап 1 (own → sponsors_core):**
- Новый `bots/sponsors_core/own.py`: единый слой own-спонсоров + own-заказов. Общие БД `data/own_sponsors.db` и `data/own_orders.db` (заказы теперь реально общие для всех 3 ботов — раньше лежали в users.db каждого бота, файл own_orders.db не существовал).
- miner.py, hearts.py, krug.py: весь own SQL заменён вызовами `own_core.*` (init/load/check/holds/orders/admin CRUD/list/stats). Боты держат только users-таблицу (награды, own_total, task_id-лимиты через subscription_stats) и кеши CHANNELS/ORDER_CHANNELS/OWN_CHANNELS.
- Добавлены own_core API: init_dbs, load_sponsors/orders/load_all, check_subscriptions, get_unsubscribed, subscribed_ids, order_sub_status, user_order_rows, check_order_violation, sync_order_holds, process_order_holds, held_user_ids, pending_order_rewards, mark_order_rewarded, find_sponsor_by_url_or_chat, sponsor_row_by_url_or_chat, add_sponsor/del_sponsor/set_sponsor_enabled/sponsor_exists/sponsor_by_id/update_sponsor_field/sponsor_counts, add_order/order_status/set_order_status/del_order/order_detail/list_orders/order_sub_stats/list_sponsors, is_channel_id.
- Удалены мёртвые sponsors_connect/sponsors_connect_ctx/SPONSORS_DB из всех 3 ботов; мёртвая миграция own_sponsors в users.db убрана.
- ВАЖНО: hearts own_orders_loop выдаёт награду через pending_order_rewards/mark_order_rewarded (rewarded_hearts, OWN_ORDER_REWARD_THROWS=1 → promo_free_throws). krug заказов не имеет.
- py_compile чистый у всех файлов. Коммиты: 97eb95a, 5c9a02f, 99032bc, e715b31, 19ed725.
**Этап 2 (частично):** `bots/sponsor_server.py` создан — отдельный процесс webhook :8080 (проверен: health + 403 на bad sig). hearts больше не биндит порт. **penalty_loop НЕ перенесён** — он per-bot UI/DB логика; консолидация после этапов 3–4. **ВАЖНО для прода: теперь нужно запускать 4 процесса — 3 бота + `python sponsor_server.py` (из bots/), ngrok → localhost:8080 без изменений.**
**Этап 3 (выполнен):** webhook-сервер пишет штрафы только в `user_penalties` (ядро); `apply_penalty_immediate` удалён (баг ghost-юзеров убран). `sync_legacy_flags(db, bot, add_urls)` зеркалит ВСЕ источники: "orphans" у miner/hearts (url в unsubscribed_links только если detect-фаза не обработает — иначе known_set съедал нарушение, баг этапа 3 исправлен), "all" у krug + интервал 60с. Латентность webhook→сообщение ~30с/60с, блок мгновенный.
**Этап 4 (выполнен):** `sponsors_core/gate.py` — единый gate API `check()` → GateResult; `penalty.is_active()` = core+legacy; `has_active_penalty` ×3 → делегаты; own/order блоки в check_sponsors_background (miner/hearts) и krug view_circles на gate.check.
**Этап 5 (выполнен):** krug `piareflow_stats_worker` оказался мёртвым (OWN_CHANNELS без "id") — удалён вместе с fetch/update/get_sponsor_stats*, PIARFLOW_API_TOKEN/BASE, DDL sponsor_stats. get_piarflow_split уже на ядре. **В этап 6 добавлено:** чтения subscription_stats → subscription_events (krug daily-tasks/админка, нужна проверка паритета).
**Этап 6 (выполнен частично):** удалены integration_patch_hearts.py, get_full_stats, get_own_stats. subscription_stats и users.sponsor_* — ЖИВЫЕ (stats.py local_metrics, penalty mirror, daily-tasks) — удаление только через миграцию reads→subscription_events (отдельная задача, паритет событий по flow).
**РЕФАКТОР ЗАКРЫТ** (решения заказчика): reads→events миграция — WONTFIX (dual-write рабочий, ядро = источник правды для штрафов/пула/кросс-бот статистики); subgram/linkni — не нужны. Деплой: 4 процесса — miner.py, hearts.py, krug.py, `python sponsor_server.py` (из bots/), ngrok → localhost:8080.

**Own-sponsors per-bot (2026-12-02):** `own_sponsors.disabled_bots` CSV-колонка; `own_core.load_sponsors(bot_name)`/`load_all(bot_name)` фильтруют per-bot; hearts/miner передают BOT_NAME, krug — "krug". krug admin edit-экран: кнопки per-bot toggle (`admin_own_sponsor_bot_{sid}_{bot}`). SharkW1nNews id=1 → disabled_bots='krug'. PRO circles в krug полностью удалены (handlers+TEXTS).
**Admin UI → Rich Messages (2026-12-06):** aiogram 3.34.0; `_adm_row`/`_adm_sec`/`_adm_d` helpers emit `<h3>`+`<table striped compact>`; `_install_rich(bot)` wraps bot.send_message/edit_message_text to auto-route `<table` texts via `sendRichMessage`/`rich_message`; `edit_active_message` ×3 patched; krug photo-caption admin notifications send photo+rich text separately. All admin fmt defs (~73 across 3 bots) delegate to _adm_*.

**Krug sponsor fixes (2026-12-06):** `_rebalanced_split()` — tab≥3/ad≥2 alive sponsors, refill via fresh issues (5min cooldown `_refill_ts` in piarflow_sponsors_json); ad reserve never enters tab. piarflow:check views now count only current pool links (pending+cached tab/ad), not historical unsub/sponsor_links. Task-completed toast uses plain ✅ (tg-emoji showed raw in answerCallbackQuery).

**Sponsor adapters fix (2026-12-06):** flyer.issue_sponsors skips "perform action" tasks (price=0, zombie api.flyerpartners.com links, unpayable — explains ~$0.11 earnings) + non-http(s) urls; botohub.issue_sponsors skips non-http(s) urls. Shared by all 3 bots; dead issued links expire via 72h not_counted TTL.

**False penalties fix (2026-12-06):** `penalty.was_subscribed()` — unsubscribed events (webhook `_process`, `handle_unsubscribe`, `record_subscription_event`) apply penalty only if user_subscriptions had prior status='subscribed' for that url; checked before record_event overwrites it. Stops penalties for never-subscribed links (flyer abort, stale offers). Pre-existing false penalties in user_penalties remain until service confirms subscribed/not_counted.

**Linkni integration (2026-12-06):** new adapter `sponsors_core/adapters/linkni.py` — earning-link (no tasks): links `x_439tk_{bot}_{slot}`, API `go.linkni.me/api/subscriptions`, webhook `/sponsors/webhook/linkni` (sub_code→bot). Every new subscribed event = full sponsor reward (krug +2 views / hearts +1 throw / miner +15min), dedup via subscription_stats type='linkni'. 2 buttons at end of all sponsor keyboards incl. krug ad messages; "no sponsors" state removed (linkni-only screens). Env: LINKNI_SELL_CODE (default 439tk), LINKNI_WEBHOOK_SECRET optional. Webhook URL to configure in Linkni dashboard: `https://<domain>/sponsors/webhook/linkni`. Other adapters (subgram etc.) — later. 2026-12-06 update: SLOTS=1 (1 button/screen, 2nd slot reserved); admin stats — LINKNI section in admin_sponsors all 3 bots + finance revenue rows + sponsors_earned map; unsub/return/penalty/avail = 0 by design. Earnings estimate: get_stats = DISTINCT subscribed × $0.006 (LINKNI_PAY_PER_SUB_USD) × CBR rate → total_earned_rub, wired into sponsors_earned/admin_overview. Empty-sponsor dead-ends fixed: hearts play:free + miner start_miner now always show linkni keyboard when pf sponsors list is empty.

**Sponsor stats additions (2026-12-06):** BotoHub earnings estimate — API has NO stats/balance endpoints (all probed 200-empty); get_stats = DISTINCT subscribed events per bot × BOTOHUB_PAY_PER_SUB_RUB (default 0.8₽, user-confirmed) or BOTOHUB_PAY_PER_SUB_USD override; available_earned=earned (user: "похер"). User's botohub rate = 0.8 (rub assumed; may be USD — verify). Linkni empty-spots fixed earlier; krug linkni earned=0 explained: webhooks write events but completed subscription_stats only via api-check "Проверить" grant.

**hearts referral exploit fix (2026-12-06, d69ffed):** throws_to_give = total_games//10 granted FULL amount every referral game (not delta) → ~45 free throws for ~30 games. Added users.ref_throws_granted watermark; grants only delta. miner has no such logic.

**TGrass dup-offer flood fix (2026-12-07):** TGrass /tasks re-serves same offer with new of_id per call → hundreds of dup sponsor/user_subscription rows per user (krug user: 398 issued). Unsubscribe webhook fanned tb_id→up to 20 urls → 20+ penalty buttons. Fixes: issue_sponsors dedup by tb_id per (user,bot); check_subscriptions grouped by offer_id; parse_webhook JOINs user_subscriptions + bot filter (_bot_name injected in webhooks._process & integration.handle_unsubscribe); penalty.canon_url strips of_id, build_penalty_keyboard dedups in all 3 bots. NOTE: plain `python` is 0-byte shim — use bots/.venv/Scripts/python.exe.

**TGrass fake_subscriber fix (2026-12-08):** 63/72 tgrass unsubs were reason='fake_subscriber' (anti-fraud, not real unsubs) → mass false penalties. parse_webhook now skips unsubscribed events with reason != 'unsubscribed'. Ran bots/clean_tgrass_fake.py: cleared 42 core penalties + legacy users.db flags (backups *.bak_2026...). 5 real penalties kept. NOTE: DBs are LOCAL and live (data/*.db, bots run on this machine?) — plain `python` is 0-byte shim, use bots/.venv/Scripts/python.exe.

**Miner dual currency Stars/USDT (2026-12-08, 4edf312):** `users.currency` ('stars'/'usdt', NULL=unpicked). Balance stays in stars internally; display via `fmt_money`/`fmt_speed_str`/`fmt_ref_bonus`/`fmt_usd` helpers at USD_PER_STAR=0.015 (env). New users get currency picker on /start (set_currency_* callbacks → stopped-miner screen); help has "Валюта" toggle (toggle_currency). Top earn/bonus + weekly prize show per-viewer/per-winner currency; referrer notifies use referrer's currency. Admin screens stay stars. Withdraw/deposit amounts remain stars-denominated.

**Tasks bot queue & UI fixes (2026-12-11):** task queue append-only (_task_state preserves items, appends fresh pool entries; task_skip = pos+=1 only; task_check advances pos after credit, checks only source adapter). Pool dedupes duplicate URLs within one fetch. back_to_card + send_wd_screen edit-first (edit_message_media/caption, fallback delete+send, main_msg_id updated). Referral notify name clickable (t.me/username / tg://user?id).

**Tasks bot queue & UI fixes (2026-12-12):** task queue always ensures linkni present (appended in _task_pool, force refresh in _render_task/t_check/t_skip); back_to_card and help_screen now use dual edit path (edit_message_media + edit_message_text(rich_message)); "message is not modified" ignored silently.

**Tasks _task_edit fix (2026-12-12):** Fixed _task_edit function - reverted to simple edit_message_text with rich_message. The dual edit path (edit_message_media + edit_message_text) was incorrectly applied to tasks screen which has no photo background. Removed BufferedInputFile usage for text-as-photo.

**Tasks duplicate tasks fix (2026-12-12):** Fixed duplicate tasks accumulating in queue - linkni was being appended to items every time _task_state was called, even if already present. Removed the special case that forced linkni addition. Now linkni is properly deduplicated like other sponsors.

**Back/edit-first fixes:**
- Fixed back_to_card edit-first: now uses edit_message_media + edit_message_text(rich_message) dual edit path like profile_screen. Previously padi with edit_message_text(rich_message=...) alone caused "there is no text in the message to edit" when returning from help screen.
- Fixed help_screen edit-first: now uses edit_message_media + edit_message_text(rich_message) dual edit path to properly handle returns from help, matching the profile_screen pattern.
