# Hearts Project Change Log

- /stats fix: send overview via send_rich_message when text contains <table> (plain HTML parse_mode rejected tables).

- /stats command now shows the full admin overview metrics (rich sections) immediately instead of just the menu; overview text extracted to _admin_overview_text() shared by command and callback.

- Linkni over-crediting fix: switched linkni_check_and_grant to billable_events() — API emits an event per check, dedup by timestamp credited every check; now only streak start per sub_code is rewarded (state in sponsors.db linkni_state).

- Admin overview: added 'Фри попыток' (SUM free_throws) metric; admin menu reordered — Спонсоры+Реклама together after stats/users, engagement middle, tools last.

- Sponsor earnings audit: linkni get_stats now counts subs from sponsors.db (was local subscription_stats via _BOT_DB which lacks "tasks" and is empty for bots not writing it) — linkni earned no longer 0. pool_metrics earned_est now converts USD-ccy sources (traffy/linkni/botohub-usd-mode) to RUB so estimates are not ~80x understated.

- sponsors_core pool_metrics earned_est now all-time estimate (subscription events + uncovered active subs) instead of current-subs-only — sponsor "Заработано" no longer shows ~0 for services without API totals.

- Admin overview slimmed to key metrics: users(+24h), total throws, user earnings (gifts+promo), deposits, payouts, sponsor earnings, admin profit, total subscriptions. Removed top_rewards_log from stats (feature dropped). Added "Реклама" stub button + admin_ads handler in both admin menus.

**2026-12-13: Flowly sponsor adapter + stats in admin panels**
- Added Flowly sponsor adapter (sponsors_core/adapters/flowly.py) with issue_sponsors, check_subscriptions, verify_subscription, parse_webhook, verify_webhook_signature, get_stats. Per-bot API keys FLOWLY_API_KEY_{BOT} and bot IDs FLOWLY_BOT_ID_{BOT} in .env. Webhook URL: WEBHOOK_BASE_URL/sponsors/webhook/flowly?bot=<bot_name>.
- Added Flowly stats section to admin_sponsors in hearts.py (miner.py and krug.py already had it; tasks.py also updated).

**2026-12-06: admin stats — deltas removed**
1. `_adm_d()` returns "" — all `(+N)` delta suffixes in admin table titles/rows removed; clean stats only.

**2026-12-06: admin UI — Rich Messages tables**
1. Module + sponsors-local `fmt_row`/`fmt_header`/`fmt_section` now emit `<h3>` + `<table striped compact>` rows via shared `_adm_row`/`_adm_sec`/`_adm_d` helpers — every admin section renders as a real Telegram rich-message table.
2. `_install_rich(bot)` wraps `bot.send_message`/`bot.edit_message_text` to route `<table` texts through `sendRichMessage`/`rich_message`; `edit_active_message` handles rich edits/sends.
3. aiogram 3.34.0 required (`InputRichMessage`, `send_rich_message`).

**2026-12-06: admin UI rework — no <pre>, premium emoji**
1. Module `fmt_row`/`fmt_header`/`fmt_section` + sponsors-local helpers now emit `label — <b>value</b>` rows with bold titles — every admin section (overview, users, finance, throws, profile, promo, own, sponsors, tops, refs, promo list) lost its `<pre>` wrapper. Tops/promo/sponsor stat blocks unwrapped too.
2. New `_admin_title()` maps unicode emoji in section titles to `<tg-emoji>` premium entities.
3. ~61 admin buttons got `icon_custom_emoji_id`.

**2026-12-06: per-bot own-sponsor control**
1. `/off ID <bot>` and `/on ID <bot>` (bot = hearts/miner/krug) toggle the sponsor only for that bot via `own_core.set_bot_disabled` (`disabled_bots` column in own_sponsors.db); plain `/off ID`/`/on ID` still toggle globally. `/list_own` shows `⛔bot` markers for per-bot-disabled sponsors.

**2026-11-30: sponsor subs metric merges core + local history**
1. New `sponsor_task_counts_all(bot_name, conn)` in sponsors_core.stats: union of sponsors.db urls and local `subscription_stats`, dedup by url. Help stats and sponsors top show full history again instead of only post-refactor core data.

**2026-11-30: revert sponsor_task_counts to cumulative history**
1. Removed the "active-only" filter (status/unsubscribed checks) — metric counts all confirmed 'subscribed' events ∪ current subscribed pairs again. Unsubscribes no longer reduce tops/help stats; own stays excluded.

