# Miner Project Change Log

- /stats fix: send overview via send_rich_message when text contains <table> (plain HTML parse_mode rejected tables).

- /stats command now shows the full admin overview metrics (rich sections) immediately instead of just the menu; overview text extracted to _admin_overview_text() shared by command and callback.

- Linkni over-crediting fix: switched linkni_check_and_grant to billable_events() — API emits an event per check, dedup by timestamp credited every check; now only streak start per sub_code is rewarded (state in sponsors.db linkni_state).

- Admin menu reordered — Спонсоры+Реклама together after stats/users, engagement middle, tools last.

- Sponsor earnings audit: linkni get_stats now counts subs from sponsors.db (was local subscription_stats via _BOT_DB which lacks "tasks" and is empty for bots not writing it) — linkni earned no longer 0. pool_metrics earned_est now converts USD-ccy sources (traffy/linkni/botohub-usd-mode) to RUB so estimates are not ~80x understated.

- sponsors_core pool_metrics earned_est now all-time estimate (subscription events + uncovered active subs) instead of current-subs-only — sponsor "Заработано" no longer shows ~0 for services without API totals.

- Admin overview slimmed to key metrics: users(+24h), mining stats (active miners, activations, mined stars), user earnings, payouts, sponsor earnings, admin profit, total subscriptions. Added "Реклама" stub button + admin_ads handler in both admin menus.

**2026-12-06: admin stats — deltas removed**
1. `_adm_d()` returns "" — all `(+N)` delta suffixes in admin table titles/rows removed; clean stats only.

**2026-12-06: admin UI — Rich Messages tables**
1. Module + sponsors-local `fmt_row`/`fmt_header`/`fmt_section` now emit `<h3>` + `<table striped compact>` rows via shared `_adm_row`/`_adm_sec`/`_adm_d` helpers — every admin section renders as a real Telegram rich-message table.
2. `_install_rich(bot)` wraps `bot.send_message`/`bot.edit_message_text` to route `<table` texts through `sendRichMessage`/`rich_message`; `edit_active_message` handles rich edits/sends.
3. aiogram 3.34.0 required (`InputRichMessage`, `send_rich_message`).

**2026-12-06: admin UI rework — no <pre>, premium emoji**
1. Module `fmt_row`/`fmt_header`/`fmt_section` + sponsors-local helpers now emit `label — <b>value</b>` rows with bold titles — every admin section lost its `<pre>` wrapper. Tops/promo/sponsor stat blocks unwrapped too.
2. New `_admin_title()` maps unicode emoji in section titles to `<tg-emoji>` premium entities.
3. ~56 admin buttons got `icon_custom_emoji_id`.

**2026-12-06: per-bot own-sponsor control**
1. `/off ID <bot>` and `/on ID <bot>` (bot = hearts/miner/krug) toggle the sponsor only for that bot via `own_core.set_bot_disabled` (`disabled_bots` column in own_sponsors.db); plain `/off ID`/`/on ID` still toggle globally. `/list_own` shows `⛔bot` markers for per-bot-disabled sponsors.

**2026-11-30: sponsor subs metric merges core + local history**
1. New `sponsor_task_counts_all(bot_name, conn)` in sponsors_core.stats: union of sponsors.db urls (events+user_subscriptions) and local `subscription_stats` (type='piarflow', actions subscribed/completed), dedup by url. Help stats and tops now show full history again (~1000+) instead of only post-refactor core data (15).

**2026-11-30: revert sponsor_task_counts to cumulative history**
1. Removed the "active-only" filter — metric counts all confirmed 'subscribed' events ∪ current subscribed pairs again. Unsubscribes no longer reduce tops/help stats; own stays excluded.

**2026-11-30: rename "Задания" to "Спонсоры" in help/weekly tops**
1. Help stats label "Выполнено заданий" → "Подписки на спонсоров"; weekly top category "tasks" title → "Спонсоры" (data source unchanged: sponsor_task_counts).

**2026-11-30: sponsor task counts now reflect unsubscribes**
1. Core `sponsor_task_counts` excludes sponsor pairs whose latest status isn't 'subscribed' (user_subscriptions status or later 'unsubscribed' event) — "Выполнено заданий" stats and sponsor tops decrease when users unsubscribe.

