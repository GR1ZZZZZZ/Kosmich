# MilkFlow — CHANGELOG

## 2026-10-07
- **BotoHub estimate defaults**: `BOTOHUB_PAY_PER_SUB_USD` default 0.025 (~2₽/sub — marketplace rate, tune via env or @botohubbot settings); `available_*` now mirrors earned (no balance API). `bh_avail_api` wired into BOTOHUB row + `avail_all` in admin_sponsors of all 3 bots.

## 2026-10-07
- **BotoHub earnings estimate**: no stats/balance API exists (probed all likely endpoints — empty 200s, docs only cover get-tasks). `get_stats` now counts DISTINCT (user_id,url) subscribed events per bot × `BOTOHUB_PAY_PER_SUB_USD` env × CBR/er-api rate → `total_earned_rub`. Wired into `sponsors_earned` api_getters (removed from est fallback) + `bh_earned_api` in admin_sponsors/overview of all 3 bots. User must set `BOTOHUB_PAY_PER_SUB_USD` to their real avg payout (LC shows ~$0.70).
- **Linkni earnings = granted rewards**: `get_stats` counts `subscription_stats(type='linkni', action='completed')` per bot — i.e. only subscriptions recognized via API-check on "Проверить". Webhook-delivered `subscribed` events count in pool stats but NOT in earnings until the check grants the reward (by design — unverified events aren't paid to us either).

## 2026-12-06
- **Linkni earnings fix**: `total_earned_rub` was always 0 — CBR rate endpoint unreachable → rate=0. `_usd_rub_rate` (shared with traffy) now falls back CBR → open.er-api.com → env. Also switched subs count to per-bot `subscription_stats(type='linkni', action='completed')` in users.db — the deduped truth of granted rewards (webhook + api-check write duplicate events to subscription_events, and webhook urls lack event_key so DISTINCT url undercounts).

## 2026-12-06
- **Linkni button layout**: linkni buttons no longer occupy their own row — they merge into the shared 2-per-row grid (appended last, fill the odd slot). krug: all 4 sponsor keyboards (tab, piarflow:check remaining, ad message, ad check remaining) now build a flat button list + chunk by 2; hearts/miner `sponsors_keyboard` + `combined_sponsors_kb` same. Result: 1 sponsor + linkni = one row of 2; even sponsor count → linkni alone on last row.

## 2026-12-06
- **Linkni: empty-sponsor dead-ends fixed (hearts/miner)**: `get_sponsors_for_user` returning `[]` used to skip the sponsor screen entirely → "no sponsors" alerts. hearts `play:free` now always renders the sponsor keyboard (linkni buttons included) even with 0 pf sponsors; miner `start_miner` dead-end (no sponsors + no bonus + own channels done) now shows the linkni sponsor screen instead of the "wait for sponsors" alert + stopped-miner screen (dead code removed).
- **Linkni earnings estimate**: `LinkniAdapter.get_stats` — Linkni has no earnings API, tariff is $0.006/sub → `total_earned_rub = DISTINCT subscribed events (sponsors.db, per bot) × $0.006 × CBR rate` (reuses traffy `_usd_rub_rate`, env override `LINKNI_PAY_PER_SUB_USD`). Wired into `sponsors_earned` api_getters → shows in admin_overview/admin_finance "заработок со спонсоров" and per-source LINKNI section "Заработано" in all 3 bots.

## 2026-12-06
- **Linkni admin stats**: `pool_metrics` auto-counts linkni (`record_shown` → `sponsor_shown` issued; grant/`record_subscription_event` → `subscription_events` subscribed). New per-source LINKNI section in `admin_sponsors` of all 3 bots (krug TEXTS key `k_sponsory_linkni` ru+en); `sponsors_earned` map + finance revenue rows include `linkni`. Unsubscribe/return/penalty/available fields exist but stay 0 (Linkni has no unsubscribe concept, no balance API). `SLOTS` reduced to 1 — second button slot reserved for a future adapter.

## 2026-12-06
- **Linkni adapter + UI (all 3 bots)**: new `sponsors_core/adapters/linkni.py` — earning-link model (no issued tasks): `link_for(sub_code)` → `telegram.me/linknibot/app?startapp=x_{LINKNI_SELL_CODE=439tk}_{bot}_{slot}`, `fetch_events`/`subscribed_keys` via `GET go.linkni.me/api/subscriptions?code=&user_id=`, webhook `/sponsors/webhook/linkni` (bot attribution via `sub_code` prefix, `verify_webhook_signature` checks `sell_code` + optional `LINKNI_WEBHOOK_SECRET`).
- Reward: **every new `subscribed` event = full sponsor reward** (krug +2 views, hearts +1 attempt, miner +15 min via `add_mining_bonus`), dedup per event key in each bot's `subscription_stats` (`type='linkni'`, `action='completed'`). No cap — multiple subscribes per linkni visit all count.
- UI: linkni button appended at end of every sponsor keyboard (SLOTS=1; 2nd slot reserved for a future adapter) — krug `show_daily_tasks_sponsors` + piarflow:check remaining + ad message (`ad_sponsors_json` flow), hearts/miner `combined_sponsors_kb` + `sponsors_keyboard`. "No sponsors" state removed: krug sponsor tab and ad message render even with 0 regular sponsors (count includes +2 linkni slots); hearts/miner show linkni-only screen when no new pf sponsors.
- Checks: krug `piarflow:check`/`ad_sponsors:check` grant linkni rewards inline; hearts `_piarflow_check_inner`; miner `check_sponsors_background` (skipped on x2 like regular sponsors).
- Webhook statuses `not_subscribed`/`no_sponsors` → no penalty semantics (Linkni has no unsubscribe penalty).

## 2026-12-06
- **False sponsor penalties fixed**: webhook/manual `unsubscribed` events now apply a penalty ONLY if `user_subscriptions` shows a prior `status='subscribed'` for that (bot, user, url) — new `penalty.was_subscribed()`. Previously ANY `unsubscribed` event (flyer `abort` on never-completed tasks, stale offers, service glitches) instantly penalized users who never subscribed. Guards added in `webhooks._process`, `integration.handle_unsubscribe`, `integration.record_subscription_event` (checked BEFORE `record_event` overwrites status). Applies to all 3 bots. Note: already-active false penalties in `user_penalties` stay until the service confirms `subscribed`/`not_counted` — clean via SQL if needed.
- `flyer.issue_sponsors`: пропускает задания `task == "perform action"` — API-экшены без подписки (price=0, check_task вечно incomplete → зомби-линки вида api.flyerpartners.com/search, в браузере мертвы). Также отсекает не-http(s) ссылки.
- `botohub.issue_sponsors`: отсекает не-http(s) url (tg:// и пр. — в браузере/как url-кнопка бесполезны).
- Применяется ко всем 3 ботам (адаптеры общие). Ранее выданные мёртвые ссылки доживают через 72h not_counted TTL.

## 2026-11-24 (Ф0)
- Создано ядро `bots/sponsors_core/`: models.py (Sponsor, SubscriptionEvent), db.py (data/sponsors.db: services, sponsors, user_subscriptions, subscription_events; upsert_sponsor с дедупом по UNIQUE(source,url), record_event с апдейтом статуса), base.py (BaseAdapter: fetch_sponsors/poll_events/verify_subscription/get_stats/parse_webhook, issue_sponsors, check_subscriptions), webhooks.py (aiohttp на 8080, POST /sponsors/webhook/{service}, fast-ack + фоновая обработка, auto init_db), config.py (9 сервисов, ключи через env, WEBHOOK_PORT/BASE_URL), adapters/__init__.py (реестр).
- Адаптер `piarflow.py` — эталон: issue_sponsors(POST /sponsors), check_subscriptions(POST /sponsors/check), verify_subscription; ретраи с экспоненциальным бэкоффом, маппинг 403/404/429/502 → 'empty'.
- Health endpoint работает. Вебхук-эндпоинт отвечает (piarflow без вебхуков = unknown service, ожидаемо).
- Настроен транспорт: ngrok free static domain (plastic-mantra-bunkbed.ngrok-free.dev → localhost:8080), online. Переезд на VPS потом = смена WEBHOOK_BASE_URL в конфиге.

## 2026-11-24
- Создан проект. Спроектирована архитектура единого спонсорского ядра (sponsors_core) под два режима: свои боты (сейчас) и сервис MilkFlow (будущее).
- Зафиксирована экономика 30/70 независимо от источника (внешний сервис или собственные рекламодатели), выплата 70% по факту через API.
- Зафиксирована гибкая конфигурация источников: любой из 9 отключаем, вплоть до режима «только мои рекламодатели».
- own-спонсоры (гейты обязательной подписки) выведены за пределы ядра — остаются в own_sponsors.db.
- Кода пока нет — только документация. Планы: Ф0 ядро → Ф1 адаптеры → Ф2 пул → Ф3 hearts → Ф4 miner/krug → Ф5+ MilkFlow.

## Fix: own_core connection crash at bot startup
- `async with await _connect()` in sponsors_core/own.py crashed all 3 bots at startup: aiosqlite Connection thread starts on first await, and `async with` re-awaits it -> "threads can only be started once". Replaced all 29 sites with `_session()` asynccontextmanager (connect + PRAGMA + guaranteed close). Verified: init_dbs + load_all OK (3 own sponsors).

- feat(core): INFO-логи выдачи и проверки спонсоров в integration (per-service counts, status breakdown)

- feat(core): round-robin sponsor selection across services in get_sponsors_for_user (was strict adapter-order priority starving tail services)

- fix: hearts/krug had no logging.basicConfig — all INFO logs (incl. sponsors_core) were suppressed; added basicConfig+logger to both

- perf(miner,hearts): sponsor_penalty_loop slow lane — users with only not_counted/unsubscribed links checked every 15min instead of every cycle

- feat(sponsors): shared detect.check_links in core; miner/hearts detect_sponsor_violations use it; krug gains sponsor_verify_loop (was missing entirely — botohub/missed-webhook unsubscribes never penalized)

- fix(stats): unique_users now UNION of subscription_events + user_subscriptions (was undercounting — registry-only)

**2026-12-13: tasks — withdraw screen file_id templates + payout fid fix**
- Withdraw screen (`send_wd_screen`/`render_wd_bg`) now loads template via `_wd_screen_tpl` → local `wd_screen_{ucur}.jpg` or `TASKS_WD_SCREEN_FID_{STARS,USDT}` env file_id (was: stale local `wd_usdt.jpg`/`wd_stars.jpg` — wd_stars.jpg was actually the payout-channel image, wrong picture for stars withdraw)
- `WD_PAYOUT_FID` now falls back to `_WD_CARD_TPL` file_ids (stars/cryptobot/xrocket/gifts) — payout success photo + channel post now actually send a photo (env vars were empty)
- `.env`: added empty `TASKS_WD_SCREEN_FID_STARS`/`TASKS_WD_SCREEN_FID_USDT` — need real file_ids from user
- fix(tasks): stray `</b>` in gift_select/gift_extra texts caused "can't parse entities: Unexpected end tag" on edit_text
- perf(tasks): cache bot.me() globally, TTL-cache get_user_profile_photos (120s, was every render), JPEG q90→85/q92→88 for smaller uploads
- perf(tasks): parallelize main card (paid+msg_id+avatars+piggy in one gather), top screen (top_data+user+counts+avatar), piggy (user+event, merged ticket counts into 1 query), ref screen (per-level stats in gather); back_to_card reuses file_id for unchanged card image; added [perf] ticks to main/wd/top
- fix(tasks): after gift purchase return to withdraw screen instead of main menu (send_wd_screen gained do_answer flag)
- fix(tasks): gift_buy now returns to withdraw screen (send_wd_screen) instead of main menu; send_wd_screen accepts do_answer flag
- perf(tasks): skip edit_message_text entirely when content signature unchanged (_LAST_EDIT sig cache on back/top/piggy paths), in-memory file_id cache (_FID_MEM) instead of sqlite per send, paid_total_usd 30s TTL cache
- perf(tasks): all plain callback.answer() calls now fire-and-forget via _answer_soon (asyncio task) — removes ~100-200ms Telegram RTT from critical path of every handler
- perf(tasks): sponsor list cached per user 120s (_SPONSORS_CACHE), per-sponsor kind+price resolution parallelized via gather (was sequential get_chat/pricing calls)