**2026-11-30: rename "Задания" to "Спонсоры" in tops/help**
1. Admin tops button/section/title and help stats label renamed — the metric counts sponsor subscriptions, not daily tasks. Weekly top category "tasks" title → "Спонсоры" (data source unchanged: sponsor_task_counts).

**2026-11-30: tasks top now uses core sponsor stats**
1. `admin_tops_tasks` was counting local `subscription_stats` history (all-time 'subscribed' events + own 'completed') → showed 300+ while help stats showed 19. Now uses `sponsor_task_counts("hearts")` — same source as help stats: current confirmed sponsor subscriptions across all services, own excluded, decreases on unsubscribe.

**2026-11-30: sponsor task counts now reflect unsubscribes**
1. Core `sponsor_task_counts` excludes sponsor pairs whose latest status isn't 'subscribed' (user_subscriptions status or later 'unsubscribed' event) — "Выполнено заданий" stats and sponsor tops decrease when users unsubscribe.

**2026-11-30: own subscription metrics via core own_user_subs**
1. `check_own_channels_subscription` now uses `check_subscriptions_detail` + `own_core.record_subs` — per-channel current subscription state persisted in shared `own_sponsors.db`.
2. Admin own stats: "Подписок"/"Уникальных юзеров" now from `own_core.own_metrics("hearts")` (current state) instead of event-log counts in `subscription_stats`; "Выдано" unchanged (local 'own'/'issued').

**2026-11-30: admin users stats split into blocks**
1. `admin_users_stats` screen: single "ОБЗОР" table split into sections — 👥 ПОЛЬЗОВАТЕЛИ / 💰 ФИНАНСЫ / 🎮 ИГРЫ / 🎁 ПРИПИСКА (same <pre>-table style as other admin screens).