**2026-11-30: own subscription metrics via core own_user_subs**
1. `check_own_channels_subscription` now uses `check_subscriptions_detail` + `own_core.record_subs` — per-channel current subscription state persisted in shared `own_sponsors.db`.
2. Admin own stats: "Подписок"/"Уникальных юзеров" now from `own_core.own_metrics("miner")` (current state) instead of event-log counts in `subscription_stats`; "Выдано" unchanged (local 'own'/'issued').

**2026-11-30: admin users stats split into blocks**
1. `admin_users` screen: single "ОБЗОР" table split into sections — 👥 ПОЛЬЗОВАТЕЛИ / 💰 ФИНАНСЫ / ⛏ МАЙНЕР / 🎁 ПРИПИСКА (same <pre>-table style as other admin screens).

**2026-11-30: dead sponsor links (not_counted) cleanup + flyer fix**
1. `not_counted` links (service refused to count, e.g. piarflow rejects) are now treated as dead: excluded from check `all_links`, purged from `sponsor_links` (`all_current`), dropped from `pending_sponsor_links`, filtered out of penalty keyboard (both unsubscribed resubscribe buttons and newly issued links), and skipped in `detect_sponsor_violations`. They no longer block, re-appear or get re-checked.
2. `unsubscribed_links` write-back now drops links whose current status is `not_counted` — a dead link can no longer keep the user in penalty forever.
3. `sponsors_core/adapters/flyer.py`: `/check_task` now sends `user_id` (required by API); `incomplete` status no longer maps to `unsubscribed` (was causing false unsubscribed/penalty loop — task simply not done yet, keeps being checked, doesn't block); `unavailable` -> `not_counted` (dead task).

## Made Changes (miner.py)

**2026-11-29: sponsor stats metrics fix**
1. `pool_metrics` subscribed/unique_users now from `user_subscriptions` (events incomplete) — restores real values.
2. Admin "Спонсоры": restored "Уникальных юзеров"/"Вернулись" rows; removed duplicate "Штрафов" and "Не засчитано" rows. Added "Уникальных юзеров" to 🌐 Спонсоры block in main stats.
3. Sponsors panel merged to single message: local table width 44, page buttons removed, all rows kept.
4. NEW `sponsor_task_counts(bot, since_ts)` in sponsors_core.stats — confirmed sponsor subscriptions per user across ALL services (union subscription_events+user_subscriptions, dedup by sponsor_id; own excluded). «Выполнено заданий» in help, top "Задания" leaderboard and weekly prize leaders now count all sponsor services instead of piarflow+own only.
5. NEW `user_sponsor_stats(bot, user_id)` — per-user sponsor stats across all services. Admin user card (withdrawal text + user info) now shows "ПОДПИСКИ СПОНСОРЫ" aggregated block with per-source breakdown; own removed from display (own_active side-effect refresh preserved). `render_subscription_stats` kept for /check per-link stats.

**2026-11-29: TRAFFY sponsor service**
1. New sponsor source `traffy` via `sponsors_core/adapters/traffy.py` (per-bot `TRAFFY_API_KEY_MINER`, `x-publisher-api-key` header; POST /publisher/tasks + /tasks/check by assignment_ids; stats/balance in USD).
2. Webhook `/sponsors/webhook/traffy?bot=miner` — per-bot `TRAFFY_WEBHOOK_SECRET_MINER`; retention-only events.
3. Admin "Спонсоры"/"Статистика": TRAFFY table in RUB (USD→RUB via free CBR rate, 1h cache); included in earned/available totals. Per-bot webhook secrets set. NOTE: needs moderation in Traffy (401 until active).

**2026-11-29: TRAFSLY sponsor service**
1. New sponsor source `trafsly` via `sponsors_core/adapters/trafsly.py` (per-bot `TRAFSLY_API_KEY_MINER`, `Auth:` header; issue=POST /api/v1/get-sponsors, check=POST /api/v1/confirm-subscription which also credits payment, stats=GET /statistic?action=summary → all-time revenue RUB).
2. Webhook `/sponsors/webhook/trafsly` — HMAC-SHA256 (`X-Trafsly-Signature` over `ts.body`, `Api-Key` header == `TRAFSLY_WEBHOOK_SECRET`), bot attribution via `bot_id` in `webhooks[0]` → `TRAFSLY_BOT_ID_*`. Dedup by `webhook_id`.
3. Admin "Спонсоры"/"Статистика": TRAFSLY table + all-time earned in totals; available-to-withdraw = 0 (no per-bot balance endpoint with bot token).

**2026-11-28: BOTOHUB sponsor service**
1. New sponsor source `botohub` via `sponsors_core/adapters/botohub.py` (per-bot `BOTOHUB_API_KEY_MINER`, POST /get-tasks-extended).
2. Admin "Спонсоры": BOTOHUB table added. NOTE: no webhooks/stats API → earned/available = 0.

**2026-11-28: TGRASS sponsor service**
1. New sponsor source `tgrass` via `sponsors_core/adapters/tgrass.py` (per-bot `TGRASS_API_KEY_MINER`; `Auth:` header, POST /tasks + /check by offer_id).
2. Webhook `/sponsors/webhook/tgrass?key=...&bot=miner` — URLs configured per-bot in @tgrassbot.
3. Admin "Спонсоры": TGRASS table added; earned_est + balance in totals and admin_overview.
4. All-time earned: adapter accumulates daily `/statistics` into `sponsors.db.daily_stats` (60-day backfill) → `total_earned` with earned_est fallback.

**2026-11-28: MGRAM sponsor service**
1. New sponsor source `mgram` via `sponsors_core/adapters/mgram.py` (per-bot `MGRAM_API_KEY_MINER`, webhook secret `MGRAM_WEBHOOK_SECRET_MINER`).
2. Admin "Спонсоры": added MGRAM table (same format as PIARFLOW/FLYER); earnings/balance from API included in 🌐 Спонсоры totals and admin_overview.
3. NOTE: MGRAM `/balance` is account-level — same value shown in all 3 bots.

**2026-11-26:**
1. "Финансы" button reworked krug-style: 💳 Доход (Пополнения, PIARFLOW заработок, Итого) / 💸 Расход (Выводы, Итого) / 💰 Прибыль (Итого). Expenses = withdrawals only; user rewards (wins, mined, top, promo) no longer count as expenses or income.
2. "Статистика" overview finance block reduced to 3 rows: Заработано (PIARFLOW), Выведено, Чистая прибыль.
3. "Контент" promo block extended: Выдано звезд, Выдано времени (HH:MM:SS via `format_duration`; promo `amount` for type `mining` is seconds). Removed "📬 ОЧЕРЕДЬ" block.
4. Fixed PIARFLOW stats always zero: Factory API responses are nested (`bot`, `balance`, `totals`) and were read from the top level. Unwrapped in `sponsors_core/integration.py`; finance uses per-bot `earned` via `piarflow_metrics`.
5. Added migration for missing column `activity_bonus_was_removed` in users table (fixes SQLite error on admin_bonus callback).

**2026-11-25:**
1. Fixed admin panel: removed duplicate "Финансы" button, added "Пользователи" button back with callback to admin_users.
2. Fixed PIARFLOW stats audit: removed incorrect `pf_unique = pf_sold_subs` assignment (unique users != sold subscriptions).
3. Added PIARFLOW earnings to profit calculation in admin_overview.
4. Fixed profit formatting: added int() conversion for clean integer display.
5. Updated PIARFLOW section labels: "Продано подписок", "Засчитано", "Выдано спонсоров", "Заработано", "Доступно к выводу".
6. Unified PIARFLOW section between admin_overview and admin_sponsors (same labels and 24h metric).
7. Added pf_subs_24h query to admin_overview.
2. Fixed referral stats: `ref_earned` and `completed_count` now updated when referred user starts/restarts miner (first start = +1 completed_count, +1 ref_earned; subsequent restarts = +1 ref_earned).
3. Fixed admin_overview: fixed `own_completed` undefined error in `render_subscription_stats` (now uses `own_24h_completed` parameter).
4. Fixed OWN sponsor stats logic: OWN subscriptions never "complete" — they stay active. Changed `own_total` to count all ever-issued subscriptions (subscribed + issued), `own_completed` = 0, `own_not_counted` = 0. Updated daily snapshots metric from `own_subs_completed` to `own_total`.
5. Fixed OWN subscription tracking: added recording of `action='subscribed'` events in subscription_stats when user passes own channels check (check_miner_sub_callback, start_miner, show_subscribe_prompt). Previously only 'issued' was recorded, making 'Всего' и "Активные" show 0.
6. Fixed OWN stats queries: removed 'completed' from all OWN-specific queries (users_with_tasks, daily_snapshots, all-time stats). OWN subscriptions only use 'subscribed' + 'issued' actions.
7. Fixed OWN task queries in admin_overview: changed `action='completed'` to `action IN ('subscribed', 'issued')` for OWN subscriptions (never completed). Fixed own_total calculation in sponsor detail view (subscribed + issued). Fixed incorrect query in show_subscribe_prompt callback (OWN tasks).
8. Fixed admin_sponsors callback: corrected parameter order in `render_subscription_stats` call (own_total, own_active, own_completed were swapped with PIARFLOW params). Changed `own_active` parameter from `pf_active_subscribed` to `own_unique` (distinct users with OWN subscriptions).
9. Added `<pre>` tags around subscription stats table output for proper monospace formatting - tables now display correctly with box-drawing characters.
10. Unified admin menu structure across all 3 bots: 📊 Статистика, 🎮 Контент, 🔗 Рефералка, 🎁 Бонус, 💰 Финансы, 🏆 Топы, 🎯 Спонсоры, 🔨 Модерация.
11. Unified admin menu layout to match spec: Row1(stats+users), Row2(content+refs), Row3(bonus+sponsors), Row4(finance+tops), Row5(moderation), Row6(close).
12. Simplified sponsor stats in admin_overview and admin_sponsors to 3-row format per section (Подписок, Выдано спонсоров, Уникальных юзеров) with delta indicators, matching krug's fmt_section style.
13. Fixed sponsor stats: admin_overview and admin_sponsors now use PIARFLOW API data (sold_subs, not_counted, earned, available_to_withdraw) as source of truth instead of local subscription_stats. Local DB only tracks OWN sponsors (subscribed/issued) and webhook events (unsubscribed/returned/penalties).
14. Fixed referral top-30 sorting: ORDER BY ref_earned DESC, referals DESC (was alphabetical by username).
15. Fixed missing pf_views_issued and pf_unique variables in admin_overview (added queries for issued count and distinct users from subscription_stats).

**Recent changes (Jan 2025):
1. Reduced activity bonus rewards: miner streak rewards changed to 10, 25, 40, 55, 70, 85, 100 minutes.
2. Unified throw rewards: sponsor reward changed from 3 throws to 1 throw. own channels reward changed from 3 throws to 1 throw.
3. Referral system hearts overhaul: removed 2★ bonus, now grants 2 throws once per ref (10 games) + 1 throw per every 10 games from all refs. Added ref_games_tracking table.
4. Mining startup info: added line showing counted sponsors when grant_seconds > 0.

**Previous changes:
1. Fixed first launch bonus accumulation: first launch without sponsors no longer adds bonus_mining_seconds to base 15 minutes.
2. Removed order reward from sync_order_holds to prevent duplicate throw awards.
3. Fixed false penalty on first launch: penalty detection now checks if user ever had sponsors.
4. Fixed sponsor reward duplication bug: removed duplicate reward paths that caused incorrect bonus calculations.
5. Fixed X2 activation bug: X2 no longer awards +15 minutes per sponsor.
6. Updated channel link.
7. Fixed own channels reward bug: verified actual subscription before awarding bonus.
8. Fixed games log timezone in hearts.py to match Moscow timezone.

## Made Changes (cas.py) — Double Settlement Fix
1. `save_game_results` got parameter `settle: bool = True`.
2. Removed duplicate `set_user_balance` calls in simple games.
3. Fixed session games to avoid duplicate balance updates.

## Made Changes (cas.py) — Cleanup Duplicates
1. Removed global duplicates: `calculate_collector_bank`, `get_xp_to_next_league`, `get_league_display_name`.
2. Unified 10× `handle_custom_bet_input` into one handler.

## Made Changes (cas.py) — Game Core
1. Unified dice core: `play_dice_core` + `send_game_to_channel`.
2. Fixed RecursionError in `record_game_cashout`.
3. Fixed 11 callback/query names.
## Made Changes (miner.py) — Withdraw Flow Cleanup
1. `confirm_withdraw` now deletes the user's amount message (from state) and the main message saved in DB (`active_message_id`, the "Вывод звезд" screen).
2. "Закрыть" button under the withdraw-queue message replaced with "Главное меню" (same icon emoji id) — edits the message back to the main miner menu via `back_to_main`.
3. `back_to_main` handler now updates `active_message_id` in DB so the edited message becomes the saved main message.

## Made Changes (miner.py) — Insufficient Balance Cleanup
1. In `process_withdraw_amount`, when balance is insufficient: delete the user's amount message and the saved main message (`active_message_id`), and add a "Главное меню" button (back_to_main, same icon) under the "Недостаточно звёзд на балансе" message.

## Made Changes (miner.py) — Withdraw Validation Rework
1. `withdraw_callback` now saves its message id to DB (`active_message_id`) and state, so `confirm_withdraw` deletes the "Вывод звезд" screen correctly.
2. Withdraw max lowered from 100000 to 10,000 (text and backend validation with "Максимальный вывод 10,000 ⭐️" message).
3. Added shared `withdraw_error` helper: deletes the user's message and the saved main message, then sends a bold error text with a "Главное меню" button (back_to_main, same icon). Applied to: non-integer input, min 50, max 10,000, insufficient balance.

## Made Changes (miner.py) — Deposit Max Limit
1. Deposit (Пополнение) max lowered from 100,000 to 10,000: updated screen text and backend validation error to display "10,000".

## Made Changes (miner.py) — Fix DB connection scope bug
1. Fixed AttributeError in check_sponsors_background: the referrer notification code was using `db.execute()` outside the `async with connect_db() as db:` block (connection already closed). Moved all referrer logic inside the same context manager.

## Made Changes (miner.py) — Fix Wrong Keyboard on Active Miner Menu
1. Root cause of "Продлить майнер shown while miner is active" bug: in `show_miner_menu` the correct `create_start_keyboard(True)` (Обновить баланс / Ускорить Х2 на 1 час) was assigned inside the `if has_time:` branch, but immediately after the if/else an UNCONDITIONAL hardcoded `InlineKeyboardMarkup` with a single "Продлить майнер" button overwrote it (dead code).
2. Fix: moved the hardcoded "Продлить майнер" keyboard into the `else:` (stopped) branch only. Active miner now shows "Обновить баланс" + "Ускорить Х2 на 1 час".
3. Affected all 7 callers of show_miner_menu (back_to_promo, promo, promo_back, back_to_start, etc.) whenever the miner was actually active.
4. The other hardcoded "МАЙНЕР ОСТАНОВЛЕН" + "Продлить майнер" blocks (back_to_promo/promo_back/back_to_start elif no_sponsors branches) are stopped-state only — left unchanged.

## Made Changes (miner.py) — Shared Sponsors DB, Price Removed
1. own_sponsors storage moved to shared data/own_sponsors.db (same table as krug/hearts). init_own_sponsors_db() migrates local rows once, seeds defaults if empty. load_own_sponsors + /add /del /off /on /list_own use the shared DB.
2. /add: --price removed (fixed reward policy); orders created with price=0; /list_own no longer shows per-sub price/dues. Orders pool (own_orders) stays local for now.
3. on_startup: background loop reloads sponsor cache every 60s — sponsors added in other bots appear automatically.

## Made Changes (miner.py) — Mandatory Subscription Gate (Own Sponsors)
1. `start_miner`: mandatory own-sponsors gate first (krug-style text + 2-per-row buttons + «Проверить» with icon 5938252440926163756). If not subscribed — gate shown. If subscribed → proceed to PiarFlow sponsors (penalty/new).
3. `build_penalty_keyboard`: ONLY PiarFlow sponsors (unsubscribed + new). Own sponsors removed from penalties.
4. `check_miner_sub` callback: on success calls `start_miner` (fake callback).
5. First miner launch (first_mine=0): after own-subscription passed → 15 min without needing PiarFlow sponsors.
6. PiarFlow sponsors checked ONLY if own-subscription passed AND not first_mine.
7. Own sponsors no longer in penalties/tops/stats — pure gate.

## Made Changes (miner.py) — Removed Own-Sponsor Penalties
1. Removed own-sponsor penalty logic from `check_sponsors_background`: own channels no longer tracked in penalties/returns.
2. `build_penalty_keyboard` now shows ONLY PiarFlow sponsors (unsubscribed + new). Own sponsors completely removed from penalties.
3. Own-channel returns removed from penalty flow — own returns no longer tracked in penalties or subscription_stats.
4. Own-channel statistics (`count_new_own_subscriptions`, `own_total`, `own_completed`, `own_active`) preserved — only the punitive layer removed.
5. Penalty keyboard now shows ONLY PiarFlow sponsors (unsubscribed + new).

## Fixes (miner.py) — Indentation and Context Manager
1. Fixed `sponsors_connect` context manager: added `_SponsorsContext` class with `__aenter__`/`__aexit__` and `sponsors_connect_ctx()` factory. Updated all usages to `async with sponsors_connect_ctx() as db:`.

## Fixes (miner.py) — Admin Panel Fixes (2026-11-25)
1. Added 'issued' event recording in `show_subscribe_prompt()` for OWN sponsors gate — fixes "Выдано просмотров = 0" statistic.
2. Fixed PIARFLOW balance display with correct API key fallbacks (`earned_all_time`, `withdrawn_total`).
3. Added PIARFLOW earnings to `total_earned` and `net_profit` in finance panels.
4. Changed profit calculation to revenue - expenses (matching krug.py pattern).
5. Moved `callback_query.answer()` before long DB operations to prevent "query too old" errors.
6. Added PIARFLOW earnings row to finance section.
7. All admin callbacks now answer immediately before DB operations.

## Fixes (miner.py) — Admin Panel Fixes v2 (2026-11-25)
1. Added DB migration for `activity_bonus_active`, `ref_earned` columns.
2. Removed 'Пользователи' button from admin menu (use Модерация → Проверить юзера).
3. Renamed 'Выдано просмотров' → 'Выдано спонсоров' in all admin panels.
4. Added PiarFlow 'issued' event recording in `record_pf_issued()` when sponsors fetched — now both OWN and PiarFlow tracked.
5. Removed '24ч' row from sponsors statistics.
6. Added `record_pf_issued()` helper function.12. Admin sponsors stats redesigned: OWN renamed to "Обязательные подписки"; new aggregated "Спонсоры" section via `sponsors_core.stats.pool_metrics` (all services: subscriptions, unique users, earned, unsubscribes, returns, active penalties); per-service blocks PIARFLOW and FLYER. admin_overview sponsor summary shows combined stats.

## Sponsor penalties — all services + legacy mirror fix
- `sponsors_core.penalty.sync_legacy_flags` now mirrors active penalties from ALL sources (was piarflow-only); new `add_urls` mode: "orphans" (default, miner/hearts — url goes to unsubscribed_links only when detect-phase won't handle it, fixing known_set swallowing the violation) / "all" (krug — no detect phase, urls needed for penalty keyboard). krug penalty loop interval 180s -> 60s. Penalty block stays instant via `is_penalized()`; webhook->penalty message latency ~30s (miner/hearts), ~60s (krug).

## Sponsor gate API (sponsors_core/gate.py)
- New `sponsor_gate.check()` -> GateResult{ok, penalized, own_ok, own_unsubscribed, order_ok}; check_all=False early-exits on penalty, True computes all components. `penalty.is_active()` unifies core+legacy flag check; `has_active_penalty` in all 3 bots is now a one-line delegate. own/order gate blocks in check_sponsors_background (miner/hearts) and krug view_circles now go through gate.check.

## fix: traffy per-user assignment_id in subscription checks
- Traffy assignments are per (telegram_id, bot API key), but sponsors.ext_id (UNIQUE source+url) kept only the last issued assignment -> check_subscriptions verified OTHER users' assignments -> always empty/pending.
- user_subscriptions gained ext_id column (auto-migration ALTER); mark_issued now upserts per-user ext_id; traffy _assignment_ids_for_urls/verify_subscription resolve assignment_id per user (fallback to sponsors.ext_id).
- Backfilled ext_id for existing krug cached sponsor pools (piarflow_sponsors_json/ad_sponsors_json).
- penalty keyboard: only unsubscribed sponsors, no fresh get_sponsors_for_user fetch (matches krug fix; stops burning sponsor issuance/API calls on every rebuild)
- Admin panel unified with tasks style: _adm_d now renders deltas (+N/-N italic, was always empty), section titles resolve to tg-emoji, admin menu + Обновить/Назад buttons use the same custom emoji ids as tasks admin, main screens use <h1>+<blockquote> headers.
