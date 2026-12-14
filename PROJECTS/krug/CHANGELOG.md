# Krug Bot Changelog

- /stats fix: send overview via send_rich_message when text contains <table> (plain HTML parse_mode rejected tables).

- /stats command now shows the full admin overview metrics (rich sections, bilingual) immediately instead of just the menu; overview text extracted to _admin_overview_text(lang) shared by command and callback.

- Linkni over-crediting fix: switched linkni_check_and_grant to billable_events() — API emits an event per check, dedup by timestamp credited every check; now only streak start per sub_code is rewarded (state in sponsors.db linkni_state).

- Admin menu reordered — Спонсоры+Реклама, Задания+Финансы, Топы+Рефералка, tools last.

## Made Changes — admin stats: removed all delta metrics (2026-12-06)

- Sponsor earnings audit: linkni get_stats now counts subs from sponsors.db (was local subscription_stats via _BOT_DB which lacks "tasks" and is empty for bots not writing it) — linkni earned no longer 0. pool_metrics earned_est now converts USD-ccy sources (traffy/linkni/botohub-usd-mode) to RUB so estimates are not ~80x understated.

- sponsors_core pool_metrics earned_est now all-time estimate (subscription events + uncovered active subs) instead of current-subs-only — sponsor "Заработано" no longer shows ~0 for services without API totals.

- Admin overview slimmed to key metrics (bilingual): users(+24h/online), circles/views/likes/dislikes, user earnings (task rewards+refs), finance (topups/sponsor earnings/author payouts/profit), total subscriptions. Added TEXTS keys k_likes/k_dislikes/k_sec_earned/k_reklama/k_ads_wip (ru+en), "Реклама" button in both admin menus + admin_ads stub handler. Removed dead duplicate admin_overview_callback.
1. `_adm_d()` now returns "" — every `(+N)`/`(0 ▼ -100.0% (47.0))` delta in section titles and table rows is gone across all admin screens. Clean values only.

## Made Changes — sponsor pool reserve + views reward fix + toast emoji (2026-12-06)
1. **Ad sponsor reserve**: new `_rebalanced_split()` keeps tab≥3 / ad≥2 alive sponsors — dead (not_counted) and confirmed (subscribed/completed) links are dropped and both sides are topped up via fresh `get_sponsors_for_user` issues (5min cooldown via `_refill_ts`). Ad-reserved sponsors never leak into the tab; `get_piarflow_sponsors`/`get_piarflow_ad_sponsors` now return the rebalanced lists, so feed ads actually have sponsors to show in `next_circle_`/`view_circles`/`send_random_circle`.
2. **Views reward fix**: `piarflow:check` granted `len(subscribed_links)*2` where subscribed_links covered ALL historical links (unsubscribed_links + pending + sponsor_links + cached) — users got e.g. +20 views for 2 visible sponsors. Now rewards only links from the current issuance pool (pending_links + cached tab/ad sponsors).
3. **Toast raw markup**: `k_task_completed_toast` was formatted with `p0=EMOJI['check']` (`<tg-emoji>` entity) into `answerCallbackQuery` plain text — showed literal tag on task completion during sponsor check. Now plain '✅'.

## Made Changes — admin UI: real Rich Messages tables (2026-12-06)
1. **Admin sections are now Telegram Rich Messages**: all `fmt_row`/`fmt_section`/`fmt_header`/`fmt_pre_row` helpers (61 defs across admin screens) emit `<h3>` section headings + `<table striped compact>` with `<tr><td>` rows instead of plain text. Shared helpers `_adm_row`/`_adm_sec`/`_adm_d` render `label | <b>value</b> (+delta)`; empty values become `colspan=2` rows.
2. **Rich send path**: `_install_rich(bot)` wraps `bot.send_message`/`bot.edit_message_text` — any text containing `<table` is sent via `sendRichMessage`/`editMessageText(rich_message=InputRichMessage(html=...))`. `edit_active_message` routes table texts through `rich_message` param / `bot.send_rich_message`.
3. Photo-caption admin notifications (profile edit + author application) now send photo without caption + separate rich message when text has tables.
4. aiogram bumped to 3.34.0 for `InputRichMessage`/`send_rich_message` support.

## Made Changes — admin UI: no more <pre>, premium emoji everywhere (2026-12-06)
1. **All `<pre>` removed from admin**: 11 admin screens (users, stat_tx, overview, content, finance, refs, sponsors, tasks_stats/config/category, checks_list) now render `label — <b>value</b>` rows under bold section titles instead of monospace ASCII tables. `fmt_pre_row` → `label — value`; TEXTS templates for tops/user-profile/check-stats/profile-edit/new-application stripped of `<pre>` wrappers; sponsor pf/own stat blocks unwrapped.
2. **Premium emoji in admin text**: new `_admin_title()` maps leading unicode emoji in section titles to `<tg-emoji>` entities (user/money/gift/tasks/globe/stats/rating/buy/withdraw/settings…).
3. **Premium emoji on buttons**: ~99 admin buttons got `icon_custom_emoji_id` (stats menu, refresh/back/close, own-sponsor admin, checks, tasks, tops nav).

## Made Changes — per-bot own control in commands (2026-12-06)
1. krug `/off ID <bot>` and `/on ID <bot>` (hearts/miner/krug) toggle per-bot via `own_core.set_bot_disabled`; global `/off`/`/on` unchanged. `/list_own` shows `⛔bot` markers. Same commands added to hearts.py and miner.py. New TEXTS keys `k_own_off_bot`/`k_own_on_bot` (ru+en); usage strings updated.

## Made Changes — own-sponsor per-bot control + PRO circles removal (2026-12-02)
1. **Per-bot own-sponsor toggles**: `own_sponsors.disabled_bots` column (CSV) in `own_sponsors.db`; `own_core.load_sponsors(bot_name)`/`load_all(bot_name)` skip sponsors disabled for that bot. hearts/miner pass `BOT_NAME`, krug passes `"krug"`. Existing global `enabled` still kills a sponsor for all bots at once.
2. **krug admin own-sponsors edit screen**: new row of per-bot buttons (`admin_own_sponsor_bot_{sid}_{bot}` for hearts/miner/krug) toggling `disabled_bots` via `own_core.set_bot_disabled`; global toggle/delete unchanged.
3. **SharkW1nNews excluded in krug via data** (was `OWN_EXCLUDED_URLS` hack — removed); row id=1 now has `disabled_bots='krug'`.
4. **PRO circles fully removed**: all handlers/callbacks/keyboards gone earlier; dead TEXTS keys (`pro_circles_header`, `pro_circle_card`, `no_pro_circles*`, `pro_circle_not_found*`, `k_sleduyuschiy_pro`) cleaned from ru+en.

## Made Changes — check activation crash + raw emoji placeholders (2026-12-01)
1. **KeyError 'amount' on check activation**: duplicate TEXTS keys — the effective `check_activated` template expects `{amount}`/`{emoji}` but code formatted only `reward_text` → crash, check link did nothing. New `_fmt_check()` helper supplies all emoji placeholders (`emoji_tasks_title`, `emoji_tasks_checked`, `emoji_cross`, `emoji_check`) + `reward_text`/`amount`/`emoji` kwargs; used for activating/already_used/ended/activated messages.
2. **Raw `{emoji_tasks_title}` shown to users**: `check_activating` was sent without `.format()` — literal placeholder visible. Now formatted; ru+en templates wrapped in `<b>` (bold loading text).

## Made Changes — payment constraint fix + ad recursion fix + HTML escape (2026-12-01)
1. **pending_payments UNIQUE bug (critical)**: `UNIQUE(user_id,provider,payload,status)` broke when a second payment with same payload reached `paid`/`expired` — `_mark_payment` UPDATE threw, row stayed `pending`, and `payments_worker` re-credited coins EVERY cycle (infinite double-credit). Table rebuilt without the constraint via init_db migration (auto-detects `sqlite_autoindex_pending_payments*`); fresh CREATE no longer has UNIQUE.
2. **Ad↔no-balance infinite recursion**: `show_ad_message` filters dead (not_counted) sponsors, but the no-balance branches in `send_random_circle`/`send_circle` used the UNFILTERED `get_piarflow_ad_sponsors` — when all sponsors were dead: show_ad_message→empty→send_random_circle→charge fails→unfiltered non-empty→show_ad_message→… until RecursionError, callback never answered ("nothing happens"). New `get_ad_sponsors_filtered()` used in all three spots; empty → `no_views_left_alert`.
3. **HTML parse crash on author card**: user-authored `profile_desc` was rendered raw inside `<pre>` — any `<`, `>`, `&` broke entity parsing (`can't parse entities: Can't find end tag "pre"`). `html.escape()` applied to desc at all render points (author profile data builder, edit-profile screens, view_author_from_circle, my-purchases card, feed profile card).

## Made Changes — FSM states persisted to SQLite (2026-12-01)
1. **FSM survives restarts**: `dp = Dispatcher()` used aiogram `MemoryStorage` — all in-progress flows (admin ops, author profile, withdraw, comments, checks, payments, ~70 FSM handlers) were lost on restart. New `SqliteFSMStorage(BaseStorage)` writes state+data to `fsm_states` table (PK bot_id+chat_id+user_id, JSON data) in `krug_users.db`; `dp = Dispatcher(storage=SqliteFSMStorage(DB_PATH))`. No handler changes needed — `set_state`/`get_state`/`set_data`/`get_data`/`clear` all persist.
2. Active message IDs were already DB-backed (`users.active_msg_id`/`lang_msg_id`/`ad_msg_id`) — verified all screen transitions update them.

## Made Changes — feed ad becomes persistent gate (2026-12-01)
1. **Ad gates watching until resolved**: once a feed ad is shown (`ad_sponsors_json` non-empty), EVERY watch attempt (`view_circles`, `next_circle`, `send_random_circle`) reshows the same ad instead of sending a circle — until the user subscribes (`ad_sponsors:check` success clears `ad_sponsors_json` + sets `ad_free_until`) or buys ad-free (`offadd_until`/`is_ad_free`). New `pending_feed_ad()` helper.
2. **Ad reshows identical sponsors**: `show_ad_message` reuses stored `ad_sponsors_json` instead of fetching a new random set, so the gate shows the same offer.
3. **Ad consumes the current screen cleanly**: `delete_tracked_messages(keep=callback msg)` before showing — menu/video is replaced by ad, `ad_back` recreates menu; chat stays at one menu + one ad message.
4. Empty-sponsor edge: clears pending + marks `ad_last_views` to prevent show↔send recursion.

## Made Changes — feed ad persistence + tracking fixes (2026-12-01)
1. **Ad message no longer destroyed by navigation**: ad was a plain message whose "Назад" ran `back_to_main` → `edit_active_message` overwrote the ad itself with the main menu — sponsor links lost. Now ad gets `ad_back` callback → sends main menu as a NEW message via `send_active_message`, ad stays in chat. New `users.ad_msg_id` column tracks the ad message; previous ad is deleted when a new one shows; `ad_msg_id` cleared on successful sponsor check. `active_msg_id` zeroed when ad shows so cleanup can't delete it.
2. **Ad frequency dedup**: `%3==0` check fired on every attempt at the same boundary → ad-lock until subscribe (previously masked by double-tracking bug). New `feed_ad_due()` + `users.ad_last_views` — ad shows once per 3-view boundary, then feed continues.
3. **Double view tracking fixed**: `view_circles` handler called `track_circle_view` and `send_random_circle` tracked again after payment — every menu-watch counted 2 views (referral 10 views = 5 real, inflated `circles_watched`, distorted ad cadence). Removed outer call; tracking now only after successful payment.

## Made Changes — view payment ordering + referral gate (2026-11-30)
1. `next_circle_callback` tracked the view (referral progress, `circles_watched`) BEFORE `charge_view_fee` — failed payments still advanced referral counter. `viewed_circles` was also marked before payment in both `next_circle_callback` and `send_random_circle` — unpaid circles were burned from rotation. Now: select → charge → mark viewed → track → send.
2. Referral completion no longer requires `channel_subscribed` — condition is just 10 watched circles, per design.

## Made Changes — daily tasks detection fixes + short names (2026-11-30)
1. **Task type mismatch (critical)**: `task["type"]` was `task_id.split("_")[0]` ("view", "sponsor", "buy"...) but `check_task_progress`/`get_task_progress` are called with semantic types ("view_circles", "subscribe_sponsors", "buy_profile"...) — no task ever matched, all showed 0/N. Added `_task_action_type()` prefix mapping; cached daily pools are re-typed on load.
2. **subscription_stats epoch vs date()**: `created_at` stores unix epoch int, but queries used `date(created_at) = date('now')` → NULL → subscribe_sponsors task always 0, 'issued' dedup never matched (duplicate rows), admin today/yesterday sponsor stats broken. All subscription_stats date filters now use `date(created_at, 'unixepoch')`.
3. **'subscribed' dedup was forever-per-link**: re-subscribing on another day wrote no new row → task couldn't count it. Dedup now per-day.
4. **topup task**: queried `transactions.type='topup'` but actual type is `'balance_topup'` → never detected. Fixed in task progress, task display, admin top-by-deposits, and admin user-card finance block (also fixed 'premium'→'premium_purchase', 'ref_earnings'→'ref_earning'/'ref_bonus').
5. Shortened all daily task names (ru+en) to fit one line, e.g. "Пополнить баланс на 20+ монет" → "Пополнить 20+".

## Made Changes — sponsor reward overpay fix (2026-11-30)
1. `piarflow:check` and `ad_sponsors:check` granted `len(all_links/ad_sponsors) * 2` views — including `not_counted` links the user never subscribed to (10 links → +20 views for 2 real subs). Now grants `len(subscribed_links) * 2` — only actually subscribed links.