**2026-11-30: dead sponsor links (not_counted) cleanup + flyer fix**
1. `not_counted` links (service refused to count, e.g. piarflow rejects) are now treated as dead: excluded from check `all_links`, purged from `sponsor_links` (`all_current`), dropped from `pending_sponsor_links`, filtered out of penalty keyboard (both unsubscribed resubscribe buttons and newly issued links), and skipped in `detect_sponsor_violations`. They no longer block, re-appear or get re-checked.
2. `unsubscribed_links` write-back now drops links whose current status is `not_counted` — a dead link can no longer keep the user in penalty forever.
3. `sponsors_core/adapters/flyer.py`: `/check_task` now sends `user_id` (required by API); `incomplete` status no longer maps to `unsubscribed` (was causing false unsubscribed/penalty loop — task simply not done yet, keeps being checked, doesn't block); `unavailable` -> `not_counted` (dead task).

## Made Changes (hearts.py)

**2026-11-29: sponsor stats metrics fix**
1. `pool_metrics` subscribed/unique_users now from `user_subscriptions` (events incomplete) — restores real values.
2. Admin "Спонсоры": restored "Уникальных юзеров"/"Вернулись" rows; removed duplicate "Штрафов" and "Не засчитано" rows. Added "Уникальных юзеров" to 🌐 Спонсоры block in main stats.
3. Sponsors panel merged to single message: local table width 44, page buttons removed, all rows kept.
4. «Выполнено заданий» in help, top "Задания" and weekly prize leaders now use `sponsor_task_counts` — all sponsor services from sponsors.db, own excluded.
5. Admin user card sponsor block now uses `user_sponsor_stats` — all services aggregated + per-source breakdown; own removed from display (own_active refresh preserved).

**2026-11-29: TRAFFY sponsor service**
1. New sponsor source `traffy` via `sponsors_core/adapters/traffy.py` (per-bot `TRAFFY_API_KEY_HEARTS`, `x-publisher-api-key` header; POST /publisher/tasks + /tasks/check by assignment_ids; stats/balance in USD).
2. Webhook `/sponsors/webhook/traffy?bot=hearts` — per-bot `TRAFFY_WEBHOOK_SECRET_HEARTS`; retention-only events.
3. Admin "Спонсоры"/"Статистика": TRAFFY table in RUB (USD→RUB via free CBR rate, 1h cache); included in earned/available totals. Per-bot webhook secrets set. NOTE: needs moderation in Traffy (401 until active).

**2026-11-29: TRAFSLY sponsor service**
1. New sponsor source `trafsly` via `sponsors_core/adapters/trafsly.py` (per-bot `TRAFSLY_API_KEY_HEARTS`, `Auth:` header; issue=POST /api/v1/get-sponsors, check=POST /api/v1/confirm-subscription which also credits payment, stats=GET /statistic?action=summary → all-time revenue RUB).
2. Webhook `/sponsors/webhook/trafsly` — HMAC-SHA256 + `Api-Key` == `TRAFSLY_WEBHOOK_SECRET`, bot attribution via `bot_id` → `TRAFSLY_BOT_ID_*`.
3. Admin "Спонсоры"/"Статистика": TRAFSLY table + all-time earned in totals; available-to-withdraw = 0 (no per-bot balance endpoint).

**2026-11-28: BOTOHUB sponsor service**
1. New sponsor source `botohub` via `sponsors_core/adapters/botohub.py` (per-bot `BOTOHUB_API_KEY_HEARTS`, POST /get-tasks-extended).
2. Admin "Спонсоры": BOTOHUB table added. NOTE: no webhooks/stats API → earned/available = 0.

**2026-11-28: TGRASS sponsor service**
1. New sponsor source `tgrass` via `sponsors_core/adapters/tgrass.py` (per-bot `TGRASS_API_KEY_HEARTS`; `Auth:` header, POST /tasks + /check by offer_id).
2. Webhook `/sponsors/webhook/tgrass?key=...&bot=hearts` — URLs configured per-bot in @tgrassbot.
3. Admin "Спонсоры": TGRASS table added; earned_est + balance in totals and admin_overview.
4. All-time earned: adapter accumulates daily `/statistics` into `sponsors.db.daily_stats` (60-day backfill) → `total_earned` with earned_est fallback.

**2026-11-28: MGRAM sponsor service**
1. New sponsor source `mgram` via `sponsors_core/adapters/mgram.py` (per-bot `MGRAM_API_KEY_HEARTS`, webhook secret `MGRAM_WEBHOOK_SECRET_HEARTS`).
2. Admin "Спонсоры": added MGRAM table (same format as PIARFLOW/FLYER); earnings/balance from API included in 🌐 Спонсоры totals and admin_overview.
3. NOTE: MGRAM `/balance` is account-level — same value shown in all 3 bots. Webhook server runs inside hearts.py:8080.

**2026-11-26:**
1. "Финансы" button reworked krug-style: 💳 Доход (Пополнения, PIARFLOW заработок, Итого) / 💸 Расход (Выводы, Итого) / 💰 Прибыль (Итого). Expenses = withdrawals only; user rewards (wins, top, ref, promo) no longer count as expenses or income.
2. "Статистика" overview finance block reduced to 4 rows: Пополнения, Заработано (PIARFLOW), Выведено, Чистая прибыль.
3. Added "🎟 ПРОМОКОДЫ" block to "Контент": Активных, Использований, Выдано звезд, Выдано попыток (sum over used codes by type).
4. Fixed PIARFLOW stats always zero: Factory API responses are nested (`bot`, `balance`, `totals`) and were read from the top level. Unwrapped in `sponsors_core/integration.py`; finance uses per-bot `earned` via `piarflow_metrics`.
5. Added migration for missing column `activity_bonus_was_removed` in users table (fixes SQLite error on admin_bonus callback).

**2026-11-25:**
1. Fixed admin panel: removed duplicate "Финансы" button, added "Пользователи" button back with callback to admin_users_stats.
2. Fixed PIARFLOW stats audit: removed incorrect `pf_unique = pf_sold_subs` assignment (unique users != sold subscriptions).
3. Fixed PIARFLOW earnings formatting: added int() conversion for f-string to avoid ValueError with string values.
4. Removed duplicate "Уникальных юзеров" from PIARFLOW section (already shown in "Выполнили задание").
5. Added PIARFLOW earnings to profit calculation in admin_overview.
6. Fixed profit formatting: added int() conversion for clean integer display.
7. Updated PIARFLOW section labels: "Продано подписок", "Засчитано", "Выдано спонсоров", "Заработано", "Доступно к выводу".
8. Unified PIARFLOW section between admin_overview and admin_sponsors (same labels and 24h metric).
9. Added pf_subs_24h query to admin_overview.
2. Fixed referral stats: `ref_earned` and `completed_count` now updated when referred user plays games (3 games = +1 completed_count, +1 ref_earned; every 10 games = +1 ref_earned).
3. Fixed admin_overview: removed `own_completed` undefined error (now uses `own_completed_val`), removed duplicate "Всего прокрутов" row (kept "Игр всего" in content section).
4. Renamed "Выдано просмотров" → "Выдано спонсоров" in admin panels (done earlier).
5. Fixed admin_overview: added missing `own_active` calculation (distinct users with subscribed status in subscription_stats) to fix NameError when calling render_subscription_stats.
6. Fixed OWN sponsor stats logic: OWN subscriptions never "complete" — they stay active. Changed `own_total` to count all ever-issued subscriptions (subscribed + issued), `own_completed` = 0, `own_not_counted` = 0. Updated daily snapshots metric from `own_subs_completed` to `own_total`.
7. Fixed OWN subscription tracking: added recording of `action='subscribed'` events in subscription_stats when user passes own channels check (check_hearts_sub_callback, show_subscribe_prompt). Previously only 'issued' was recorded, making 'Всего' и "Активные" show 0.
8. Fixed OWN stats queries: removed 'completed' from all OWN-specific queries (users_with_tasks, daily_snapshots, all-time stats). OWN subscriptions only use 'subscribed' + 'issued' actions.
9. Fixed OWN task queries in admin_overview: changed `action='completed'` to `action IN ('subscribed', 'issued')` for OWN subscriptions (never completed).
10. Fixed admin_sponsors callback: corrected parameter order in `render_subscription_stats` call (own_total, own_active, own_completed were swapped with PIARFLOW params). Changed `own_active` parameter from `pf_active_subscribed` to `own_unique` (distinct users with OWN subscriptions).
11. Added `<pre>` tags around subscription stats table output for proper monospace formatting - tables now display correctly with box-drawing characters.
12. Unified admin menu structure across all 3 bots: 📊 Статистика, 🎮 Контент, 🔗 Рефералка, 🎁 Бонус, 💰 Финансы, 🏆 Топы, 🎯 Спонсоры, 🔨 Модерация.
13. Unified admin menu layout to match spec: Row1(stats+users), Row2(content+refs), Row3(bonus+sponsors), Row4(finance+tops), Row5(moderation), Row6(close).
14. Simplified sponsor stats in admin_overview and admin_sponsors to 3-row format per section (Подписок, Выдано спонсоров, Уникальных юзеров) with delta indicators, matching krug's fmt_section style.

**2026-11-18:**
1. Fixed Stars payment flow to use `create_invoice_link` + edit message pattern (like krug.py) instead of `send_invoice`. This fixes the TelegramBadRequest entity parsing error and provides a proper payment button in the bot message.
2. Fixed `process_payment_amount` (manual amount entry) to use the same `create_invoice_link` pattern: deletes user's message, sends new message with payment button.
3. `deposit_callback` now saves the menu message ID to state; `process_payment_amount` deletes that old menu message when showing the payment button (cleanup — no stale messages).

## Made Changes (hearts.py)

**Recent changes (Jan 2025):
1. Hearts streak rewards changed to 1, 2, 3, 4, 5, 7, 10 throws.
2. Unified throw rewards: sponsor reward changed from 3 throws to 1 throw.
3. Referral system hearts overhaul: removed 2★ bonus, now grants 2 throws once per ref (10 games) + 1 throw per every 10 games from all refs.
4. Added ref_games_tracking table.

**Previous changes:
1. Fixed first launch bonus accumulation.
2. Removed order reward from sync_order_holds to prevent duplicate throw awards.
3. Fixed false penalty on first launch.
4. Fixed sponsor reward duplication bug.
5. Fixed games log timezone to Moscow timezone.
6. Fixed bio penalty checker logic.

## Made Changes (cas.py) — Double Settlement Fix
1. Fixed duplicate `set_user_balance` calls in hearts-related games.

## Made Changes (cas.py) — Cleanup Duplicates
1. Removed duplicate functions related to hearts game logic.

## Made Changes (cas.py) — Game Core
1. Unified game core logic for hearts-related games.
2. Fixed callback/query issues in hearts game handlers.
## Made Changes (hearts.py) — Withdraw/Deposit Cleanup (mirror of miner)
1. `withdraw_callback` now saves its message id to DB (`active_message_id`) and state, so the "Вывод звезд" screen gets deleted later.
2. Added `withdraw_error` helper: deletes the user's amount message and the saved main message, then sends a bold error with a "Главное меню" button (callback "back" — edits the message into the hearts main menu). Applied to: non-integer input, min 50, max 10,000 (new check), insufficient balance.
3. `confirm_withdraw` now deletes the user's amount message and the saved main message; "Закрыть"/"close" buttons replaced with "Главное меню" (callback "back") in both insufficient-balance and queue messages.
4. Withdraw and deposit max lowered from 100,000 to 10,000 (text and backend, error shows "10,000").
5. `back_callback` now updates `active_message_id` in DB so the edited message becomes the saved main message.

## Made Changes (hearts.py) — Spin Animation Speed
1. Heart reveal interval in the spin animation reduced from 0.6s to 0.5s.

## Made Changes (hearts.py) — Fix Missing _acquire_check/_release_check Functions
1. Added `_acquire_check(user_id)` and `_release_check(user_id)` functions that were referenced in `piarflow_check` and `check_sub_callback` but never defined. Copied the pattern from `miner.py` (lines 315-323) — simple in-memory set to prevent double-checking race conditions.
2. Both functions were already being called in `piarflow_check` (line 473) and `check_sub_callback` (line 4304) — they just needed the definitions.

## Made Changes (hearts.py) — Shared Sponsors DB, Price Removed
1. own_sponsors storage moved to shared data/own_sponsors.db (same table as krug/miner). init_own_sponsors_db() migrates local rows once, seeds defaults if empty. load_own_sponsors + /add /del /off /on /list_own use the shared DB.
2. /add: --price removed (fixed reward policy); orders created with price=0; /list_own no longer shows per-sub price/dues.
3. on_startup: background loop reloads sponsor cache every 60s — sponsors added in other bots appear automatically.

## Made Changes (hearts.py) — Mandatory Subscription Gate (Own Sponsors)
1. `play:free`: mandatory own-sponsors gate first (krug-style text + 2-per-row buttons + «Проверить» with icon 5938252440926163756). If not subscribed — gate shown. If subscribed → then checks PiarFlow penalty/sponsors.
2. `piarflow:check` now ONLY handles PiarFlow sponsors (own channels handled by separate `check_hearts_sub` callback on «Проверить»).
3. `check_hearts_sub` callback: on success triggers `play:free` (fake callback).
4. `build_penalty_keyboard`: ONLY PiarFlow sponsors (unsubscribed + new). Own sponsors removed from penalties.
5. `piarflow_check` no longer gates on own channels — own channels handled by dedicated gate.

## Made Changes (hearts.py) — Removed Own-Sponsor Penalties
1. Removed own-sponsor penalty logic from `_piarflow_check_inner`: own channels no longer tracked in penalties/returns.
2. `build_penalty_keyboard` shows ONLY PiarFlow sponsors (unsubscribed + new). Returns 3 values.
3. Own-channel returns removed from penalty flow — own returns no longer tracked in penalties or subscription_stats.
4. Penalty keyboard shows ONLY PiarFlow sponsors (unsubscribed + new). Returns 3 values.
5. `piarflow_check` no longer gates on own channels — own channels handled by dedicated gate (`check_hearts_sub`).
5. `check_hearts_sub` callback for mandatory own-subscription gate at free spin.

## Fixes (hearts.py) — Indentation and Context Manager
1. Fixed indentation error in `piarflow_check` / `_piarflow_check_inner` (missing body after decorator).
2. Fixed `sponsors_connect` context manager: added `_SponsorsContext` class and `sponsors_connect_ctx()` factory. Updated all usages to `async with sponsors_connect_ctx() as db:`.

## Fixes (hearts.py) — Admin Panel Fixes (2026-11-25)
1. Added 'issued' event recording in `show_subscribe_prompt()` for OWN sponsors gate — fixes "Выдано просмотров = 0" statistic.
2. Fixed PIARFLOW balance display with correct API key fallbacks (`earned_all_time`, `withdrawn_total`).
3. Added PIARFLOW earnings to `total_earnings` and `net_profit` in finance panels.
4. Changed profit calculation to revenue - expenses (matching krug.py pattern).
5. Moved `callback_query.answer()` before long DB operations to prevent "query too old" errors.
6. Updated finance section labels to match krug.py style (revenue/expenses/profit).
7. Updated overview finance section with proper revenue/expenses/profit structure.

## Fixes (hearts.py) — Admin Panel Fixes v2 (2026-11-25)
1. Fixed UnboundLocalError in admin_finance_callback (pf_earned_all_time scope issue).
2. Added DB migration for `ref_earned`, `completed_count`, `activity_bonus_active`, `activity_bonus_claimed`, `activity_bonus_streak` columns.
3. Removed 'Пользователь' button from admin menu (use Модерация → Проверить юзера).
4. Removed duplicate 'Всего прокрутов' row in overview (keep 'Игр всего').
5. Renamed 'Выдано просмотров' → 'Выдано спонсоров' in all admin panels.
6. Added PiarFlow 'issued' event recording in `record_pf_issued()` when sponsors fetched — now both OWN and PiarFlow tracked.
7. Removed '24ч' row from sponsors statistics.
8. Added `record_pf_issued()` helper function.
9. Fixed admin_moderation to use `admin_check_user` instead of removed `admin_users`.
10. Fixed sponsor stats: admin_overview and admin_sponsors now use PIARFLOW API data (sold_subs, not_counted, earned, available_to_withdraw) as source of truth instead of local subscription_stats. Local DB only tracks OWN sponsors (subscribed/issued) and webhook events (unsubscribed/returned/penalties).
11. Fixed referral top-30 sorting: ORDER BY ref_earned DESC, referals DESC (was alphabetical by username).12. Admin sponsors stats redesigned: OWN renamed to "Обязательные подписки"; new aggregated "Спонсоры" section via `sponsors_core.stats.pool_metrics` (all services: subscriptions, unique users, earned, unsubscribes, returns, active penalties); per-service blocks PIARFLOW and FLYER. admin_overview sponsor summary shows combined stats.

## Sponsor penalties — all services + legacy mirror fix
- `sponsors_core.penalty.sync_legacy_flags` now mirrors active penalties from ALL sources (was piarflow-only); new `add_urls` mode: "orphans" (default, miner/hearts — url goes to unsubscribed_links only when detect-phase won't handle it, fixing known_set swallowing the violation) / "all" (krug — no detect phase, urls needed for penalty keyboard). krug penalty loop interval 180s -> 60s. Penalty block stays instant via `is_penalized()`; webhook->penalty message latency ~30s (miner/hearts), ~60s (krug).

## Sponsor gate API (sponsors_core/gate.py)
- New `sponsor_gate.check()` -> GateResult{ok, penalized, own_ok, own_unsubscribed, order_ok}; check_all=False early-exits on penalty, True computes all components. `penalty.is_active()` unifies core+legacy flag check; `has_active_penalty` in all 3 bots is now a one-line delegate. own/order gate blocks in check_sponsors_background (miner/hearts) and krug view_circles now go through gate.check.

- fix: hearts piarflow_check crashed on remaining sponsors (tuple vs dict) after refactor — remaining now list of {"link": url}

## fix: piarflow_check crash on empty link list
- `_piarflow_check_inner` used `else []` for `sponsors_data` when user had no links; downstream `.items()` raised AttributeError. Changed to `else {}` (same as miner.py).

## fix: traffy per-user assignment_id in subscription checks
- Traffy assignments are per (telegram_id, bot API key), but sponsors.ext_id (UNIQUE source+url) kept only the last issued assignment -> check_subscriptions verified OTHER users' assignments -> always empty/pending.
- user_subscriptions gained ext_id column (auto-migration ALTER); mark_issued now upserts per-user ext_id; traffy _assignment_ids_for_urls/verify_subscription resolve assignment_id per user (fallback to sponsors.ext_id).
- Backfilled ext_id for existing krug cached sponsor pools (piarflow_sponsors_json/ad_sponsors_json).
- penalty keyboard: only unsubscribed sponsors, no fresh get_sponsors_for_user fetch (matches krug fix; stops burning sponsor issuance/API calls on every rebuild)
- Admin panel unified with tasks style: _adm_d now renders deltas (+N/-N italic, was always empty), section titles resolve to tg-emoji, admin menu + Обновить/Назад buttons use the same custom emoji ids as tasks admin, main screens use <h1>+<blockquote> headers.