## Made Changes — /offadd uses active-message slot (2026-11-30)
1. `/offadd` now sends the period menu via `send_active_message` — deletes the current main menu message and makes the offadd screen the tracked active message (no duplicate main menus after payment flows).
2. `offadd_close` no longer deletes — it edits the same message back into the main menu (watch/profiles/tasks/shop/profile/more + balances); falls back to `show_main_menu` if edit fails.
3. `/offadd` also still tries to delete the user's command message.

## Made Changes — sponsor subs metric merges core + local history (2026-11-30)
1. New `sponsor_task_counts_all(bot_name, conn)` in sponsors_core.stats: union of sponsors.db urls and local `subscription_stats`, dedup by url. `admin_tops_sponsors` combined top uses it — full history restored.

## Made Changes — revert sponsor_task_counts to cumulative history (2026-11-30)
1. Removed the "active-only" filter — tops/help count all confirmed 'subscribed' events ∪ current subscribed pairs again (unsubscribes don't reduce stats; own stays excluded).

## Made Changes — sponsor tops: own removed, counts reflect unsubscribes; tasks metric fix (2026-11-30)
1. `sponsor_task_counts`/`sponsor_task_counts_detail` (core): events-branch now excludes pairs whose latest status isn't subscribed — user_subscriptions with status != 'subscribed' or a later 'unsubscribed' event. Tops/stats now decrease when users unsubscribe (applies to krug + miner + hearts).
2. `admin_tops_sponsors`: OWN section and own counts removed from combined top (own = mandatory gate subs, not sponsor tasks). Sections: combined top-30 + per-service totals. Title updated to "по активным подпискам".
3. Overview "Всего выполнено" was counting only full 5-task days (`completed_json = 5`) → showed 19 while top showed hundreds. Now counts `daily_task_completions` rows (matches top); added "За 24ч" row; new TEXTS key `k_vypolneno_24ch` ru+en.

## Made Changes — admin stats/tops fixes + circle views tracking (2026-11-30)
1. `admin_tops_sponsors` rewritten: was querying non-existent `own_subscription_history`/`piarflow_subscriptions` (always empty). Now uses core `sponsor_task_counts_detail("krug")` (all sponsor services, per-source breakdown) + `own_core.own_user_counts`. Sections: combined top-30, OWN top-30, per-service totals (subs + unique users).
2. `admin_tops_earnings` rewritten: sponsor earnings = completed links × 2 views (was wrongly counted as coins); `ref_earned` is views (+5 per referral), not coins; combined top sorts by views+coins and shows "N 👁 + M 🪙"; tasks section reads `daily_task_completions` reward_views/reward_coins.
3. Circle views: new `circle_views` table + `trg_viewed_circles_view` trigger on `viewed_circles` — every view now records into `circle_views` and increments `circles.views` (previously only one of 6 view paths did). One-time guarded backfill from `viewed_circles` on first run.
4. OWN stats: "Подписок"/"Уникальных" now from core `own_user_subs` (current per-channel subscription state persisted by `gate.check`/`check_own_channels_subscription` via `own_core.record_subs`); "Выдано" stays local `subscription_stats` 'own'/'issued'. `show_subscribe_prompt` now records daily-deduped 'issued' events so krug own-issuance is actually tracked.
5. sponsors_core: `check_subscriptions_detail` returns checked chat_ids; new `own_user_subs` table + `record_subs`/`own_metrics`/`own_user_counts` in own.py; new `sponsor_task_counts_detail` in stats.py.

## Made Changes — admin users stats routing fix (2026-11-30)
1. "👥 Пользователи" button in admin menus (/stats command + admin_stats_menu) pointed to `admin_check_user` (user search FSM) instead of `admin_users` (stats). Fixed — users stats screen (counts, bots/humans, premium, authors, languages, feed types, premium tiers) is reachable again.

## Made Changes — /offadd purchase flow + daily bonus (2026-11-30)
1. `/offadd` now opens a purchase UI instead of free 30-day disable: period select (1d=19, 7d=49, 30d=99 coins) -> pay screen ("Оплатить монетками"/"Назад") -> coins payment extends `offadd_until` from current expiry (stacks); insufficient balance shows topup screen with SBP/CryptoBot/xRocket/direct/Stars (same payment callbacks as premium).
2. Daily bonus: `daily_snapshots_worker` (00:05 UTC) grants +5 views_balance to every user with active `offadd_until` — the "+5 каждый день" promised in the offer text.
3. New TEXTS keys ru+en: offadd_text/pay_text/success/topup/d1/d7/d30; new EMOJI keys ad_off_title/ad_off_info/ad_off_bonus.

## Made Changes — ad-free grace views after paid hour (2026-11-30)
1. New column `ad_grace_until_views`: after `ad_free_until` (1h post ad-subscription) expires, user gets 3 more circle views ad-free before ads resume. Grace arms lazily on first ad-check after expiry (`is_ad_free`), resets on each new ad-subscription.

## Made Changes — dead sponsor links (not_counted) cleanup + flyer fix (2026-11-30)
1. `not_counted` links treated as dead across krug: excluded from `piarflow:check` all_links (via sponsor_statuses), skipped in `sponsor_verify_loop`, filtered out of sponsor tab buttons, ad-message buttons and `ad_sponsors:check` remaining list, penalty keyboard unsubscribed/new links.
2. `piarflow:check` now write-backs `sponsor_statuses` from API status_map (previously only the verify loop did) so dead links are marked immediately.
3. `unsub_left` drops links with `not_counted` status — dead link can't hold the penalty.
4. `sponsors_core/adapters/flyer.py`: `/check_task` sends `user_id`; `incomplete` no longer maps to `unsubscribed` (keeps being checked, doesn't block/penalize); `unavailable` -> `not_counted`.

## Made Changes — sponsor stats metrics fix (2026-11-29)
1. `sponsors_core/stats.py pool_metrics`: `subscribed`/`unique_users` now computed from `user_subscriptions` (status='subscribed') instead of `subscription_events` — events were incomplete, metrics showed 0. `unique_users` = COUNT(DISTINCT user_id) per source; total = distinct across all sources.
2. Admin "Спонсоры": restored "Уникальных юзеров" and "Вернулись" rows in all service tables + 🌐 section.
3. Removed duplicate "Штрафов" row (= "Отписалось") from 🌐 section and "Не засчитано" from PIARFLOW table (no equivalent metric in other services).
4. Added "Уникальных юзеров" row to the 🌐 Спонсоры block in the main stats screen (all 3 bots).
5. Sponsors panel merged back to a single message: table width 48→44, page buttons removed, all rows kept (~4100 chars est — borderline vs 4096 limit).

## Made Changes — TRAFFY sponsor service (2026-11-29)
1. New sponsor source `traffy` via `sponsors_core/adapters/traffy.py` (per-bot `TRAFFY_API_KEY_KRUG`, header `x-publisher-api-key`; issue=POST /publisher/tasks, check=POST /publisher/tasks/check batch by assignment_ids, stats=GET /stats + /balance — all in USD, per-bot).
2. Webhook `/sponsors/webhook/traffy?bot=krug` — per-bot secret `TRAFFY_WEBHOOK_SECRET_KRUG` in `X-Traffy-Webhook-Secret` header; only retention events (unsubscribed during payout hold), url resolved via `sponsors.ext_id=task_id`.
3. Admin "Спонсоры": TRAFFY table added; `k_sponsory_traffy` TEXTS key (ru+en), `k_b_p0_sponsory` +`{p9}`. USD→RUB via free CBR rate (cbr-xml-daily.ru, 1h cache, fallback `TRAFFY_USD_RUB_RATE`) — shown and summed in RUB totals like other services. Per-bot webhook secrets `TRAFFY_WEBHOOK_SECRET_{BOT}` set.

## Made Changes — TRAFSLY sponsor service (2026-11-29)
1. New sponsor source `trafsly` via `sponsors_core/adapters/trafsly.py` (per-bot `TRAFSLY_API_KEY_KRUG`, `Auth:` header; issue=POST /api/v1/get-sponsors, check=POST /api/v1/confirm-subscription — credits payment on subscribed=true, stats=GET /statistic?action=summary → all-time revenue RUB).
2. Webhook `/sponsors/webhook/trafsly` — HMAC-SHA256 (`X-Trafsly-Signature` over `ts.body`) + `Api-Key` header == `TRAFSLY_WEBHOOK_SECRET`; bot attribution via `bot_id` in `webhooks[0]` → `TRAFSLY_BOT_ID_KRUG`. Dedup by `webhook_id` (in-memory).
3. Admin "Спонсоры": TRAFSLY table added; `k_sponsory_trafsly` TEXTS key (ru+en), `k_b_p0_sponsory` format extended with `{p8}`; earned + available_to_withdraw included in totals.
4. Stats are account-level: per-bot earned/subs from `/statistic?action=allbots` matched by `bot_username`; balance via `/v1/balance` (account token `TRAFSLY_API_TOKEN`) → `available_to_withdraw`, same value shown in all 3 bots (like MGRAM/Flyer).
5. NOTE: `TRAFSLY_WEBHOOK_SECRET` must be set from @TrafslyBot → Кабинет → Вебхуки before webhooks work.

## Made Changes — BOTOHUB sponsor service (2026-11-28)
1. New sponsor source `botohub` via `sponsors_core/adapters/botohub.py` (per-bot `BOTOHUB_API_KEY_KRUG`, `Auth:` header, POST /get-tasks-extended with per-offer `completed` flags, 5-min binding).
2. Admin "Спонсоры": BOTOHUB table added; `k_sponsory_botohub` TEXTS key (ru+en). NOTE: no webhooks, no stats/balance/reward API → earned/available show 0; unsubscribes detected only via polling.

## Made Changes — Sponsor pool 60/40 split restored + limit raise (2026-11-28)
1. Fixed broken 60/40 sponsor split: `_get_piarflow_split` was dead code and `piarflow_sponsors_json` cache was never written. New `get_piarflow_split(user_id)` fetches pool of 10 via `get_sponsors_for_user(limit=10)`, shuffles, caches `{tab: 60%, ad: 40%}` in `users.piarflow_sponsors_json` + `piarflow_sponsors_ts` (TTL 24h, empty pool not cached). `get_piarflow_sponsors` → tab, `get_piarflow_ad_sponsors` → ad (used by daily-tasks sponsors tab and post-3-circles ad message). `piarflow:check` already reads the cached split — verification now covers both sets.
2. `sponsors_core/integration.py`: default sponsor limit raised 5 → 6 per issuance (affects miner/hearts/krug penalty keyboard).

## Made Changes — TGRASS sponsor service (2026-11-28)
1. New sponsor source `tgrass` via `sponsors_core/adapters/tgrass.py` (per-bot `TGRASS_API_KEY_KRUG`; `Auth:` header, POST /tasks + /check by offer_id).
2. Webhook endpoint `/sponsors/webhook/tgrass` protected by `?key=TGRASS_WEBHOOK_SECRET`, bot attribution via `?bot=krug`. Webhook URLs must be configured per-bot in @tgrassbot.
3. Admin "Спонсоры": TGRASS table added; earned_est + balance included in totals and admin_overview. `k_sponsory_tgrass` TEXTS key (ru+en).
4. All-time earned: Tgrass has no cumulative stats API — adapter accumulates daily `/statistics` into `sponsors.db.daily_stats` (60-day backfill, env `TGRASS_STATS_FROM`/`TGRASS_STATS_DAYS`); admin "Заработано" uses `total_earned` with earned_est fallback.
5. NOTE: krug TGRASS key needed approval in @tgrassbot (done — API returns 200 for all 3 bots).

## Made Changes — MGRAM sponsor service (2026-11-28)
1. New sponsor source `mgram` via `sponsors_core/adapters/mgram.py` (per-bot `MGRAM_API_KEY_KRUG`, webhook secret `MGRAM_WEBHOOK_SECRET_KRUG`; webhook `/sponsors/webhook/mgram`, HMAC-SHA256 signature).
2. Admin "Спонсоры" screen: added MGRAM table (same 9-row format as PIARFLOW/FLYER); MGRAM earnings/balance from API included in 🌐 Спонсоры totals and admin_overview. `k_sponsory_mgram` TEXTS key added (ru+en).
3. NOTE: MGRAM `/balance` is account-level — same value shown in all 3 bots.

## Made Changes (krug.py) — EN template spacing + runtime crash fixes (2026-11-28)
1. Fixed EN TEXTS templates: colon spacing (`Coins: 0 🪙`, `Premium: No`, `Circles viewed: 3`), glued words (`with{p0}coins` → `with {p0} coins`, `{p}times` → `{p} times`), value+emoji spacing in balance blocks.
2. `check_task_progress`: `lang` now fetched via `user_id` param — was crashing with `AttributeError: 'NoneType'` when called without `callback_query` (e.g. from `track_circle_view`).
3. `perform_profile_purchase`/`perform_dm_purchase`: `lang` fetched via `buyer_id` — `callback_query` is optional and one caller passes None.
4. `buy_amount_callback`: fixed pre-existing `NameError: label` — text now uses `k_popolnenie_balansa_na` + `choose_payment_method`.

## Made Changes (krug.py) — Full i18n pass + sponsor texts + lang ordering fixes (2026-11-28)
1. Replaced ~900 hardcoded Russian literals with `TEXTS[lang]` keys across user-facing flows (profiles, purchases, payments, history, admin).
2. Added ru+en TEXTS keys for transaction history (title, filters, pagination, type labels `tt_*`, description translation `tx_desc`), payment success (`k_payment_ok`), penalty keyboard (`k_click`), task toasts, sponsor own-command strings.
3. `PREMIUM_TIERS["perks"]` now stores i18n keys; `render_perks(tier, lang)` resolves them (`perk_view_all`, `perk_daily_views` with `{n}`, `perk_forward`, `perk_download`).
4. Daily task names: added `task_{id}` TEXTS keys for all 24 default tasks; `task_name(task_id, lang, fallback)` translates at render time (DB seeds stay Russian, custom admin tasks fall back to DB text). Deleted dead `DAILY_TASK_POOLS` constant.
5. Fixed `UnboundLocalError`/`NameError` class of bugs: `lang` was used before assignment in ~60 functions (admin callbacks, `feed_type_callback`, `pay_stars_callback`, `get_daily_tasks_status` etc.) — inserted `lang = (await get_user_prefs(...))['language']` at function top via AST audit. `payments_worker` verified safe (lang defined per-branch).
6. `notify_author_purchase` now uses `k_b_kto_to` template + author lang; `build_penalty_keyboard` translates "Кликни"/"Проверить".
7. Sponsor texts: `sponsors_subscribe_text`/`ad_warning_text` now show total formula `({count} × {per} = {total} {circle})`; fixed `ad_warning_text` which showed total views mislabeled as per-sponsor. `sub_only_text` no longer shows "+0 просмотров" for own-sponsor gate — shows remaining subscribe count instead.
8. `piarflow:check` / `ad_sponsors:check`: added status logging (`statuses={...}`) and guard — empty API status map no longer grants views.
9. `show_transaction_history`: `tx_type` codes and Russian DB descriptions are translated at render (`tx_type_label`, `tx_desc`).

## Made Changes (krug.py) — PIARFLOW Penalty Metrics in Admin Panel (2026-11-26)
1. Added `get_penalty_metrics(bot_name)` in `sponsors_core/db.py` — calculates PIARFLOW unsubscribed/returned totals from `subscription_events`.
2. Updated `admin_sponsors_callback` in krug.py, miner.py, hearts.py: added "⚠️ PIARFLOW Штрафы / Отписки / Возвраты" section with:
   - Отписалось (total PIARFLOW unsubscribes via webhook)
   - Вернулись (resubscribes after unsubscribe, same sponsor/user)
   - Активных штрафов (users with `sponsor_penalty_notified=1` in local DB)
3. Metrics sourced from shared `sponsors.db` (webhook events) + local bot DB (active penalties).

## Made Changes (krug.py) — PiarFlow Unsubscribe Webhook Integration (2026-11-26)
1. Added `sponsor_penalty_loop()` function: periodic task (180s interval) that updates penalty messages for users with `sponsor_penalty_notified=1`.
2. Registered `sponsor_penalty_loop()` in `on_startup()` alongside other background workers.
3. Penalty system integration: `apply_penalty_immediate(user_id)` in sponsors_core/db.py is called by PiarFlow unsubscribe webhook (already implemented).

## Made Changes (krug.py) — Finance + PIARFLOW parsing (2026-11-26)
1. admin_finance: expenses = payouts (`author_withdraw`) only; author accruals removed from expenses; profit = topups + PIARFLOW − payouts.
2. Fixed PIARFLOW earnings always zero: Factory API response is nested and was read from the wrong level. Now per-bot `earned` via `piarflow_metrics` (unwrapped in `sponsors_core/integration.py`).
3. Fixed PIARFLOW earnings display: removed `int()` casting that was truncating decimal values. Now shows full precision with `:,.2f` format (e.g., 1793.53 instead of 1793.00).

## Made Changes (krug.py) — Admin Panel Fixes (2026-11-25)
1. Fixed SQL syntax error in admin_overview_callback: removed extra closing parenthesis from query.
2. Fixed admin panel: added "Пользователи" button back with callback to admin_check_user.
3. Admin menu structure cleaned up (removed duplicate buttons).
4. Fixed OWN subscription tracking: added recording of `action='subscribed'` events.
5. Fixed OWN metric naming: renamed `own_subs_completed` to `own_total`.
6. Fixed OWN task queries: changed `action='completed'` to `action IN ('subscribed', 'issued')`.
7. Added "🤝 Спонсоры" button to main admin menu.
8. Added `render_subscription_stats` function for consistent formatting.
9. Updated `admin_sponsors_callback` to use detailed format with PIARFLOW/OWN blocks.
10. Updated `admin_overview` to include detailed subscription stats.
11. Unified admin menu structure across all 3 bots.
12. Unified admin menu layout to match spec.
13. Simplified sponsor stats to 3-row format per section.
14. Fixed PIARFLOW stats audit: removed duplicate "Уникальных юзеров".
15. Added PIARFLOW earnings to profit calculation.
16. Updated PIARFLOW section labels: "Продано подписок", "Засчитано", "Выдано спонсоров", "Заработано", "Доступно к выводу".
17. Fixed profit formatting: added int() conversion for clean integer display.
18. Fixed NameError in admin_sponsors_callback: added local fmt_section/fmt_row/fmt_header helpers.
19. Fixed profit calculation: now only subtracts withdrawals (not author_earned_rub_all).
20. Unified PIARFLOW section between admin_overview and admin_sponsors (same labels and 24h metric).
21. Fixed 11 functions using TEXTS[lang] without defining lang: submit_circle_callback, like_circle, dislike_circle, send_circle, buy_profile_for_author_callback, buy_profile_from_circle_callback, buy_dm_from_circle_callback, write_author_callback, feed_write_author_callback, open_purchase_circles, process_stars_premium_amount. Added `lang = (await get_user_prefs(uid))['language']` per project convention.
22. Fixed 66 missing ru TEXTS keys (like_added_alert, dislike_added_alert, circle_not_found_alert, etc.) — they existed only in en, causing KeyError for ru users. Added Russian translations for all.
23. Added _LangDict fallback wrapper for TEXTS: missing key falls back to en translation then to the key itself — TEXTS[lang]["key"] can no longer raise KeyError.

## Made Changes (krug.py) — Admin Panel All Icons Removed (2026-11-23)
1. **admin_checks_list_show** — Removed ❌ status (only shows active checks), link inside `<pre>` block with real code
2. **All admin buttons** — Removed all `icon_custom_emoji_id` parameters from InlineKeyboardButton in admin panel
3. **Statistics columns** — Changed format to: code | amount+emoji | used/max | created_at

## Made Changes (krug.py) — Admin Panel Complete Redesign (2026-11-22)
1. **New structure** — Reorganized into 6 logical sections: Overview, Users, Content, Finance, Referrals, Moderation
2. **Overview (admin_overview)** — Dashboard with key metrics: users (total, active, premium, authors), circles (active, pending, avg rating), finance (today: revenue, expenses, profit), tasks (special reward, completed), referrals (invited, completed)
3. **Content (admin_content)** — Circles and authors combined: circles by status, 24h uploads/views, total likes/dislikes, authors (total, pending, rejected), top authors by earnings
4. **Finance (admin_finance)** — Revenue from topups only (no premium since bought with coins), expenses (author earnings in coins with rubles, withdrawals), profit (total and today)
5. **Referrals (admin_refs)** — Simplified: invited, completed condition, users with refs, earned, top referrers by earnings
6. **Moderation (admin_moderation)** — Sub-menu for rarely used tools: Check User, Ban/Unban, Broadcast, Checks, User Transactions
7. **Users (admin_stat_users)** — Demographics: total, active, premium, authors, languages, feeds, premium tiers
8. **Streamlined menu** — 6 main sections instead of 14+, grouped by business process, with Moderation submenu for tools
9. **Clean visual hierarchy** — Tree structure (├ └) for grouped stats, minimal information density

## Made Changes (krug.py) — Ad Message System & Charge View Fee Logic (2026-11-21)
1. **Ad message after every 3 circle views** — Added `show_ad_message()` displaying reserved sponsors (40% from PiarFlow), "Кликни" buttons (2/row), "Проверить" button, and /offadd premium link
2. **PiarFlow sponsor split** — `get_piarflow_sponsors()` returns 60% for daily tasks tab, `get_piarflow_ad_sponsors()` returns 40% for ad messages
3. **Ad sponsors storage** — Added `ad_sponsors_json` column to users table for storing reserved sponsors per user
4. **Ad check callback** — `ad_sponsors_check_callback()` verifies subscriptions via PiarFlow API, grants +2 views per sponsor, marks completed in `subscription_stats`, clears ad_sponsors, shows next circle
5. **Modified `charge_view_fee`** — Added `show_alert` parameter. When balance insufficient (views + coins < VIEW_FEE), shows ad message if ad sponsors available instead of alert. Alert only when completely empty AND no ad sponsors
6. **Applied to all circle viewing flows** — Regular circles (next_circle_callback, send_random_circle), PRO circles (send_circle), and pro_circles pagination
6. **Subscription stats tracking** — Tracks subscribed, not_counted, completed, unsubscribed_free, returned actions for PiarFlow sponsors

## Made Changes (krug.py) — Daily Tasks Emoji Refactor & EMOJI Dict Migration (2026-11-21)
1. **Moved all daily_tasks emojis to EMOJI dictionary** — Added `tasks_title` (6007983438294949171), `tasks_refresh` (5228788444230071758), `tasks_unchecked` (5260342697075416641), `tasks_checked` (5260416304224936047), `tasks_footer` (6037175527846975726), `tab_tasks` (5938492039971737551), `tab_sponsors` (6041919344995209164), and `withdraw` (6032644646587338669) entries to the central EMOJI dict.
2. **Replaced all hardcoded emoji IDs in daily_tasks code** — Updated `get_daily_tasks_status()`, `show_daily_tasks_main()`, `show_daily_tasks_sponsors()`, and `piarflow_check_callback()` to use `EMOJI['key']` and `emoji_id('key')` instead of inline `<tg-emoji emoji-id="...">` strings.
3. **Updated subscription gate and invite buttons** — Replaced `EMOJI['sub_click'].split('"')[1]` pattern with `emoji_id('sub_click')` in `show_subscribe_prompt()` and `invite_friend` callback.
4. **Updated author profile withdraw buttons** — Changed to use `emoji_id('withdraw')` and `emoji_id('back')` for consistency.
5. **Updated back_to_main_callback and check_subscription_callback** — Daily tasks tab now uses `emoji_id('tab_tasks')`.

## Made Changes (krug.py) — Daily Tasks Text Formatting (2026-11-21)
1. **Full bold text for daily_tasks screen** — All text in `get_daily_tasks_status()` now wrapped in `<b>` tags: title, task lines, footer.
2. **Refresh line wrapped in italic** — The "Новые задания через Xч Yм" line in `<blockquote>` now uses `<blockquote><i>...</i></blockquote>`.
3. **Added circle emoji after reward** — Each task line now shows `{EMOJI['circle']}` after the reward value.
4. **Sponsors tab fully bold** — All three text lines in `show_daily_tasks_sponsors()` and `piarflow_check_callback()` (remaining sponsors screen) now wrapped in `<b>`.

## Made Changes (krug.py) — Daily Tasks Complete Redesign (2026-11-21)
1. **New task pool structure** — 4 categories: donation (1 task), hard (1 task), medium (1 task), easy (2 tasks) = 5 tasks total. No duplicate types across selected tasks.
2. **Donation tasks** — buy_profile, buy_dm, topup (50+ coins), buy_2_profiles — brings revenue
3. **Hard tasks** — view_30, view_25, upload_2, ref_3, like_20 — high effort, high reward
4. **Medium tasks** — view_15, view_10, ref_1, ref_2, sponsor_5, like_10, buy_profile_1 — medium effort
5. **Easy tasks** — view_5, view_3, like_3, like_2, sponsor_3, sponsor_2 — low effort, quick completion
6. **Reward scaling** — Rewards proportional to effort (~1/2 to 1/3 of target for view tasks)
7. **Smart selection logic** (`_select_daily_tasks`) — Enforces 1 per category, no duplicate types, fallback handling
8. **Smart progress calculation** — Weighted by task `weight` field, not simple count. Hard task (30 views) = ~25% progress, not 20%
9. **Custom progress bar** — Adapted from league system with 7 custom emoji IDs (START, MID_EMPTY, MID_HALF, MID_FULL, END_EMPTY, END_HALF, END_FULL)
10. **Special reward for completing all 5** — 10-30 coins based on total pool weight (linear interpolation: min weight ~20 → 10 coins, max weight ~100 → 30 coins)
11. **New task types with progress tracking** — buy_dm, topup, upload_circles, invite_refs (completed_count), subscribe_sponsors
12. **Updated display format** — Shows special reward, progress bar, condition text, and smart percentage
13. **Integration points** — check_task_progress called on: profile purchase, DM purchase, topup, circle approval, like, view (existing)
14. **Auto-grant special reward** — When all 5 tasks completed, coins_balance credited automatically

## Made Changes (krug.py) — Profile Edit Fixes & Column Index Fixes (2026-11-21)
1. **Fixed column index mapping in `get_user_profile`** — SELECT query was missing `user_id` and `pending_referrer`, causing all subsequent column indices to be off by 2. Fixed mapping for: `profile_edit_status` (was 36, now 38), `lang_msg_id` (was 37, now 39), `show_details` (was 38, now 40), `author_balance` (was 39, now now 40).
2. **Added migrations for missing columns** — Added `pending_referrer`, `first_name`, `username`, `channel_subscribed` columns via ALTER TABLE if they don't exist.
3. **Fixed duplicate code in `save_profile_edit`** — Removed unreachable duplicate code block (lines 4290-4298) that appeared after the function's return statement.
4. **Fixed duplicate code in `toggle_author_profile_details`** — Removed duplicate function header and docstring that appeared mid-function.
5. **Fixed `process_edit_author_photo`** — Replaced broken inline code with proper message editing using `bot.edit_message_caption` for photo->photo transitions, with fallback to delete+send. Now correctly displays updated profile after photo change.
6. **Fixed `process_edit_author_desc`** — Replaced broken `callback_query` reference (wrong variable) with proper message editing using `bot.edit_message_caption`/`bot.edit_message_text` via `desc_prompt_msg_id` from state. Now correctly displays updated profile after description change.
7. **Fixed `toggle_author_profile_details` callback answer** — Button now properly acknowledges the callback.
8. **Fixed `show_author_profile_screen` undefined variable** — Line 5524 used undefined `desc` variable. Added `display_desc` variable and fixed profile description display in pending/under-review state.

## Made Changes (krug.py) — Balance Display Fixes & Admin Moderation Fix (2026-11-20)
1. **Balance display wrapped in `<blockquote>` everywhere** — All user-facing balance displays (main menu, profile, shop, premium tiers, admin check) now consistently use `<blockquote>` for visual separation.
2. **Fixed duplicate `invite_friend` handler** — Removed duplicate `elif` branch in `button_callback` that caused dead code.
3. **Fixed author application submission** — Added error handling and validation in `submit_author_application`:
   - Empty `profile_photo` now defaults to empty string (avoids NOT NULL constraint violation)
   - Database errors are caught and logged
   - Admin is notified of submission errors
   - User gets feedback on failures
4. **Admin profile moderation improved** — The `notify_admin_new_author_application` function now properly sends applications with photo/caption to admin for approval/rejection.

## Made Changes (krug.py) — Checks (Чеки) System & Admin Menu Updates (2026-11-19)
1. **Checks (чеки) system** — replaced promo codes with 24h expiring check links:
   - New `checks` table: code (unique), amount (coins), max_uses, used_count, expires_at (24h), created_by
   - New `check_activations` table: tracks which users activated which checks (unique per user/check)
   - Admin `/create_check` command with FSM: asks amount → max_uses → creates check
   - Check activation via deep link: `https://t.me/BOT_USERNAME?start=check_{code}`
   - Activation: grants coins, auto-deletes success message after 2s, deletes user's /start message
   - Admin `/list_checks` command to view all checks
   - Admin menu: "🎁 Чеки" (create) and "📦 Чек-ссылки" (list) buttons

2. **Main menu: "PRO кружки" → "Задания" button**:
   - Replaced `btn_pro` with `btn_daily_tasks` in all main menu displays
   - TEXTS: ru="📋 Задания", en="Tasks"
   - Callback: `daily_tasks` (existing handler)

3. **Admin stats menu updated with inline keyboard**:
   - Added "🎁 Чеки" and "📦 Чек-ссылки" buttons to admin menu
   - `admin_checks` callback: starts FSM for creating check
   - `admin_checks_list` callback: shows paginated list of all checks
   - Updated both `/stats` command and `admin_stats_menu` callback

4. **Admin menu: delete admin message on input, edit menu message**:
   - All admin FSM handlers (`broadcast`, `ban_user`, `check_user`, `user_transactions`) now delete the admin prompt message after receiving input
   - Responses sent as new messages (not editing the prompt)

## Made Changes (krug.py) — Deposit Currency Unification (2026-11-18)
1. **CryptoBot**: now uses USD fiat instead of RUB. RUB amount (coins * 2) converted to USD via live USDT/RUB rate from CryptoBot API.
2. **xRocket**: uses USDT ≈ USD 1:1 (no change in formula, just clarifies USDT=USD equivalence).
3. User pays in USD/USDT equivalent of the RUB amount. Amount shown in coins, invoice created in USD/USDT.
4. Consistent with cas.py and cas_host.py deposit logic.

## Made Changes (krug.py) — Direct Transfer Button (2026-11-18)
1. Added "Прямой перевод по адресу" button (icon 5312014881677934423, success style) to provider selection keyboards in `buy_amount_callback` and `prem_pay_callback` — placed after xRocket, before Stars.
2. Added handler `pay_direct` / `pay_direct_{amount}` showing "Временно недоступно" alert.
3. Also added to `show_amount_selection` as alternative payment method for selected provider.

## Made Changes (krug.py) — Fixes (2026-11-18)
1. Fixed KeyError 'coin_rub' in `build_author_profile_text` — replaced with existing `EMOJI['coin']`.
2. Added SBP amount callback handler (`pay_sbp_{amount}`) with "Временно недоступно" alert.

## Made Changes (krug.py) — Phase 1: Three Balances (2026-11-18)
1. **Three-balance architecture**: `coins_balance` (покупной, для профилей/личек/премиума), `views_balance` (просмотры, дефолт 3, за рефы/задания/спонсоры), `author_balance` (авторский, 50% от покупок, вывод в рублях).
2. **Миграция БД**: `balance` → `coins_balance` (DEFAULT 0), добавлен `views_balance` (DEFAULT 3), `withdraw_balance` → `author_balance`.
3. **Просмотр кружка**: сначала `views_balance`, затем fallback на `coins_balance`. Алерт: "Пополните баланс, приглашайте рефералов или выполняйте задания".
4. **Рефы**: +3 `views_balance` при 10 просмотрах реферала (было 5 монет за 5 просмотров).
5. **Профиль автора**: `author_balance` вместо `withdraw_balance`, убрано "просмотрено кружков".
6. **Меню/профиль/магазин**: показ "Монеты: X | Просмотры: Y" вместо единого баланса.
7. **Миграция включена**: авто-конвертация старых колонок при старте.

## Made Changes (krug.py) — Phase 3: Admin /stats Menu (2026-11-18)
1. **Unified admin menu** via `/stats` command with inline keyboard.
2. **Sections**: 📊 Статистика бота, 👥 Пользователи, 💰 Транзакции, 📢 Рассылка, 🔨 Бан/Разбан, ⚖️ Балансы, 🔍 Проверить юзера, 📋 Транзакции юзера.
3. **Callbacks** for each section with back navigation (`admin_stats_menu`).
4. **Implemented handlers**: 
   - `admin_stat_bot` — bot statistics (users, premium, authors, circles, topups)
   - `admin_stat_users` — user stats (languages, premium tiers, feeds, author applications)
   - `admin_stat_tx` — transaction statistics by type
   - `admin_broadcast` — broadcast with FSM (text/media, sends to all users)
   - `admin_ban` — ban/unban user by ID with FSM
   - `admin_balances` — top 50 balances (coins, views, author balance)
   - `admin_check_user` — detailed user check with FSM (reuses `/check` logic)
   - `admin_user_tx` — user transaction history with FSM
   - `admin_stats_menu` — back to main menu navigation
5. Added `AdminStates` FSM class for broadcast, ban, check user, user transactions states.

## Made Changes (krug.py) — Phase 3: Author Withdrawal System (2026-11-18)
1. **Author withdrawal flow** — minimum 300₽, options: "Withdraw all" / "Partial withdrawal"
2. **Full withdrawal** — zeros author_balance, creates `author_withdraw` transaction
3. **Partial withdrawal** — FSM state `waiting_for_amount`, asks for amount in rubles
4. **Transaction logging** — creates `author_withdraw` transaction record
5. **Admin notification** — pending implementation for admin approval of withdrawals

## Made Changes (krug.py) — Phase 2: Daily Tasks System (2026-11-18)
1. **Daily tasks table** with JSON storage, 5 tasks/day (2 easy, 2 medium, 1 hard).
2. **Task types**: view_circles, like_circles, share_ref, buy_profile, ref_complete, view_30, buy_3_profiles, ref_3.
3. **Rewards** in `views_balance` (3-50 views).
4. **Integrated** with `like_circle` callback, `perform_profile_purchase`, `perform_dm_purchase`.
5. **UI**: "📋 Задания" button in profile, shows tasks with status and rewards.

## v2.1.0 — Local Video Storage & Restore System (2026-11-17)

### New Features
1. **Local video storage system**:
   - Videos saved locally to `C:/python/MilkGram/PROJECTS/krug/videos/{user_id}/{uuid}.mp4`
   - New `circles` table with UUID primary key, author_id, filename, cached_file_id, likes, dislikes, views, status
   - Migration from old `author_circles` table to new `circles` table
   - Indexes on author_id and status for performance

2. **Video upload with local storage** (`handle_author_circle`):
   - Downloads video from Telegram using file_id
   - Saves locally to author folder with UUID filename
   - Creates draft record in `circles` table (status=2)
   - Shows moderation buttons (submit/cancel)

3. **Video serving with file_id fallback** (`send_circle_video`):
   - Tries cached file_id first for fast serving
   - Falls back to local file via `FSInputFile` if file_id fails/expires
   - Used in `send_random_circle`, `next_circle_callback`, `send_circle_by_id`

4. **Admin `/restore_all` command**:
   - Finds circles with missing/empty `cached_file_id`
   - Re-uploads from local files to get new file_ids
   - Updates `cached_file_id` in database
   - Progress updates every 10 circles
   - Preserves likes/dislikes (stored in circles table, not dependent on file_id)

### Technical
- Added `VIDEO_DIR` constant and helper functions: `save_circle_video()`, `get_circle_video_path()`, `send_circle_video()`
- Added `FSInputFile` import for local file serving
- Circle IDs are UUIDs, filenames are hex strings
- Status codes: 0=rejected, 1=active, 2=pending (draft), 3=draft

## v2.0.0 — Author Profile System (2026-11-08)

### New Features
1. **Multi-step author profile creation via FSM**:
   - Photo → Description → Gender → Circle Price → DM Price → Confirmation → Admin moderation
   - All texts in bold (`<b>`), premium emojis on buttons
   - Clean copy-to-clipboard for referral links

2. **Admin moderation system**:
   - Profile applications: Approve/Reject/Revise buttons
   - Admin sees: photo, description, gender, prices, user stats (balance, name, username)
   - On approve: user notified "Ваша анкета одобрена! Запишите свои первые кружки и ждите покупок"

3. **Circle approval system**:
   - Author circles sent to admin for approval
   - Approve/Reject buttons
   - Approved circles stored in `author_circles` table with file_id, likes, dislikes, views, status
   - Author stats updated: total_circles, total_likes, total_dislikes

4. **Like/Dislike system**:
   - Per-circle like/dislike buttons
   - Counters stored in `circle_likes` table
   - Aggregated in author profile (total_likes, total_dislikes)

5. **Referral system overhaul**:
   - Referral only counts after: language selection + channel subscription + 5 circle views
   - `invited_count` (joined via link), `completed_count` (completed 5 circles), `ref_earned` (5 coins per completed)
   - Referral notifications with toggle (enable/disable)

6. **Language selection (RU/EN) at first start**: Persisted in DB
7. **Mandatory channel subscription check**: Before using bot features

### Bug Fixes
- **Profile display format**: Compact format implemented in `show_author_profile_screen` and `show_author_profile_message`, matching pending/approved states
- **Button callbacks**: Fixed price editing callbacks (30/50 ✦)
- **Message editing errors**: Fixed text/photo message transitions with `safe_edit_message` helper
- **User messages**: User messages deleted during profile setup flow
- **Admin notifications**: Fixed for new author applications
- **Referral system**: Fixed text with custom emoji IDs from EMOJI dict

### Technical
- FSM states: `waiting_photo`, `waiting_description`, `waiting_gender`, `waiting_circle_price`, `waiting_dm_price`, `waiting_confirmation`, `editing_photo`, `editing_description`, `editing_circle_price`, `editing_dm_price`
- Premium emojis via `icon_custom_emoji_id` on all buttons
- All user-facing text in `<b>` tags
- Referral link format: `https://t.me/testshrxbot?start={user_id}` (clean copy), full share URL for "Call Friend" button
- Compact profile format with gender emoji, description, rating, circles count, price, DM price, purchases

## v1.0.0 — Initial Release (2026-11-07)

### Core Features
- Circle feed with configurable filters (female/male/any)
- User profiles with balance, premium status, view stats
- Bilingual support: Russian (default) and English

## v1.0.0 — Initial Release (2026-11-07)

### Core Features
- Circle feed with configurable filters (female/male/any)
- User profiles with balance, premium status, view stats
- Bilingual support: Russian (default) and English
- Coin system: 1 coin = 2₽, default balance 5 coins

### Monetization
- Circle viewing: 2 coins per circle
- PRO circles: 10 coins (coins only)
- Creator earnings: 50% of purchase price
- Referral system: 5 coins per invited friend
- Withdrawal: from 1000 coins, 2 coins = 1₽, admin manual

### Premium Subscriptions
- Lite: 80 coins/day — 100 free views/day
- Premium: 100 coins/day — 250 free views + forward
- MAX: 150 coins/day — 500 free views + forward + download + upload limit 50/day

### Shop
- Coin packs: 25, 50, 100, 250, 500, 1000 coins
- Premium tab with 3 tiers
- Tab switching with `style="primary"` highlighting

### Localization
- Full Russian/English support
- Language stored per-user in DB
- Language toggle in "More" menu with flag emoji (🇷🇺/🇬🇧)
- All user-facing text via `TEXTS[lang][key]` dictionary

### Feed System
- 3 feed types: `girl` (default), `boy`, `any`
- Feed settings via icon buttons with premium emojis
- Feed type shown in main menu
- Stored per-user in DB

### Notifications
- Referral invitation notifications toggle
- Dynamic premium emoji via `icon_custom_emoji_id` (on/off)
- Toast notifications on toggle

### Rules & FAQ
- Rules with clickable links (User Agreement, Privacy Policy)
- FAQ with bold questions, blockquote answers
- Navigation: Rules ↔ FAQ via buttons

### UI/UX
- All user text in `<b>` (bold)
- Premium emojis via `icon_custom_emoji_id` on all buttons
- Active tabs highlighted with `style="primary"`
- Support button: URL `tg://user?id=ADMIN_ID`
- Language button: flag emoji (🇷🇺/🇬🇧)
- Notifications button: dynamic emoji via `icon_custom_emoji_id`
- Feed type buttons: icon emojis
- FAQ: bold questions, blockquote answers
- Only `edit_text` used, never delete+resend
- `disable_web_page_preview=True` for all links

### Technical
- aiogram 3.x, Python 3.13
- SQLite via aiosqlite (`data/krug_users.db`)
- Proxy: socks5://127.0.0.1:10808 (AiohttpSession)
- Database schema with: balance, premium_until, viewed_circles, viewed_authors, language, notifications, feed_type
- Default balance: 5 coins
- Default language: ru
- Default notifications: enabled
- Default feed_type: girl

### Fixed Issues
- "message is not modified" error on language/notification toggles
- Toast notifications on language/notification changes
- Support button uses URL type, not callback
- Clickable links in rules (User Agreement, Privacy Policy)
- FAQ answers in blockquote, questions bold
- Support button uses URL type (`tg://user?id=ADMIN_ID`)
- FAQ navigation: Rules → FAQ → Rules → More
## Made Changes (krug.py) — Author Price Edit Fixes
1. Fixed set_circle_price_30/50 buttons not responding: callback data was missing from the button_callback F.data.in_ filter, so the handler never fired.
2. Manual circle/DM price input no longer sends a new message: the price prompt message is edited into the author profile in place (photo preserved via edit_caption fallback), no Save/Cancel buttons added.
3. Added edit_author_profile_by_id / edit_price_error_by_id helpers to edit existing messages by id for both photo and text messages.
4. show_author_profile_screen got show_save param: after price changes (30/50 quick buttons, DM price buttons, DM stop sell) the profile is shown without Save/Cancel buttons.

## Made Changes (krug.py) — Author Setup Flow Repair
1. Fixed Step 4 of author setup (process_author_circle_price): after choosing circle price 30/50 it wrongly showed the default author_profile_text screen with Профиль/Личка buttons instead of the DM sell prompt, and never set waiting_dm_price state. Restored correct flow: price saved -> "Продавать личку?" screen (sell_dm_yes/sell_dm_no) -> DM price -> application submitted.

## Made Changes (krug.py) — Setup Price Input Cleanup
1. Manual circle/DM price input during author setup now deletes the user's message immediately (both valid and invalid input), instead of only on valid input.

## Made Changes (krug.py) — DM Price Submit Cleanup
1. Manual DM price input in author setup now deletes the price prompt message before submitting, so only the "Анкета отправлена на проверку" message remains (button path already edits in place).

## Made Changes (krug.py) — Fix get_user_profile column indices
1. Fixed off-by-one index mapping in get_user_profile: pending_profile_photo/desc/gender and profile_edit_status/ lang_msg_id were reading wrong columns (indices shifted by 2). This caused profile_edit_status to read pending_profile_gender value instead of its own, breaking the approved author profile display logic.

## Made Changes (krug.py) — Author Profile Edit Logic Fix
1. Fixed `back_to_author_profile` error: was deleting message then trying to edit it. Now just clears state and calls show_author_profile_screen directly.
2. `profile_edit_status = 1` is now set ONLY on "Сохранить" button (admin submission), not on starting photo/desc edit. This allows editing both photo and description before saving.
3. Save/Cancel buttons and "После сохранения отправится заявка админу..." text now show ONLY when there are unsaved photo/desc changes (pending fields not empty), not when editing price.
4. Updated `show_author_profile_message` and `edit_author_profile_by_id` with same logic.
5. `cancel_profile_edit` clears pending fields and status back to 0.

## Made Changes (krug.py) — Fix Photo/Desc Edit Sync and Spam
1. `show_author_profile_with_edit_buttons` now reads pending photo/desc from DB (not stale state params), so changing photo then description works correctly — both show updated.
2. Function now uses `safe_edit_message` / `edit_message_caption` instead of delete+send_photo, eliminating chat spam.
3. Callers in `process_edit_author_photo` and `process_edit_author_desc` updated to call without `new_photo`/`new_desc` params.

## Made Changes (krug.py) — Fix Prompt Message Edit/Delete on Photo/Desc Input
1. `process_edit_author_photo` and `process_edit_author_desc` now use `photo_prompt_msg_id` / `desc_prompt_msg_id` (saved when showing prompt) to edit the correct message — the one asking for photo/description — instead of the user's input message.
2. This eliminates the "spam" where the prompt message remained and a new profile message was sent on top.

## Made Changes (krug.py) — Fix Photo Prompt Replacing Photo Message
1. `edit_author_photo` and `edit_author_desc` now detect if current message has photo (`callback_query.message.photo`). If yes: delete the photo message and send new text prompt (so old photo doesn't remain). If no photo: use `safe_edit_message` as before.
2. This prevents the "ghost photo" issue where the profile photo stayed when showing "send photo/description" prompt.

## Made Changes (krug.py) — Fix back_to_author_profile and Media Switching Spam
1. Added `back_to_author_profile` handler in `button_callback` (was falling through to "Function in development").
2. Rewrote `safe_edit_message` to properly handle all 4 media transitions:
   - Photo → Photo: `edit_message_media` (changes actual photo)
   - Photo → Text: delete + send text
   - Text → Photo: delete + send photo
   - Text → Text: `edit_text`
3. Updated all `safe_edit_message` calls in profile screens to pass `photo=display_photo` (for profile with photo) or `photo=None` (for text prompts).
4. This eliminates spam where old messages weren't deleted when switching between text prompts and photo profiles.

## Made Changes (krug.py) — Fix "no caption in message to edit" Error
1. Removed the problematic `edit_message_caption` / `edit_message_text` pre-clearing calls in `process_edit_author_photo` and `process_edit_author_desc`. These were failing when the prompt message was a text message (no caption) or photo message (no text).
2. Now the fake callback is passed directly to `show_author_profile_with_edit_buttons`, which uses the new `safe_edit_message` that correctly handles all media transitions (photo↔text).

## Made Changes (krug.py) — Fix Ghost Prompt Message on Photo/Desc Edit
1. Replaced `FakeCallback` approach in `process_edit_author_photo` and `process_edit_author_desc` with direct bot API calls (`edit_message_media` / `edit_message_text` + fallback delete+send).
2. This ensures the prompt message ("Пришли фото для анкеты...") is actually edited into the profile with new photo/desc, instead of staying as garbage.
3. Added `InputMediaPhoto` to imports.

## Made Changes (krug.py) — Fix lang undefined, Persistent Pending Data Display
1. Fixed `lang` undefined in `process_edit_author_photo` and `process_edit_author_desc`: added `prefs = await get_user_prefs(user_id); lang = prefs['language']` before building keyboard with `TEXTS[lang]["btn_back"]`.
2. `show_author_profile_screen`, `show_author_profile_message`, `edit_author_profile_by_id` now use `pending_profile_photo` when `has_unsaved_changes` is true, so unsaved photo/description persists when re-entering author profile.
3. All three functions pass correct photo to edit methods (`edit_message_media` / `edit_message_caption` / `edit_message_text`).

## Made Changes (krug.py) — Multiple Fixes
1. **cancel_profile_edit**: now edits current message via `edit_author_profile_by_id` (shows reverted profile with saved photo/desc) instead of calling `show_author_profile_screen`.
2. **save_profile_edit**: "✅ Анкета отправлена на проверку" now has "Меню" button (back_to_main, icon 5258236805890710909) instead of "Закрыть".
3. **Profile edit approved notification** ("✅ Ваши изменения профиля одобрены!"): added "Закрыть" button (close_message) that deletes the message.
4. **back_to_author_profile**: now returns to regular profile (profile_callback screen) instead of author profile screen.
5. Manual circle/DM price input (`process_edit_circle_price_text`, `process_edit_dm_price_text`) should now properly edit message via `edit_author_profile_by_id` (fixed earlier to use pending photo).

## Made Changes (krug.py) — Fix Navigation Callbacks and Manual Price Edit
1. **back_to_author_profile** — «Назад» в профиле автора → показывает обычный профиль (profile_callback).
2. **back_to_author_profile_from_edit** (NEW) — «Закрыть» в экранах редактирования (фото, описание, цены) → показывает профиль автора (show_author_profile_screen).
3. Updated all edit screens (photo, description, circle price, DM price) to use `back_to_author_profile_from_edit`.
4. Manual circle/DM price edit handlers now save returned message ID from `safe_edit_message` into `editing_message_id` state, so `process_edit_circle_price_text` / `process_edit_dm_price_text` correctly edit that message via `edit_author_profile_by_id`.

## Made Changes (krug.py) — Complete Author Profile System Refactor
1. **Unified author profile display** — created `get_author_profile_data()`, `build_author_profile_kb()`, `build_author_profile_text()`, `show_author_profile_unified()` to centralize all profile display logic with correct pending changes handling.
2. **Fixed back button** — `author_profile` callback now uses `back_to_author_profile` → shows regular profile. `back_to_author_profile_from_edit` (NEW) for edit screens → shows author profile.
3. **Persistent pending changes** — all display functions now use `pending_profile_photo/desc` when `has_unsaved_changes=True`. Changes persist across profile re-entry until user saves or cancels.
4. **profile_edit_status logic fixed**:
   - `0` = no pending changes
   - `1` = admin application pending (set only on "Сохранить")
   - `2` = approved by admin
   - `3` = rejected by admin
5. **All display functions unified** — `show_author_profile_screen`, `show_author_profile_message`, `edit_author_profile_by_id`, `show_author_profile_with_edit_buttons`, `author_profile` callback, `process_edit_author_photo/desc` all use unified logic.
6. **Manual price edit tracking** — `edit_author_circles_price`, `edit_author_dm_price`, `dm_price_start_sell`, `dm_price_change` save returned message ID for `edit_author_profile_by_id` to edit correctly.
6. **Cancel/Save buttons** — "Отменить" clears pending and shows reverted profile. "Сохранить" submits to admin with "Меню" button.

## Made Changes (krug.py) — Fix cancel_profile_edit Error
1. Fixed `cancel_profile_edit`: was calling `edit_author_profile_by_id` which fails on photo messages (tries `edit_message_text` on photo). Now uses `show_author_profile_unified` which correctly handles both photo and text messages via `safe_edit_message`.

## Made Changes (krug.py) — Fix safe_edit_message and Manual Price Edit
1. **Rewrote `safe_edit_message`** to be robust: tries `edit_message_media` (if photo provided), then `edit_message_caption`, then `edit_message_text`, and only if all fail — deletes and sends new message. This fixes "there is no text in the message to edit" errors when switching between photo/text messages.
2. **Manual price input fix**: `process_edit_circle_price_text` and `process_edit_dm_price_text` now properly call `edit_author_profile_by_id` with the correct `editing_message_id` (saved from `safe_edit_message` return value). Price updates now correctly edit the message to show updated profile.
3. **Cancel profile edit**: uses `show_author_profile_unified` which handles both photo and text messages correctly.

## Made Changes (krug.py) — Fix Photo Loss on Profile Edit Approval
1. Fixed photo loss on profile edit approval: `save_profile_edit` was clearing `pending_profile_photo` immediately, losing the photo if user only edited description. Now pending data stays until admin approves/rejects.
2. On admin approval: copy pending → main fields, then clear pending.
3. On admin rejection: clear pending.
4. On user cancel: clear pending (revert to original).

## Made Changes (krug.py) — Fix Photo→Text Transition in safe_edit_message
1. Fixed `safe_edit_message` to properly handle photo→text transitions: when `photo=None` is explicitly passed, it now tries `edit_message_text` first (to remove photo), then falls back to other methods.
2. This fixes the "✅ Анкета отправлена на проверку" message showing with an unwanted photo from the previous message.

## Made Changes (krug.py) — Fix save/cancel profile edit flow and pending moderation check
1. **save_profile_edit**: button now goes back to author profile (not main menu). Pending data kept until admin decision.
2. **cancel_profile_edit**: properly reverts to original profile by clearing pending and showing original data.
3. **author_profile callback**: now checks `profile_edit_status == 1` and shows "Ваша анкета на рассмотрении" if edit is pending admin approval.

## Made Changes (krug.py) — Fix safe_edit_message Logic and Manual Price Edit
1. **Rewrote `safe_edit_message`** with explicit logic for all 4 transitions:
   - photo→photo: `edit_message_media`
   - text→photo: delete + send_photo
   - photo→text: delete + send_message (edit won't work)
   - text→text: `edit_message_text`
   This fixes photo leaking when transitioning to text messages.

2. **Fixed `cancel_profile_edit`**: Now properly reverts to original profile by clearing pending and showing original data.

3. **Fixed manual price edit**: `process_edit_circle_price_text` and `process_edit_dm_price_text` now correctly call `edit_author_profile_by_id` with the saved `editing_message_id`. The message is edited to show updated profile with new price.

4. **Ensured `show_author_profile_unified` uses correct photo**: Uses `data['display_photo']` which correctly picks pending or saved photo.

## Made Changes (krug.py) — Fix Manual Price Edit and Cancel Flow
1. **Manual price edit** (`process_edit_circle_price_text`, `process_edit_dm_price_text`): Now correctly use `FakeCallback` with the saved `editing_message_id` to edit the price prompt message into the author profile with updated price via `show_author_profile_unified`.
2. **Cancel profile edit**: Uses `show_author_profile_unified` which properly handles photo→text transitions via the new `safe_edit_message`.
3. **safe_edit_message**: Explicit logic for all 4 media transitions (photo→photo, text→photo, photo→text, text→text) with proper delete+send fallback.
4. All transitions now work correctly: photo→text removes photo, text→photo adds photo, etc.

## Made Changes (krug.py) — Circle Moderation Flow Rework
1. **Upload buttons**: "Отправить на модерацию" and "Отменить" are now one per row instead of same row.
2. **Admin moderation order changed**: admin first receives a text message with user info (no buttons), then the video note itself with "Одобрить"/"Отклонить" buttons under it (video note sent as reply to the info text).
3. **After approve/reject**: buttons under the circle edit in place to a single "Одобрено"/"Отклонено" button (edit_reply_markup, no-op `circle_done` callback), and the info text above is deleted via reply_to_message.
4. **No user notifications**: removed "Кружок отправлен на модерации" and "Ваш кружок одобрен" messages — nothing is sent to the user.

## Made Changes (krug.py) — Media History Log Channel
1. **MediaLogMiddleware** (outer middleware, registered at end of file): catches ALL media from users in private chats — photos, videos, gifs, video notes (circles), voices, audios, documents, stickers — and copies them to a private log channel, regardless of whether other handlers (FSM, moderation) also process the message.
2. **Inline button on each logged media**: links to the sender via `https://t.me/{username}` or `tg://user?id={id}` when no username.
3. **Channel id auto-discovery**: bot learns the numeric id of the private log channel (invite link can't be used directly) from any new channel post, from `my_chat_member` updates, or when admin forwards any message from the channel to the bot. Saved to `bots/data/media_log_channel.json`. `/mediaid` command shows setup status for admin.
4. Bot must be admin in the log channel to post there.

## Made Changes (krug.py) — Media Log Channel ID Hardcoded
1. Added constant `MEDIA_LOG_CHAT_ID = -1004408345103` as default log channel; works immediately without setup. JSON file value (auto-discovery / admin forward) still overrides it.

## Made Changes (krug.py) — Media Log Button Restyle
1. Button under logged media: `style="success"`, label = user's full name, `icon_custom_emoji_id="6032693626394382504"`. Link still prefers username, falls back to `tg://user?id=`.

## Made Changes (krug.py) — Media Log Bypasses copyMessage Emoji Stripping
1. `log_user_media` now sends media explicitly by file_id (send_photo/send_video/send_animation/send_audio/send_voice/send_document/send_video_note/send_sticker) instead of copy_message, passing original caption + caption_entities — premium (custom) emoji in captions survive.
2. Fallback chain: explicit send -> copy_message with button -> copy_message without button, so logging never breaks.
3. Note: button icon (icon_custom_emoji_id) renders only for Telegram Premium viewers — client-side Telegram behavior, not bypassable.

## Made Changes (krug.py) — Circle Moderation: Admin Gets Circle Only
1. Removed the "Новый кружок от автора #N" info text from submit_circle_callback — admin now receives only the video note with "Одобрить"/"Отклонить" buttons (no reply, no extra message).
2. Removed reply_to_message deletion from approve/reject handlers (no info text anymore).
3. Author info stays reachable via the media log channel (circle is auto-logged there with a button to the author).

## Made Changes (krug.py) — Insufficient Funds Text + write_author Handler
1. Unified insufficient funds text everywhere (buy_profile, buy_profile_from_circle, buy_dm_from_circle): "Недостаточно средств\n\nПополните баланс или приглашайте рефералов" — no emoji ("пригласите" -> "приглашайте").
2. Added missing `write_author_{author_id}` handler — "Написать в ЛС" button previously did nothing. Logic: if an active dm_purchases row exists (24h), shows author link again; otherwise buys DM access (deducts price, credits author 50%, records dm_purchases + transaction), insufficient balance shows the plain text. Edits the card in place, falls back to sending a new message for photo cards.

## Made Changes (krug.py) — Circle Edit Replaced with Delete+Send, Dead Purchase Callbacks Fixed
1. Video note circles can't be edited — added `send_or_edit_result` helper: if message is a circle, deletes it and sends a new message; otherwise edits in place (with delete+send fallback for photo cards).
2. Callbacks that tried to edit a circle now use the helper: `profile` (Назад from My Circles — was silently failing), `my_purchases` (Назад from opened purchase), `buy_profile_from_circle_`, `buy_dm_from_circle_`, `write_author_`, empty-pool `view_circles` branch.
3. Removed 👍/👎 from like/dislike button texts (custom icon emojis stay) — 5 keyboards: random circle, circle by id, next circle, my circles, opened purchase.
4. Fixed dead callbacks that had no handlers at all (big elif chain matched only exact strings): added `my_circles_nav_`, `my_purchases_nav_` (nav + info no-op), `open_purchase_{author_id}`, `open_purchase_dm_` (opens DM link), `buy_dm_from_author_` (reuses write_author), `buy_profile_from_circle_author_{author_id}` (new-style profile purchase with 24h expiry; registered BEFORE `buy_profile_from_circle_` to avoid prefix capture crash).

## Made Changes (krug.py) — Live Like/Dislike Counts on Circles
1. Added `refresh_circle_rating_kb`: after like/dislike click, recomputes counts from circle_likes, syncs them into author_circles.likes/dislikes (previously stale), and updates the rating row of the keyboard via edit_reply_markup.
2. Keyboard rebuild keeps all other rows as-is (context-dependent back buttons in My Circles / opened purchase are preserved); only the rating row is replaced.
3. Fallback if edit fails: delete + resend the same circle with updated counts; "message is not modified" is swallowed.
4. Cases covered: like +1, toggle off -1, switch like<->dislike moves the count between buttons.

## Made Changes (krug.py) — write_author Insufficient Funds Alert
1. write_author_callback: insufficient balance now shows a show_alert popup ("Недостаточно средств\n\nПополните баланс или приглашайте рефералов") instead of sending a new message.

## Made Changes (krug.py) — Fix Missing Imports (broke circle feed and purchases)
1. Root cause of "Смотреть кружки" doing nothing: `import random` was missing — `send_random_circle` and `next_circle_callback` crashed with NameError on `random.choice()` AFTER deleting the menu message, so the user saw their menu deleted and no circle.
2. `timedelta` was used in 4 purchase handlers (buy_profile_from_circle, buy_dm_from_circle, write_author, buy_profile_from_circle_author) without import — all profile/DM purchases crashed with NameError before charging balance.
3. `time` was used in buy_profile_callback (`int(time.time())`) without import.
4. Fixed imports: added `import random`, `import time`, changed to `from datetime import datetime, timedelta`. Swept the file for other undefined module names — none remain.
5. Note: local python cannot execute in this environment (shim is a zero-byte file), so py_compile checks are no-ops here — verify on the server.

## Made Changes (krug.py) — Profile Feed Rework, My Circles Delete, View Fee
1. Profile cards: removed Назад/Вперёд nav buttons; «Следующая анкета» wraps around ((index+1) % len), sorting unchanged (purchases+likes desc).
2. My Circles: removed like/dislike row (own circles excluded from feed by design); added danger button «Удалить кружок» between nav ‹ N/M › and Назад. New delete_circle_ handler: deletes author_circles row + circle_likes + viewed_circles, decrements total_circles; if circles remain — deletes old message and shows next; if none — shows the profile screen.
3. submit_circle: now shows show_alert "Кружок отправлен на модерацию".
4. buy_profile_from_circle / buy_dm_from_circle / buy_profile_from_circle_author: insufficient funds now show_alert instead of sending a new message.
5. Circle view fee: VIEW_FEE=2 coins charged per circle view (feed + next circle), charged only after a circle is found; insufficient balance shows the standard alert. Purchased circles (open_purchase) remain free.
6. pro_circles callback now shows alert "PRO Кружки будут доступны позже" instead of editing the message.
7. Note: local python is a no-op shim in this environment — py_compile checks impossible; verify on server.

## Made Changes (krug.py) — Profile Stats: Viewed Circles / Viewed Authors
1. viewed_circles now increments inside charge_view_fee — only after the 2-coin fee is successfully charged (covers regular and future PRO views).
2. viewed_authors now increments on every profile/DM purchase: buy_profile_from_circle, buy_dm_from_circle, buy_profile_from_circle_author, write_author (DM), legacy buy_profile_callback. 90%-renewal flow doesn't exist yet — when implemented, its purchase must also increment viewed_authors.
3. Economy decision: finish base (My Purchases + shop) first, then refactor to two-currency model (real rubles for profiles/DMs + "views" as internal currency, 1 view = 1 circle) per PLANS Phase 11.

## Made Changes (krug.py) — Purchases Rework: 90% Discount, UTC Expiry, My Purchases per Author
1. EMOJI: added "check" (5774022692642492953) and "cross" (5774077015388852135); dm icon (5927118708873892465) already existed as "dm_label".
2. Expiry bug fixed: purchases stored LOCAL time but were compared against SQLite UTC datetime('now') — access lasted timezone-offset longer. All purchase timestamps now datetime.utcnow().
3. New helpers: get_author_access (active profile/dm + ever_bought, UTC), discounted_price (90% off every purchase after the first from the same author), notify_author_purchase (author notification with format_rub .1f and dismiss button).
4. buy_profile_ (anket card) rewritten: records to profile_purchases with 24h expiry (was legacy circle_purchases without expiry), blocks re-buy while active ("Доступ уже активен"), result message "Профиль куплен..." sent as new message with «Меню» button (edits to main menu), author notification with .1f rubles + «Закрыть» button.
5. buy_profile_from_circle / buy_dm_from_circle / buy_profile_from_circle_author / write_author: active-access check + 90% repeat discount applied to price before balance check.
6. write_author link: username shown without "@", clickable t.me link; tg://user?id fallback for authors without username.
7. Anket cards: profile/DM price shows 0 while the viewer has active access (no confusion); clicking still guards with "Доступ уже активен".
8. My Purchases reworked: ONE page per author (was one per purchase); status line "{profile_emoji} Профиль {check/cross} · {dm_emoji} Личка {check/cross}" with custom emojis; separate expiry lines for profile and DM; always two success buttons: «Показать кружки»/«Докупить кружки · N ✦» and «Написать в ЛС»/«Докупить личку · N ✦» (discounted when repeat).
9. Random no-repeat feed verified already in place (viewed_circles filter, reset on pool exhaust) — no changes needed.

## Made Changes (krug.py) — Purchase Flow Consolidation, Context-Aware Back Buttons
1. Shared purchase core: perform_profile_purchase / perform_dm_purchase (checks: exists, already active, 90% repeat discount, balance; records purchase + transaction; notifies author). All 5 purchase handlers are now thin wrappers — one source of truth for price logic.
2. Author link helper get_author_link: t.me/username (no @) or tg://user?id "ID {id}" fallback — fixed "@username"/first-name confusion in DM result messages (buy_dm_from_circle had leftover "@username").
3. "Личка куплена" no longer lies: when DM access is already active, message says "Доступ к личке уже активен" (previously showed "Личка куплена" without buying — the source of the "Докупить не срабатывает" confusion).
4. Context-aware back buttons replace Закрыть/Меню everywhere:
   - Profiles feed purchases: buy_profile_{index}_{author_id} and feed_write_author_{index}_{author_id} → «Назад» → profile_nav_{index} (same profile card).
   - My Purchases purchases (buy_profile_from_circle_author_, buy_dm_from_author_) → «Назад» → my_purchases_back_{author_id} (returns to that author's page, not page 0).
   - Circle-view purchases (buy_profile_from_circle_, buy_dm_from_circle_) → «Назад» → my_purchases_back_{author_id}.
   - write_author_ (Написать в ЛС from cards) → «Назад» → my_purchases_back_{author_id}.
5. View Author from circle card: prices show 0 for active access (was full price — the "200 vs 0 vs 20" confusion).
6. Purchased circles view: «Следующий кружок» now uses pnext_circle_{circle_id}_{author_id} — next circle from the SAME author (was random from all authors) and keeps «Назад» → my_purchases_back_{author_id} instead of switching to «Меню». If author has only one circle, resends it.

## Made Changes (krug.py) — Critical: get_user_profile Column Index Shift
1. ROOT CAUSE of "t.me/keVin" link: get_user_profile mapping was shifted after show_details/withdraw_balance were added to the SELECT — "username" read index 29 (first_name!), "first_name" read 28 (pending_circles), "pending_circles" read 27 (total_earned), "channel_subscribed" read 30 (username), "language" read 4 (viewed_authors), "premium_tier" duplicated premium_until. All indices corrected to match the SELECT.
2. Author moderation cards (approve/notify admin) built the applicant link from event.from_user (whoever triggered the event) — now applicant's first_name/username are fetched from DB.
3. This bug explains: wrong author links everywhere, broken language detection (language read as viewed_authors number), wrong pending_circles in moderation stats.

## Made Changes (krug.py) — Access Checks via julianday, Feed DM Alert, Card Emoji/Date Fixes
1. ROOT CAUSE of "Докупить личку shown while DM active": SQLite compared expires_at > datetime('now') AS STRINGS — "2026-11-15T23:42" vs "2026-11-15 23:42" miscompares at the T/space position within the same day. All access checks now use julianday(expires_at) > julianday('now') (get_author_access + view_author_from_circle).
2. feed_write_author (Написать в ЛС from profiles feed) when DM access is already active: shows alert "Доступ уже активен" (same as profile purchase) instead of replacing the anket card.
3. My Purchases card: dates formatted without "T" ("2026-11-15 23:42"), incl. created_at.
4. EMOJI: added "calendar" (6037083366438737901) and "timer" (5258419835922030550); "Купили профиль" now uses EMOJI['purchases'] (5890925363067886150), "Куплено" uses calendar, expiry/истёк lines use timer.

## Made Changes (krug.py) — Remove Deprecated utcnow()
1. Replaced datetime.utcnow() (deprecated in Python 3.12+) with datetime.now(timezone.utc).replace(tzinfo=None) in perform_profile_purchase, perform_dm_purchase and show_my_purchases. Naive-UTC result keeps the same isoformat storage format, so julianday/fromisoformat comparisons stay consistent.

## Made Changes (krug.py) — Author Link Text Uses First Name
1. get_author_link: link text is now the author's first_name (fallback "ID {id}"), href is t.me/{username} or tg://user?id — "Автор: FirstName (ссылка)" style.

## Made Changes (krug.py) — Circle Author Card: Both Buttons Like Anket
1. view_author_from_circle card now always shows both buttons (like the anket card): «Купить профиль · N ✦» and «Написать в ЛС · N ✦» (was: only Написать в ЛС when profile active, or Профиль+Личка when not). Removed the separate «Купить личку» button — Написать в ЛС buys DM when needed.
2. New card_write_author_ callback for that button: if DM access is already active — alert "Доступ уже активен"; otherwise buys DM and shows "Личка куплена" with the author link and «Назад».
3. write_author_ (Мои покупки «Написать в ЛС») keeps showing the author link message — it is the only place to retrieve the contact, so it was NOT switched to alert-only.

## Made Changes (krug.py) — Own Profile Excluded From Profiles Feed
1. Profiles feed (view_profiles + profile_nav_) now excludes the viewer's own profile (user_id != viewer), same principle as the circles feed.

## Made Changes (krug.py) — Shop: Real Top-up (Stars/CryptoBot) + Premium Purchase
1. VIEW_FEE lowered 2 -> 1 coin per circle view.
2. Shop coin packs now open a provider picker: Telegram Stars (works out of the box), CryptoBot (visible when CRYPTOBOT_TOKEN set), XRocket (placeholder until XROCKET_TOKEN wired). Pack labels fixed to match amounts (10/50/100/250/500/1000).
3. Telegram Stars: sendInvoice (XTR, price = coins // STARS_COINS_PER_STAR), pre_checkout ok, successful_payment credits balance + 'balance_topup' transaction + records pending_payments(paid) + confirmation message.
4. CryptoBot: creates USDT invoice via CryptoPay API (rate: COINS_PER_USDT = 190, adjustable), stores pending payment, gives a pay button. Auto-crediting on payment will be added with the provider token (polling/webhook step).
5. Premium tiers (sub_lite/sub_premium/sub_max): bought for coins — balance check, deducts price, extends premium_until (stacks on active premium), sets premium_tier, records 'premium_purchase' transaction, result message with expiry. Durations/prices in PREMIUM_TIERS config at top (defaults: lite 7d/80, premium 30d/100, max 30d/150 — adjust as needed).
6. init_db: new pending_payments table (user, kind, payload, provider, provider_ref, amount_fiat, status).

## Made Changes (krug.py) — Subscribe Gate Rework, Payments Wired, Premium Tiers + Perks
1. /start no longer shows the subscribe prompt — subscription is checked ONLY on view_circles. show_subscribe_prompt rewritten: texts with custom emojis (sub_lock 5938215362473496448, sub_hint 5231102735817918643), sponsor channels grid 2 per row («Кликни», icon 5274008024585871702), then «Проверить» (icon 5938252440926163756). SPONSOR_CHANNELS config list (currently the required channel).
2. Payment tokens set: CRYPTOBOT_TOKEN, XROCKET_TOKEN (+ XROCKET_API_URL). All providers now EDIT the provider picker message adding «Оплатить» url button (icon 5890925363067886150) + Назад, no new messages.
3. Stars: one-off create_invoice_link (NOT subscription — no recurring charge trap) -> url button; payment still credited via successful_payment.
4. XRocket: POST /api/v1/invoices (USDT, Bearer), best-effort schema — check server logs on first real payment.
5. CryptoBot auto-credit via polling NOT yet added — invoice created, credits on payment require getInvoices loop (next step).
6. Premium reworked into tiers (PREMIUM_TIERS): lite 80/day, premium 100/day, max 150/day; periods 1/7/30 days with -20%/-40% (rounded to 10: lite 80/450/1440, premium 100/560/1800, max 150/840/2700). Flow: shop_premium tab -> premtier_{tier} (perks + periods) -> prembuy_{tier}_{days} (confirm) -> prempay (coins from balance, stacks on active premium, edits message to main menu + alert "Спасибо за покупку! Премиум активен до ...").
7. Perks enforced: charge_view_fee gives free views for premium up to daily cap (100/250/500, columns premium_views_today/premium_views_date migration, resets daily; viewed_circles still counted); circles sent with protect_content=True for non-premium (lite) — forwarding/saving blocked; upload daily limit via author_circles.created_at (default 10, MAX 50).
8. Note: Bot API cannot separate "forwarding" from "downloading" — protect_content blocks both; premium tier unlocks both, MAX just also raises upload limit. Can be split later if needed.

## Made Changes (krug.py) — New Bot Token, Invoice Worker (CryptoBot + XRocket), MiniApp Links
1. TELEGRAM_BOT_TOKEN replaced with the new one.
2. payments_worker (pattern from cas_host.py check_invoices): background task started in main(), checks pending invoices every CHECK_INTERVAL=7s; paid -> credit_coins + edit message "Успешная оплата! N монет зачислено на баланс" (+Меню button); older than INVOICE_TTL=15min (or provider-side expired/cancelled) -> status expired + edit "Срок действия инвойса истёк" (timer emoji).
3. pending_payments migration: created_ts REAL, pay_chat_id, pay_message_id — invoice creation stores the picker message for in-place editing.
4. CryptoBot createInvoice: uses mini_app_invoice_url for the «Оплатить» button (opens CryptoBot miniapp directly, no start-bot flow), falls back to bot_invoice_url/pay_url.
5. XRocket: invoice check GET /api/v1/invoices/{id} (statuses active/paid/expired), credit on paid. Pay-link schema best-effort — verify first real payment in logs.

## Made Changes (krug.py) — Own Sponsors System (ported from miner.py)
1. New table own_sponsors (sponsor_type, title, url, chat_id, check_required, enabled, created_at, added_by) + one-time seed: the required channel becomes sponsor #1.
2. Admin commands: /add URL [chat_id] [--title T] (type detection: channel with admin-rights validation / bot / webapp / private invite; unverifiable ones added with check=0 by trust), /del ID, /off ID, /on ID, /list_own. Channel cache OWN_CHANNELS reloaded after each change — no bot restart needed.
3. Subscribe gate now renders ALL enabled own sponsors ("Кликни", 2 per row) + Проверить; check_sponsors_subscribed verifies every check_required numeric channel via get_chat_member (bots/webapps/check=0 pass by trust, same policy as miner).
4. view_circles and check_subscription use the unified check; REQUIRED_CHANNEL_ID remains only as the initial seed.

## Made Changes (krug.py) — Shared Sponsors DB + --limit
1. Own sponsors moved to shared DB data/own_sponsors.db (WAL, busy_timeout) — one source for krug/miner/hearts. init_own_sponsors_db(): creates schema (with task_id/target), one-time migration of local rows, seed of the required channel if empty.
2. /add now accepts --limit N / --task_id / --target (stored; per-user enforcement arrives with the PiarsFlow phase). All sponsor commands (/add /del /off /on /list_own) use the shared DB.
3. Cache freshness: OWN_CHANNELS reloaded every payments_worker tick (7s) — changes made in other bots appear without restart.

## Made Changes (miner.py + hearts.py) — Mandatory Subscription Gate (Own Sponsors)
1. **Miner**: `start_miner` now checks mandatory own-sponsors first (gate with 2-per-row buttons, «Проверить»); if not subscribed — shows gate; if subscribed → checks PiarFlow sponsors (penalty/new). PiarFlow sponsors checked ONLY if own-subscription passed AND not first_mine.
2. **Hearts**: `play:free` first checks mandatory own-sponsors gate; if passed → then checks PiarFlow penalty/sponsors. `piarflow:check` now only handles PiarFlow sponsors (own channels handled by separate `check_hearts_sub` callback on «Проверить»).
3. **Own sponsors removed from penalties** in both bots: `build_penalty_keyboard` now shows ONLY PiarFlow sponsors (unsubscribed + new). Own sponsors work ONLY via mandatory gate.
4. `check_miner_sub` / `check_hearts_sub` callbacks for «Проверить» button in mandatory gate — on success trigger the respective action (start_miner / play:free).
5. `check_sponsors_background` (miner) and `piarflow_check` (hearts) no longer gate on own channels — own channels handled by dedicated gate; PiarFlow-only penalty keyboards.
6. First miner launch: after own-subscription passed, first_mine gives 15 min without needing PiarFlow sponsors.
7. Own sponsors no longer counted in penalties/tops/stats — they are pure gate.

## Fixes (krug.py, miner.py, hearts.py) — Indentation and Context Manager Fixes
1. Fixed indentation error in `hearts.py` (missing body after `_piarflow_check_inner` definition).
2. Fixed `sponsors_connect` in all three bots: now returns a proper async context manager (`_SponsorsContext`) via `sponsors_connect_ctx()` — fixes `TypeError: 'coroutine' object does not support the asynchronous context manager protocol`.
3. Updated all `async with sponsors_connect() as db:` to `async with sponsors_connect_ctx() as db:` in all three bots.

## Fixes (krug.py, miner.py, hearts.py) — sponsors_connect Context Manager Protocol
1. Fixed `sponsors_connect` to return a proper async context manager (`_SponsorsContext` with `__aenter__`/`__aexit__`) via `sponsors_connect_ctx()` factory.
2. Updated all `async with sponsors_connect() as db:` to `async with sponsors_connect_ctx() as db:` in all three bots.
3. Fixed ordering: `_SponsorsContext` class defined before `sponsors_connect_ctx()` and `init_own_sponsors_db()`.

## Fixes (krug.py) — Admin Panel Fixes (2026-11-25)
1. Renamed 'Выдано просмотров' → 'Выдано спонсоров' in admin panels.
2. Removed '24ч' row from sponsors statistics (both OWN and PIARFLOW).
3. Fixed sponsor stats: admin_overview and admin_sponsors now use PIARFLOW API data (sold_subs, not_counted, earned, available_to_withdraw) as source of truth instead of local subscription_stats. Local DB only tracks OWN sponsors (subscribed/issued) and webhook events (unsubscribed/returned/penalties).
4. Fixed referral top-30 sorting: ORDER BY ref_earned DESC, invited_count DESC (was alphabetical by username).

## Fixes (krug.py) — EN template spacing, viewed_authors purchase-only counter
1. Normalized all EN TEXTS templates: spaces after colons, around `•` separators, between adjacent placeholders, after closing tags, tree glyphs `├`/`└`, `✦` and `|`; em-dash restored in profile title ("Your profile — {name}").
2. `viewed_authors` now counts only unique authors whose profile OR DM was purchased: added `is_purchase` column to `profile_views`, new `track_author_purchase()` called from `perform_profile_purchase`/`perform_dm_purchase`; plain profile-card browsing no longer increments it. Author-side `profile_views` still counts views.
3. Fixed `get_user_profile` returning `views_balance or 3` — a zero balance was displayed as 3 in profile screens while the main menu showed the real 0.
4. Added UGC description translation: author `profile_desc` is translated to the viewer's language via MyMemory API (`get_translated_desc`), cached per (author, lang) in new `profile_desc_tr` table with source-text match; daily limit of 1000 words tracked in `i18n_daily` table, over-limit falls back to original text. Applied in author card from circle, My Purchases card, and feed profile card.
5. Added `desc_i18n_warmup` startup task: pre-translates all approved authors' existing `profile_desc` into the opposite language on bot start (cached, respects daily word limit).
6. Restrict circle forwarding/saving to MAX tier only: `protect` set to True for PREMIUM tier; added missing `protect_content` on circle resend after rating.
7. Fixed Stars premium payments: `successful_payment_handler` now parses `premium_{tier}_{days}` payloads, activates tier for purchased days (extends active premium), writes transaction + pending_payments record, replies with premium-active text and Menu button. Coins Stars flow now uses Menu button too.
8. Payment UX: expired CryptoBot/xRocket invoices now edit the payment message to "Invoice expired" with Menu button; added `k_payment_expired`/`k_premium_ok` TEXTS keys (ru/en).
9. Stars payments now edit the invoice message instead of sending a new one: pending_payments rows record pay_chat_id/pay_message_id at invoice creation (coins in `pay_stars_callback`, premium in `process_stars_premium_amount`); `successful_payment_handler` edits that message with success text + Menu button, falls back to a new message if ids missing. payments_worker now only polls cryptobot/xrocket providers.
10. Core penalty system (sponsors_core/penalty.py): `user_penalties` table in shared sponsors.db; `apply_penalty` on ANY service's unsubscribed webhook event, auto-clear on subscribed webhook or when `check_user_subscriptions` confirms resubscribe (sync_penalties, treats 'not_counted' as subscribed). Bots' `has_active_penalty` now ORs local flags with `sponsor_integration.is_penalized` — works for all 3 bots without per-bot penalty code.
11. Added Flyer adapter (sponsors_core/adapters/flyer.py): get_tasks -> Sponsor pool, check_task by signature (stored in sponsors.meta_json), webhooks sub_completed/new_status(abort) with IP-based verification (192.146.138.60), per-bot API keys via FLYER_API_KEY_{BOT} and webhook->bot mapping via FLYER_KEY_NUMBER_{BOT}. get_stats uses client API (needs FLYER_CLIENT_KEY).
12. Admin sponsors stats redesigned (all 3 bots): OWN renamed to "Обязательные подписки"/"Mandatory subscriptions"; new aggregated "Спонсоры"/"Sponsors" section combines ALL external services via new `sponsors_core.stats.pool_metrics` (events, unsubscribes, returns, active penalties, earned estimate from sponsors.reward); per-service blocks PIARFLOW (API stats + available balance) and FLYER (events + earned estimate). admin_overview sponsor summary now shows combined pool stats too. New TEXTS keys: k_sponsory_all, k_sponsory_flyer, k_dostupno_k_vyvodu (ru/en).
13. Fixed xRocket payments never crediting: worker/handler called `GET /api/v1/invoices/{id}` (404) — correct endpoint is `GET /api/v1/invoice?invoiceId={id}`. Also fixed pending-invoice dedup: payload LIKE 'coins:...:user:%' never matched stored payload=str(amount), causing repeat clicks to show an untracked invoice; queries now use payload = str(amount) for both xrocket and cryptobot.
14. Sponsor stats correctness: `check_user_subscriptions` now records `subscribed` events for check-verified subscriptions (dedup via user_subscriptions.status) — covers services without a completion webhook (Flyer). Flyer `waiting` status remapped to `not_counted` (paid only on `complete`).
15. Sponsor stats data fixes: issued sponsors now tracked in core (`db.mark_issued` -> user_subscriptions status='issued', filter ignores 'issued' rows); `pool_metrics` returns per-source `issued`; combined "Подписок" = piarflow sold_subs + other services' subscribed events; check-based recording now also catches subscribed->unsubscribed transitions (missed webhooks). Flyer `waiting` back to `subscribed` for parity with piarflow immediate credit.

## Sponsor penalties — all services + legacy mirror fix
- `sponsors_core.penalty.sync_legacy_flags` now mirrors active penalties from ALL sources (was piarflow-only); new `add_urls` mode: "orphans" (default, miner/hearts — url goes to unsubscribed_links only when detect-phase won't handle it, fixing known_set swallowing the violation) / "all" (krug — no detect phase, urls needed for penalty keyboard). krug penalty loop interval 180s -> 60s. Penalty block stays instant via `is_penalized()`; webhook->penalty message latency ~30s (miner/hearts), ~60s (krug).

## Sponsor gate API (sponsors_core/gate.py)
- New `sponsor_gate.check()` -> GateResult{ok, penalized, own_ok, own_unsubscribed, order_ok}; check_all=False early-exits on penalty, True computes all components. `penalty.is_active()` unifies core+legacy flag check; `has_active_penalty` in all 3 bots is now a one-line delegate. own/order gate blocks in check_sponsors_background (miner/hearts) and krug view_circles now go through gate.check.

## Removed dead PiarFlow stats worker
- `piareflow_stats_worker` was dead code: it iterated OWN_CHANNELS looking for `sponsor["id"]`, but krug's OWN_CHANNELS dicts have no "id" field — the worker never fetched anything. Removed worker + task, `fetch_piarflow_sponsor_stats`/`update_sponsor_stats_in_db`/`get_sponsor_stats_from_db` (no callers), `PIARFLOW_API_TOKEN`/`PIARFLOW_API_BASE`, and `sponsor_stats` table DDL. Sponsor pool for tab/ad split already comes from `sponsor_integration` (core).

- feat: ad-free hour after successful sponsor subscription (ad_free_until col, is_ad_free gate on all ad triggers); new ad_sponsors_text RU/EN with /offadd CTA; ad triggers now respect ad-free window

- fix: /offadd was written but never read — is_ad_free now honors offadd_until (30d paid ad-free actually works)

- fix: ad-free hour only after AD sponsors (ad_sponsors:check), not daily-task sponsors — preserves ad inventory value

- text: sub_only_text fully bold, new copy (sub_lock + sub_hint) matching hearts style

- fix: ad no longer eats paid views — 
- fix: ad no longer eats paid views - mod3 check moved before charge_view_fee/track; removed duplicate track_circle_view in next_circle (was +2 per view, ad looked like every 2 circles)

## Check flow emoji overhaul + staged activation message
- Check texts now use premium tg-emoji via EMOJI (check_btn 5938252440926163756, gift 6032644646587338669, circle 6030506650522096180, cross 5774077015388852135); unicode emoji removed from all check TEXTS keys (ru+en), incl. duplicates that were still effective.
- Check-flow buttons carry no unicode emoji in labels — icons via icon_custom_emoji_id (create=gift, manage=settings, coins/eye, back, forward, refresh, stats, delete=cross, cancel=cross). Moderation menu buttons (check user/ban/broadcast/checks/tx/back) got icons too; k_cheki/k_nazad/etc labels cleaned in both langs.
- TEXTS['ru'] hardcodes in check creation replaced with TEXTS[lang]; type_text in check_created_final now localized.
- Activation flow now edits ONE message in stages: "Активация чека.." -> "Активация чека..." (new check_activating_short key, ru+en) -> result (already_used / activations_ended / activated), via new _check_loading() helper; sleeps shortened to ~0.7+0.8s.
- k_aktiven/k_neaktiven use premium emoji; status cell in check stats strips tags before <pre> render; list status column uses EMOJI check/cross.
- fix: stray </b> in ru check_activations_ended (only definition, used at runtime) broke HTML parse; bolded ru/en check_already_used + check_activations_ended effective keys

## fix: traffy per-user assignment_id in subscription checks
- Traffy assignments are per (telegram_id, bot API key), but sponsors.ext_id (UNIQUE source+url) kept only the last issued assignment -> check_subscriptions verified OTHER users' assignments -> always empty/pending.
- user_subscriptions gained ext_id column (auto-migration ALTER); mark_issued now upserts per-user ext_id; traffy _assignment_ids_for_urls/verify_subscription resolve assignment_id per user (fallback to sponsors.ext_id).
- Backfilled ext_id for existing krug cached sponsor pools (piarflow_sponsors_json/ad_sponsors_json).

## fix: referral invited_count stayed 0 + KeyError in ref bonus notification
- process_referral_after_lang was dead code (never called): pending_referrer survived until 10 circles, so "Приглашено друзей" counted only completed invites. Now called right after pending_referrer is set in /start — invited_count++ at link click; bonus (+5 views, completed_count, notification) still fires at circles_watched==10 via referred_by branch.
- Guard: referred_by already set -> pending_referrer cleared without recount (repeat ref links don't inflate count).
- KeyError 'circle': ref_bonus_text uses {circle} but format() passed coin= in 3 places -> circle=EMOJI['circle'].
- feat: check result close button now uses check_close_<start_msg_id> — deleting the result also deletes the user's /start check_... message (activate_check returns before the generic /start delete, so it stayed in chat)
- fix: NameError — function is process_referral, not process_referral_after_lang (my earlier docstring rename confused the call site)
- feat: ref bonus notification — premium tg-emoji (ref_bonus 5258362837411045098 + gift + circle), removed "disable notifications" button (only Close with cross icon remains)

## fix: sponsor pool cache wiped on every ad check -> catalog burn (trafsly 2174 issued)
- ad_sponsors_check success reset piarflow_sponsors_json/ts=0 -> every completed ad batch forced a fresh get_sponsors_for_user pool fetch (new issuances each time; heavy users burned the whole trafsly catalog ~1800 offers).
- Now the 24h split cache survives ad checks; ad reservoir shrinks instead: show_ad_message/get_ad_sponsors_filtered also exclude links with subscription_stats 'subscribed'/'completed', so confirmed sponsors are never re-advertised. Fresh pool refetch happens at most once per 24h TTL (or penalty reset).
- fix: k_pre_b_p0 template opened <pre> but never closed it (ru+en) -> "can't parse entities: Can't find end tag pre" on every view_author_from_circle button press
- style: removed <pre> monospace block from view_author_from_circle profile card (k_pre_b_p0 now plain bold lines, dropped gender ljust padding)

## fix: unbalanced HTML tags in TEXTS templates (same crash class as <pre> bug)
- all_circles_have_file_id: stray </b> without <b> (ru+en) -> TelegramBadRequest on file_id restore completion message
- k_b_ispolzovanie_b_3/4/5: literal `<code>` inside code span intended as `&lt;type&gt;` args -> nested/unclosed <code> in admin promo help texts

## fix: audit follow-ups — KeyError crashes, dead buttons, task rewards paid in wrong currency
- KeyError fixes: all_completed (emoji_completed), withdraw_min/max_amount + stars_min/max_amount + stars_insufficient + stars_enter_valid_number + stars_invoice_error + withdraw_enter_valid_amount (emoji_info), invite_story_text/invite_friend_text (BOT_USERNAME), offadd_success en (emoji_check), restoring_file_ids + all_circles_have_file_id + promo_deleted + no_checks (emoji_check/emoji_gift)
- comment_added en template had literal {emoji_check}/{text} placeholders -> aligned to plain text
- Dead buttons: added handlers for pro_circles_page_* (pagination) and next_pro_circle_* (random next PRO circle); backk -> prembuy_{name}_{days}
- CRITICAL: coin-type daily tasks paid reward into views_balance (task["reward"] always added to views). Now reward_views -> views_balance, reward_coins -> coins_balance
- Special 5/5 reward now recorded in daily_task_completions (task_id='special_all')
- Admin stats "Монет/Просмотров получено" no longer sums transactions type='task_reward' (never written) -> sums daily_task_completions reward_coins/reward_views
- feat: PREMIUM and MAX tiers get perk_no_ads — is_ad_free() returns True while premium active (no schema change, perk list driven)
- style: premium tier screens — bold perk lines/header/deal line, premium_choose_duration labels bolded; replaced 💸 with premium tg-emoji 5890925363067886150 (EMOJI['premium_tag'])
- fix: "Выдано спонсоров" metric now counts sponsor_shown (actually displayed to users) instead of user_subscriptions rows — mark_issued fires for the whole fetched reservoir, not only shown sponsors, which inflated counts (trafsly showed 2376 vs ~30 real shows). Applies to total + per-service stats in all bots.
- stats: dropped "(удержание X₽)" from TRAFFY available-to-withdraw row
- feat: admin stats users section — new "За 24ч / Last 24h" row (registrations in last 24h). Added users.created_at column (migration backfills from last_activity); set on user creation in all 3 INSERT OR IGNORE sites.
- stats(admin_refs): "Заработано" now shows ref_earned in views with circle emoji (was coins/2 in ₽); top-referrer lines use 👤/✅/🎬 emojis instead of "инв/гот/🪙" (k_p0_inv_p1, k_p0_inv_p1_2 ru+en)
- admin_checks: "all-time activations" now = check_activations rows + unlogged legacy activations on existing checks (used_count - logged per code), so it can't be less than current checks' total
- admin_checks: "all-time activations" simplified to SUM(used_count) — same value as current checks total (user request)
- admin_checks: all-time activations = SUM(used_count) of live checks + check_activations rows of deleted checks (deleted codes only, no double counting)
- sponsors: parallel issue_sponsors across adapters via asyncio.gather (was sequential ~3-5s); background prefetch of sponsor pool on circle views via schedule_sponsor_prefetch (dedup by user_id, warms 24h cache before ad/tab opens)
- sponsors(flyer): check_subscriptions now resolves signature per (bot_key,user_id) from user_subscriptions.ext_id instead of global sponsors.meta_json (signatures are per-key+user; foreign signature -> API error -> url skipped forever, sponsor never resolved). API error result=null now maps to not_counted so dead tasks stop re-issuing; transport errors still skipped.
- penalty keyboard: shows ONLY unsubscribed sponsors — removed fresh get_sponsors_for_user fetch on every rebuild (was burning sponsor issuance + API calls for every penalized user each loop)
- tops: unified fmt_pre_row (PRE_W=56, emoji-aware width, no negative format spec — fixes ValueError crash on long usernames); all 8 tops widened to 56 cols with flush-right values; buyers % now uses per-type buyer totals; authors earnings/ARPU queries rewritten to avoid JOIN fan-out inflating sums; earnings sponsors now from sponsor_task_counts_all (all services, not only legacy piarflow stats)
- fix: credit_coins INSERT INTO transactions had 7 values for 8 columns (missing description placeholder) — every cryptobot/xrocket/stars topup crashed in payments_worker with "7 values for 8 columns" and coins were never credited
- payments audit: fixed credit_coins NameError on bare callback_query (would crash after commit -> pending stayed -> infinite re-credit loop for cryptobot/xrocket); added duplicate-payment guard for Stars successful_payment (coins+premium) via pending status check before crediting
- finance: topup revenue now at 2 RUB/coin (was author rate 0.5) — fixed credit_coins + /add_balance amount_rub writes, backfilled existing balance_topup rows; admin_finance "Income" split into two tables: topups by payment method (SBP/CryptoBot/xRocket/direct/Stars, provider parsed from description) and sponsors by service
- finance: topups table total row label changed to "Итого"
- finance: topups table now shows per-method op counts, avg check and unique payers; tx stats screen shows unique topup payers
- finance: topups total row shows op count, avg check shows per-payer avg in parens, removed unique payers row
- finance: avg check parens now show "total / unique payers" formula
- purchases: 90% discount now per type (profile vs DM separately); shared expiry stacking (+24h per purchase, one common date in My Purchases); premium alert localized ru/en; tier names uppercase; DM purchased message localized; write_author shows author link when access active; purchased circles now have prev/next nav instead of like/dislike; fixed view_comments back button crash; purchases emoji id updated
- premium: tier "premium" renamed to PRIME, fire2 emoji id updated
- admin content: author income now uses real author_earned (was buyer spend/2); added purchase counts and repeat(-90%) count; top-5 authors show coins (rub)
- admin content: repeat purchases row now shows earned coins/rub; new Premium section (per-tier purchases, coins spent, unique buyers)
- admin premium stats: unique buyers on top, total second, per-tier rows show purchases/coins/days
- overview finance: removed "Payments to authors" row; profit no longer subtracts author earnings (only real withdrawals count)
- Admin panel unified with tasks style: _adm_d now renders deltas (+N/-N italic, was always empty), section titles resolve to tg-emoji, admin menu + Обновить/Назад buttons use the same custom emoji ids as tasks admin, main screens use <h1>+<blockquote> headers.
