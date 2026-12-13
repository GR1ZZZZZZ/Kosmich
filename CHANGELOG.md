# MilkGram — Active Project

**2026-12-13: tasks — JPEG cards + perf logging**
- All 6 card renders (help/profile/main/top/piggy/wd) encode JPEG q90 instead of PNG: render_help_card 413ms→20ms, file 1.0MB→197KB; BufferedInputFile names .png→.jpg
- Added `_tick()` perf helper; timing logs in help_screen (db+me/avatar/render/edit), back_to_card (avatar/render/edit), profile_screen (avatar/render/edit), _render_task (pool/edit) under `[perf]` prefix

**2026-12-11: tasks — task text formatting + duplicate credit fix**
- `_TASK_KIND_TXT`: добавлены эмодзи 🚀/💼, перенос строки `<br><br>` после "Проверить", счетчик заданий `{count}`; используем `format(count=total)` в рендере
- `task_check`: защита от двойного начисления — перед уведомлением "Начислено" проверяем наличие записи в credits для этого url; если уже есть — показываем "Задание уже выполнено" вместо начисления


**2026-12-11: tasks — piggy results absolute coordinates layout**
- `render_piggy_results` (1280x720): абсолютные координаты всех элементов без относительных смещений; аватары: 1=(640,220,164), 2=(360,264,126), 3=(927,264,126), 4=(126,304,112), 5=(1166,304,112); имена: 1=(640,367,26px), 2=(360,386,22px), 3=(920,386,22px), 4=(124,394,17px), 5=(1158,394,18px); билеты: Y=437 для всех, X по центрам аватаров, 21px bold; призы: центрированы в своих боксах, 21px; нижняя панель — пул и билеты центрированы


**2026-12-11: tasks — piggy results font sizes and centering fix**
- `render_piggy_results` (1280x720): all prize/ticket fonts unified to 21px (places 4/5 were 10px); text centered in panels via minimal adjustments; star icon in bottom panel moved 30px below text; bottom tickets centered in panel


**2026-12-11: tasks — piggy results final visual fixes (v4)**
- `render_piggy_results` (1280x720): avatars 3:+1X/-1Y, 4:-3X, 5:-3X; tickets: 2:+2X, 3:+2X, 4:+3X/-1Y, 5:+3X/-1Y; prizes: 2:-9X/+2Y, 3:+8Y, 4:+8Y/-4X, 5:+2Y/-9X; bottom panel pool -20Y, star -25Y; tickets 115 +4X/-20Y
- `render_withdraw_card` (tasks): sum +8px right, -3px up from current

**2026-12-11: tasks — piggy results final visual fixes (v3)**
- `render_piggy_results` (1280x720): avatars 4:-3X/+4Y, 5:-3X/+3Y; 3: +2X/-2Y; name fonts: 2:-1, 3:-1, 4:-2, 5:-2; prize 1:-20X, star -4Y; prizes 3/4 stars -5Y, 1:-4Y; bottom panel pool -17Y; tickets 115 +4X/-17Y; fonts 2:-1, 3:-1, 4:-2, 5:-2
- `render_withdraw_card` (tasks): sum +8px right, -3px up from current

**2026-12-11: tasks — piggy results final visual fixes (v2)**
- `render_piggy_results` (1280x720): avatars 4:-3X/+4Y, 5:-3X/+3Y; 3: +2X/-2Y; name fonts: 2:-1, 3:-1, 4:-2, 5:-2; prize 1:-20X, star -4Y; prizes 3/4 stars -5Y, 1:-4Y; bottom panel pool -17Y; tickets 115 +4X/-17Y; fonts 2:-1, 3:-1, 4:-2, 5:-2
- `render_withdraw_card` (tasks): sum +5px right, -1px up from current

**2026-12-11: tasks/krug — edit-or-resend pattern for photos/videos + top percent fix**
- `_edit_or_resend` (tasks): try edit first, fallback to delete+send for rich messages with photos
- `_edit_or_resend_video` (krug): try edit video via cached file_id, fallback to delete+resend
- Circle viewing (krug): next circle tries edit video first, then resend; my circle view uses same pattern
- `_render_top` (tasks): top % now `my_subs / total_subs * 100` (was rank/total_users); card always shows place=1 with personal %
- `render_withdraw_card` (tasks): sum +5px right, -1px up from current
- `render_piggy_results` (1280x720): avatars (4:+14X, 5:-4X); tickets centered (1:0, 2:-6, 3:+30, 4:-32, 5:-13); prizes moved (1:+14, 2:+4, 3:+25, 4:-19, 5:+7) with star -5px for 1/3/4; prize fonts (4:-2pt)
- Bottom panel: prize pool group 15px down (center X=439), "/" divider preserved; total tickets 15px down, 90px right (center X=944), font 32pt
- `ref_screen`: empty lines after header & "На удержании", removed empty before link
- `task_skip`: circular, counter unchanged, linkni always counted
- `fmt_compact`: 4 decimals (fixes 0$)

**2026-12-11: tasks — top player percent fix + withdraw/piggy final fixes**
- `_render_top` (tasks): top % now `my_subs / total_subs * 100` (was rank/total_users); card always shows place=1 with personal %
- `render_withdraw_card` (tasks): sum +5px right, -1px up from current
- `render_piggy_results` (1280x720): avatars (4:+14X, 5:-4X); tickets centered (1:0, 2:-6, 3:+30, 4:-32, 5:-13); prizes moved (1:+14, 2:+4, 3:+25, 4:-19, 5:+7) with star -5px for 1/3/4; prize fonts (4:-2pt)
- Bottom panel: prize pool group 15px down (center X=439), "/" divider preserved; total tickets 15px down, 90px right (center X=944), font 32pt

**2026-12-11: tasks — piggy results final visual fixes**
- `render_piggy_results` (1280x720): avatars (4:+14X, 5:-4X); tickets centered (1:0, 2:-6, 3:+30, 4:-32, 5:-13); prizes moved (1:+14, 2:+4, 3:+25, 4:-19, 5:+7) with star -5px for 1/3/4; prize fonts (4:-2pt)
- Bottom panel: prize pool group 15px down (center X=439), "/" divider preserved; total tickets 15px down, 90px right (center X=944), font 32pt

**2026-12-11: tasks/krug/miner/hearts — massive visual/logic fixes + withdraw/piggy fine-tuning**
- `render_withdraw_card` (tasks): all 4 formats — amount 30% smaller (70pt USDT, 66pt stars/gifts), +16px down (was +13), +2px right; USDT word same size green; stars/gifts star icon 15% bigger (80px); amount white
- `render_piggy_results` (1280x720): avatar centers (1:-109, 2:0, 3:-40X/+4Y, 4:+120X/-7Y, 5:+3Y); names (1:+42, 2:-12, 3:+31, 4:-54, 5:-2); prize fonts (1:-1, 3:-2, 4:-1); prize positions: 1: star -6px; 2: no change; 3: +8X, star -6px; 4: -10X, star -6px; 5: no change
- Bottom panel: prize pool group +52px right (center X=439), 13px down, "/" divider; total tickets 93px right (center X=944), 13px down, font 32pt
- `render_withdraw_card`: amount 30% smaller, +3px down, +2px right for all 4 formats; USDT word same size green; stars/gifts star 15% bigger
- `piggy_screen`: USDT tickets/date render fixed
- `fmt_compact`: 4 decimals (fixes 0$)
- `ref_screen`: empty lines after header & "На удержании", removed empty before link
- `task_skip`: circular, counter unchanged, linkni always counted
- `feed_ad_due` (krug): ad every 3 views from 3; 1hr ad-free after ad-subscribe + 3-view grace
- `run_weekly_top_prize_miner`: stars as int
- `hearts`: stars as int

**2026-12-11: tasks — piggy results layout, withdraw card, ref screen, tasks counter, avatar 5 fix, withdraw amount colors**
- Piggy results (1280x720): avatar centers corrected (1:+109, 2:-39, 4:-39, 5:-10); name offsets (1:-43, 2:+6, 4:+36, 5:-13); tickets 4 +10px; prize 4 +15px; prize pool values group +37px centered under "Призовой фонд"; total tickets 115 +99px centered under "Всего билетов"; $ and star amounts now white
- `render_withdraw_card`: sum font -12px for all methods (103pt USDT, 100pt stars/gifts); stars/gifts sum +13px down (was +10), USDT +10px down; amount white for all; "USDT" green; star icon 60px (was 50)
- Ref screen: removed empty line between photo and "Реферальная ферма" header
- Tasks screen: "Всего заданий" always counts linkni as +1; no subtraction when linkni is last
- `fmt_compact` kept at 4 decimals (fixes 0$ display)

**2026-12-11: tasks — payout int stars, ref level duplicate, fmt_compact regression, flyer price**
- Reverted `fmt_compact` to 4-decimal formatting (my 2-decimal change showed 0$ in buttons/tasks)
- `render_withdraw_card`: stars/gifts payout is int, no `.2f`, font -12px, 10px lower, star icon right of the sum on the same height
- `render_withdraw_card`: USDT (cryptobot/xrocket) payout moved 10px lower; USDT sum and "$" are white
- Piggy results: stars prize int, single draw call (double-draw removed), star icon aligned to text height
- Names: `_normalize_name_for_renders` folds decorative Unicode letters, strips emoji/@, empty -> «Аноним» (no square glyphs)
- Ref screen: removed nested `<b>` inside `<details>` that duplicated the last level row
- Piggy results places: avatar 2 +40px, avatar 4 -40px; names offsets on places 1/2/3/4/5; tickets 4 +8px; prize 2 +15px & -3px font; prize 4 +13px
- pricing: fixed fallback reward for flyer/piarflow/tgrass/mgram (FLYER_PAY_PER_SUB_RUB etc.) — tasks showed 0 stars

**2026-12-10: tasks — piggy results visual fixes**
- Fixed place layout: 1st center (640, 220), 2nd/3rd sides (320/960, 267), 4th/5th edges (100/1180, 305)
- Fixed badge sizes: 1st place has largest badges, decreasing toward 5th place
- Fixed star/USDT icon alignment: icons now aligned by text height
- Increased USD font size by 1.2x from prize_font
- Made prize amounts white, USD symbol white; prize pool USD in green
- Fixed prize pool text: removed 17px/40px offsets, USD green with stars white/icon
- Fixed total tickets position: aligned to base coordinates (824, 579)
- Fixed _clean_name for winner names: removes @-words from display
- Added _normalize_name_for_renders for glyph validation, replaces invalid chars with square
- Stars prize: display as int (not float), 12px left shift, 10px down, smaller font
- Bottom stars: int display, 12px right shift, 10px down, smaller font/icon**

**2026-12-10: tasks — float rounding consistency fixes**
- Fixed `_floor_stars` and `_floor_usd` in `render_piggy_card` for stars pool display (line 3885-3886)
- Fixed `fmt_compact` to use floor rounding for USDT and Stars (line 511-514)
- Ensured all image rendering functions use floor rounding: `generate_user_card`, `render_card`, `render_withdraw_card`, `render_wd_bg`, `render_piggy_card`

**2026-12-10: tasks — gifts withdrawal system fixes**
- Fixed missing gift_select_10 button in gift_select keyboard
- Added primary style highlighting for selected gifts in all 3 rows
- Added success style to "Purchase gift" button
- Added emoji_fb[10] to match 12 gifts
- Fixed gift_extra to use correct index mapping for primary highlighting
- Added <b> tags to all user-facing text in gift selection
- Fixed gift_buy callback_data format for consistency

**2026-12-10: tasks — piggy results order fixes**
- Fixed place order: 1st place now shows first winner, 2nd shows 2nd winner, etc.
- Fixed username display: now renders first_name instead of @username
- Fixed currency symbol: now displays "$" instead of "usdt"
- Fixed currency position: amounts now positioned 5px lower after the number
- Fixed profile padding: removed extra 15px gap between photo and profile text

**2026-12-10: tasks — piggy rich emoji fix**
- Fixed premium number emoji IDs for place badges in rich announcements
- Used keycap emoji format for place numbers

**2026-12-10: tasks — withdraw card position fixes**
- Amount positioned 55px lower (was too high)
- Time formatted DD.MM.YY with " по МСК" suffix
- User/bot avatar glow+ring accents applied correctly
- Names and usernames positioned correctly

**2026-12-08: cas — ref program + top in viewer currency**
- Ref program screens (ref_program/text/back, withdraw_ref_balance): ref balance, total earned, Вывести button — fmt_cash.
- Top players: render_top_text ucur param; turnover/max_win sorts show viewer currency.
- REMAINING: keno $ cluster, collector channel posts, slots picker _fmt_slots, deposit/withdraw flow texts — see PROJECTS/cas/CURRENCY.md.

**2026-12-08: cas — stats/bonus/ref/jackpot/wager in Stars**
- Wager-limit screens, stats (back1, show_stats_no_buttons, build_my_stats_text, my_stats_callback, game-history detail), jackpot (pool/turnover/chance + emoji), bonus keyboards/texts, ref bonus text — all render in viewer currency via fmt_cash/user_currency.
- REMAINING: ref program main screen, top players, channel-post `$` literals (~9925/10748/11224/12011), deposit/withdraw flow texts, misc — see PROJECTS/cas/CURRENCY.md.

**2026-12-08: cas — in-game displays in Stars**
- All session-game texts (mines, tower, jaba, keno, slots pickers, collector, twist, cancel-game notices) now render bet/win/balance in player currency: `_fa(v)` -> `_amt_disp(v, data)` (reads ucur/use_shrx/use_funs from FSM state), `_cur_emoji_sfx` -> `_cur_emoji_sfx_ucur`.
- render_collector_text + create_tower_after_bet/create_mine_keyboard convert labels when cur_sfx is stars; _amt_row and dice/jaba/slots amount screens show ⭐ presets, min/max, balance.
- XP and SHARX/FUNS amounts intentionally untouched. Games without ucur in FSM fall back to usdt (no regression).
- REMAINING: non-game screens — stats/profile stats, bonuses, ref program, top, jackpot, withdraw/deposit flow texts, channel posts — see PROJECTS/cas/CURRENCY.md.

**2026-12-08: cas — text-command bets in Stars**
- New `resolve_bet_amount` helper: stars users' text bets ("куб 10 меньше", "мин 5 3", slot custom input) are validated in ⭐ and converted x0.015 to USD; usdt path delegates to check_bet_range.
- Applied to ALL text game handlers: dice, football, basketball, bowling, darts, russianroulette, fishing, twist, collector, slots (text + custom amount input), keno (reordered: convert before balance check), mines, tower.
- shrx/funs prefixed commands stay in their currencies.
- REMAINING: ~50 in-game session display spots (mines/tower/jaba/keno) still show USD numbers, stats/bonus/ref/top/jackpot/withdraw texts — see PROJECTS/cas/CURRENCY.md.

**2026-12-08: cas — bets in Stars + core game displays**
- Custom bet input: stars users enter ⭐, validated in ⭐ (min 6.67 / max 13333), converted x0.015 to USD internally.
- Bet menus (build_bet_menu + football/basketball/bowling/darts): buttons/min/max/balance show ⭐ for stars users; callback_data stays USD — zero logic risk.
- play_core: all instant-game bet/profit/balance texts render in player currency via `_disp()`.
- Session games: ucur stored in FSM state; mines/tower start texts+keyboards + render_tower_keyboard converted; helpers `_cur_emoji_sfx_ucur`, `_amt_disp`.
- REMAINING: text-command bet parsing ("мины 10 3"), ~50 in-game session display spots, stats/bonus/ref/top/jackpot/channel/withdraw texts — see PROJECTS/cas/CURRENCY.md.

**2026-12-08: cas — currency selection foundation (Stars/USDT)**
- `users.currency` migration (existing -> 'usdt', new -> picker at /start and menu).
- Helpers: USD_PER_STAR=0.015 (env), fmt_cash, user_currency, currency_gate, picker keyboard + set_currency callbacks; settings "Валюта" toggle.
- Unified star rate: EXCHANGE_RATE and STARS_TO_USD_RATE now = USD_PER_STAR (was 0.010/0.020 — removes deposit/withdraw arb).
- Gates: Stars deposit/withdraw require 'stars' currency; CryptoBot/xRocket deposit/withdraw require 'usdt' — alert to switch otherwise. SBP/direct remain stubs.
- Converted displays: main menu captions (cmd_start/reply_menu/back/backk) balance+turnover, profile caption.
- REMAINING: see PROJECTS/cas/CURRENCY.md — stats, bonuses, ref, top, jackpot, game bets/results, channel posts, withdraw/deposit flow texts still show USD.

**2026-12-08: miner — currency polish**
- Help: "Валюта" moved to its own keyboard row; global stats (намайнено/выведено звёзд, всего и за 24ч) now render in the viewer's currency.
- USDT amounts now use the USDT custom emoji (5406841020769936275) instead of "$" everywhere: fmt_usd, speed, ref bonus, top bonus, withdraw flows, admin $-equivalents.

**2026-12-08: miner — CryptoBot/xRocket withdrawal methods (cas-style flow)**
- "Вывод" now opens a method picker: row "Звезды" (existing fragment.com flow, incl. @username check moved into `withdraw_stars`), then one row "CryptoBot" + "xRocket" (icons from cas.py: 5361914370068613491 / 5415897719522744378).
- Crypto flow: enter amount in $ (min $0.75 / max $150 ≈ 50–10000⭐ at USD_PER_STAR) → confirm screen with ⭐ equivalent and post-withdraw balance → balance deducted in stars → admin gets notification (method, $ amount, stats) with Одобрить/Отклонить.
- Admin Одобрить → admin FSM `admin_waiting_link` → admin sends check link → admin message updated, user gets "Активировать чек" URL button; `add_user_withdrawal` + `total_gifts_cost` recorded on approval. Отклонить → stars refunded + user notified.
- Pending crypto requests kept in `crypto_withdrawals` dict (in-memory, like cas `withdraw_requests`).
- Stars-withdraw admin text now shows $ equivalents for balance/requested amount.

**2026-12-08: miner — dual currency Stars/USDT display**
- `users.currency` column (migration; existing users → 'stars', new users NULL → onboarding picker). Balance stays stored in stars internally; all user-facing amounts render via `fmt_money`/`fmt_speed_str`/`fmt_ref_bonus` at 1⭐=$0.015 (`USD_PER_STAR` env override).
- Onboarding: `/start` for currency-less users shows picker (custom emoji ids 4981394750272701660/5258503720928288433, buttons Звезды/USDT with premium icons) instead of main menu; old picker deleted via `active_message_id` loop until chosen. `set_currency_*` callback renders the stopped-miner screen.
- Help screen: new "Валюта" button (icon = current currency) → `toggle_currency` flips stars/usdt and re-renders help.
- Converted all user-facing balance/speed/ref-bonus displays (start, refresh, miner menu variants, wallet, deposit/withdraw balance lines, promo backs, mining_loop expiry). Referrer notifications use the referrer's currency. Withdraw/deposit amounts stay stars-denominated (payout rail is stars via fragment.com).
- Top: `earn` values and weekly-bonus rewards render in the viewer's currency (`_format_top_value_miner`/`_format_bonus_miner`/`_format_leaderboard_miner` ucur param). Weekly prize channel post + winner DMs show each winner's own currency.
- Admin screens (check-user, admin tops, manual payouts) intentionally remain in stars.

**2026-12-08: miner — missing completed_count column crashed referral bonus flow**
- `start_miner` referral bonus UPDATEs referenced `completed_count`, which was never created/migrated in miner's `users` → OperationalError on every referral miner start (bonus + notification aborted). Added to startup ALTER migration.

**2026-12-08: Admin check-user — sponsor stats as rich tables, all services listed (3 bots)**
- `format_subscription_stats_block` (hearts) / `_async` (miner): plain bold block → `<table>` sections via `_adm_row`/`_adm_sec`; per-service list now shows ALL configured services (incl. zeros) sorted by count desc, names from `sponsors_core.config.SERVICES`.
- miner `process_check_user`: added the sponsor stats block (was missing entirely).
- krug `process_check_user`: new bilingual sponsors section appended to profile (uses `user_sponsor_stats("krug")` + new TEXTS keys `k_otpisok`, `k_aktivnyh_shtrafov`, `k_po_servisam` ru/en).

**2026-12-08: hearts — restored missing count_earned_stars (admin check-user crash)**
- Function was accidentally removed in 84003b1 while 4 call sites remained → NameError on "Проверить юзера", invite stats, admin user stats, withdrawal admin text. Restored returning `users.ref_earned` (current referral earnings counter).

**2026-12-08: miner admin "Топ по заработку" crash — no such column promo_stars**
- Query referenced `u.promo_stars`, which doesn't exist in miner's `users` (promo stars live in `used_promo_codes`+`promo_codes`). Replaced with per-user subquery summing `type='stars'` promo amounts; WHERE updated accordingly. hearts has a real `promo_stars` column — unaffected.

**2026-12-08: Admin "Топ по рефам" in miner — rank by activated referrals**
- `referals` counts raw invite-link registrations (no activity check), `ref_earned` counts miner-start reward events — sorting by `ref_earned` made dead-invite farmers outrank real recruiters. Now ranks by activated referrals (`miner_activations >= 1`, same metric as user-facing top) and shows `N акт / M инв`.

**2026-12-08: Admin "Топ по майнингу" — duplicate users fixed (miner)**
- `admin_tops_miner_callback` selected raw `mining_history` rows ordered by `mined_stars` — one row per mining session, so heavy miners filled the top with themselves. Now `GROUP BY user_id` + `SUM(mined_stars)`.

**2026-12-08: Admin buttons — default emojis stripped, premium icons kept (all 3 bots)**
- All admin-panel `InlineKeyboardButton` labels no longer carry a text emoji ("📊 Статистика" → "Статистика"); `icon_custom_emoji_id` premium icons untouched. Covers admin_* handlers, ADMIN_ID-gated FSM/process functions, and admin-callback buttons in helpers.
- hearts/miner: literal `text="..."` emoji prefixes removed (~123 calls). krug: `text=TEXTS[lang][...]` wrapped in new `_adm_btn()` helper that strips the leading emoji at render time (~169 calls) — TEXTS values themselves unchanged so user-facing screens keep their emojis.
- Icon-only buttons (e.g. "🗑") left as-is.

**2026-12-08: TGrass fake_subscriber — penalties stopped at the source + DB cleanup**
- Data showed 63/72 tgrass unsubscribes had `reason="fake_subscriber"` (TGrass anti-fraud: subscription unverified on their side → they send `unsubscribed`). Users never actually left — every fake flag became a penalty.
- `tgrass.parse_webhook`: unsubscribed events with `reason` present and != `"unsubscribed"` are now skipped entirely — no event, no penalty, stats unaffected.
- `bots/clean_tgrass_fake.py` (one-off, keeps .bak_* backups): cleared 42 active core `user_penalties` matching fake_subscriber events; cleaned `unsubscribed_links`/`sponsor_penalty_notified` in krug/miner/hearts users.db. 5 real-unsubscribe penalties kept (reason='unsubscribed').

**2026-12-07: TGrass duplicate-offer flood — root cause of 20+ button penalties**
- Root cause: TGrass `/tasks` re-serves the same offer with a NEW `of_id` in the track link each call → every issue created a new `sponsors`/`user_subscriptions` row (one krug user had 398 'issued' tgrass rows; ~10 real offers × dozens of of_id variants). One unsubscribe webhook resolved `tb_id` → up to 20 urls (LIMIT 20) → 20 penalty rows/buttons for a single channel.
- `tgrass.issue_sponsors`: dedup by `tb_id` (parsed from link, fallback `offer_id`) against ALL prior `user_subscriptions` rows for (user, bot) — any status blocks re-issue; also dedups within the batch.
- `tgrass.check_subscriptions`: groups urls by `offer_id` — one `/check` call per offer instead of per url (was ~20× API spam per check).
- `tgrass.parse_webhook`: resolved urls now JOIN `user_subscriptions` — only links actually issued to this user count; filtered by `bot_name` when known (`_bot_name` injected into payload in `webhooks._process` before parse and in `integration.handle_unsubscribe`). Stops cross-bot phantom events and shrinks fan-out to real issued links.
- `penalty.canon_url()`: strips `of_id` param; `build_penalty_keyboard` in all 3 bots dedups `unsubscribed_links` by canonical url — existing penalties show 1 button per offer instead of 20+.
- Legacy dup rows remain in DB (stats may show inflated counts until resubscribe clears them); new duplicates can't form.

**2026-12-03: hearts — referral throws exploit fixed (massive over-grant)**
- `throws_to_give = total_games // 10` granted the FULL accumulated amount on every referral game instead of the delta since last grant — sum over t=10..N of floor(t/10) ≈ N²/20 throws (one ref with ~30 counted games → ~45 free throws).
- New `users.ref_throws_granted` column tracks already-granted throws; now grants only `total//10 - granted` delta and stores the new watermark. The one-time +1 throw at 3 referral games is unchanged.
- miner has no equivalent logic; krug unaffected.

**2026-10-04: krug — own-sponsor gate added to next_circle**
- `next_circle_callback` had no subscription check (docstring even said "without subscription check") — users could bypass the own-channel requirement by spamming the "next circle" button after the first gated view.
- Now runs the same `sponsor_gate.check` as `view_circles`: penalty screen first, then subscribe prompt if `own_ok` is false.

**2026-10-04: krug — SharkW1nNews removed from required own-sponsors (hearts/miner keep it)**
- `own_sponsors.db` is shared across bots; `krug.load_own_sponsors` now filters `OWN_EXCLUDED_URLS = {"https://t.me/SharkW1nNews"}` when building `OWN_CHANNELS` — gate checks, subscribe screens and penalty UI in krug no longer require it. hearts/miner load the same table unfiltered.

**2026-10-04: Sponsor link TTL — zombie tasks expire after 72h**
- Flyer "perform action" tasks (api.flyerpartners.com/search?sign=...) stay `incomplete` in `/check_task` forever — verified live: signature returns `incomplete` days after issue, `get_tasks` no longer lists it. Adapter skipped `incomplete` → link stayed `issued` in pending forever.
- `sponsors_core/integration.check_user_subscriptions`: `user_subscriptions` rows still `issued` with `updated_at > 72h` now get `not_counted` injected into the result (only for urls actually being checked and silent from adapters). Bots treat `not_counted` as dead — drop from pending/checks/penalty UI; `not_counted→subscribed` promotion still allows late confirmation.
- Log breakdown shows expiries under `ttl:{'not_counted': N}`.

**2026-12-03: krug task stats — single-line emoji format, fixed literal \n\n bug**
- Per-task row now one line: `✅ name — +N👁 🎯target · done✅ · users👤 · viewsGranted🎁` (all-time stats; views granted = `SUM(reward_views)` per task).
- Removed pool/conversion jargon entirely.
- Fixed `'\\n\\n'.join` literal-backslash bug between sections (stats tab AND config tab) — was printing `\n\n` as text.

**2026-12-03: krug admin task stats — dropped 24h/7d, added real conversion metric**
- Per-task line now: `name — +N👁, цель T` / `выполнено A раз · юзеров U · конверсия C% (в пулах: P)`.
- Conversion = unique completers (30d) / unique users whose `daily_tasks.task_pool_json` contained the task (30d) — actual "did users who saw the task do it" rate, not the old meaningless completions/users ratio.

**2026-12-03: krug admin "Задания: Статистика" — readable per-task stats**
- Replaced cryptic `T:x R:y 24h:.. 7d:.. ∞:.. C:%` rows with two-line format: `✅ name — +N👁, цель T` + `сегодня D · 7 дней W · всего A · юзеров U` (bilingual via `k_st_target`/`k_st_line`).
- Dropped meaningless conversion % (completions/users could exceed 100%); shows unique users (30d) instead. Reward shown as plain `+N👁` since all task rewards are views now.

**2026-12-03: krug admin "Топ-30: Задания" reworked — real task/user tops with reward totals**
- Old screen showed only user completion counts + raw category keys (`donation`, `hard`...). Now three sections: **Топ заданий** (task name from `task_configs.display_name`, `special_all` labeled, count + total reward granted), **Топ юзеров** (name link, count + reward), **Категории за 24ч** with localized labels (Донаты/Сложные/Средние/Лёгкие/Особые).
- New TEXTS keys (ru+en): `k_top_zadaniy_p0`, `k_top_yuzerov_p0`, `k_cat_{donation,hard,medium,easy,special}`, `k_task_special_all`; `k_b_p0_top_5` extended to 3 sections.

**2026-12-03: krug daily tasks — all rewards now grant views, only special_all grants coins**
- `check_task_progress` previously granted `reward_coins` to `coins_balance` for non-view tasks (like/ref/sponsor/topup/buy) while the UI always displayed rewards with the circle (views) emoji — looked like "views promised, coins paid".
- Now every daily task grants `views_balance += task["reward"]`; `daily_task_completions` records `reward_views=reward, reward_coins=0`. `special_all` (all 5 tasks done) still grants 10-30 coins as before.
- `krug_users.db task_configs`: migrated 18 rows — `reward_views = reward_coins, reward_coins = 0` (like_2→2 views, sponsor_5→10 views, ref_5→40 views, etc.). Today's already-generated `daily_tasks` pools keep old JSON but grant via `task["reward"]` → views anyway.

**2026-12-03: Sponsor stats audit — fixed tgrass/trafsly/piarflow webhook url mismatches**
- Data audit of `sponsors.db` found events with `sponsor_id=NULL` (url in events didn't match `sponsors.url` → `user_subscriptions` never updated → stats undercounted subs): tgrass 28 events, trafsly 8, piarflow 7.
- `adapters/tgrass.py` `parse_webhook`: `offer_link` is the resolved t.me URL while `sponsors.url` is the `api-tgrass.space/track?...&tb_id={offer_id}&tg_user_id={uid}` link. Now resolves canonical urls via `tb_id`+`tg_user_id` LIKE match (emits one event per matching sponsor row — same offer_id can have multiple `of_id` rows); falls back to `offer_link`.
- `adapters/trafsly.py` `parse_webhook` (prev commit `b92ddea`): resolves canonical url via `ext_id=ads_id`.
- `adapters/piarflow.py` `parse_webhook`: skips dashboard test webhooks (`test` flag or `offer_link == https://t.me/test`, user_ids 12345/123456) — they were recorded as real `unsubscribed` events.
- `adapters/tgrass.py` `parse_webhook`: unsubscribe webhooks carry no `offer_id` — now recovered via `offer_link → offer_id` lookup in past `subscribed` events (`raw_json.offer_link`).
- Backfilled `sponsors.db`: 19 tgrass subscribed + 9 tgrass unsubscribed + 8 trafsly subscribed events got `sponsor_id` and `user_subscriptions` statuses (trafsly via `ads_id→ext_id`, tgrass via `tb_id`+`tg_user_id`; unsubscribed via `offer_link→offer_id` map). Remaining NULL `sponsor_id`: 7 piarflow test events (fake user_ids, harmless).
- Verified remaining adapters emit stored-url form: mgram (`task.link`), traffy (resolves via `ext_id=task_id`), flyer (`links[0]`/`data.link`), botohub (no webhooks, polling only).
- Known remaining risk (unchanged): botohub `completed=false → unsubscribed` polling mapping; traffy `retention unsubscribed` webhook still applies penalty.

**2026-12-03: Fixed random sponsor penalties — mgram task.refunded is NOT an unsubscribe**
- Root cause found via sponsors.db `user_penalties`/`subscription_events`: all hearts penalties for admin were webhook events — 6× `mgram task.refunded` + 1× `traffy retention unsubscribed` on 2026-12-02 ~06:16-06:37. mgram refunds arrive in batches minutes after `task.completed` (advertiser-side returns), not after the 72h hold — they do NOT mean the user unsubscribed.
- `adapters/mgram.py`: webhook `task.refunded` now records neutral `action="refunded"` event (no `apply_penalty`); `check_subscriptions` no longer maps `refunded`→`unsubscribed`.
- Remaining possible penalty source: `traffy` retention `unsubscribed` webhook (hold-end check) — left as is pending recurrence.

**2026-11-26: Sponsors stats "Выдано 0" fix + per-source check logging**
- `sponsors_core/integration.py`: `get_sponsors_for_user` now accepts `surface` param (default `"pool"`) and calls `db.record_shown` for each shown sponsor — `sponsor_shown` was never written for pool issues, so "Выдано" was 0 in hearts/miner (krug already logged `tab`/`ad` surfaces).
- krug.py `_fetch_sponsor_pool` passes `surface=None` — pool fetch is not a display; krug keeps its own `tab`/`ad` records (no double counting).
- `check_user_subscriptions` log now includes per-source status breakdown (`piarflow:{...} botohub:{...}`) to identify which adapter flaps subscribed→unsubscribed (source of random penalties in hearts).

**2026-11-26: Fixed PIARFLOW stats always zero in admin panels (all 3 bots)**
- Root cause: PiarFlow Factory API returns nested payloads (`{"status":"ok","bot":{...}}`, `{"balance":{...},"totals":{...}}`); code read `sold_subs`/`earned`/`available_to_withdraw` from the top level → None → 0. API and token are fine (checked with curl directly and via the SOCKS5 proxy).
- Fix: `sponsors_core/integration.py` unwraps `bot`, `balance`, `totals`; `stats.py` exposes `earned_all_time` (account-wide, not used per bot). Finance panels in hearts/miner/krug take per-bot `earned` via `piarflow_metrics` instead of `get_full_stats()` (account-wide total sums all 3 bots).
- `sponsors_core/config.py`: `.env` path `parents[3]` → `parents[2]` (pointed to `C:\python`, not the project root; harmless while bots load `.env` first).
- miner.py: promo `amount` for type `mining` is seconds → "Выдано времени" now HH:MM:SS via `format_duration` (was labeled as minutes).
- Verified with the repo `.venv` interpreter (`bots/.venv/Scripts/python.exe`, Python 3.13.0) on saved API responses: miner sold_subs 1624, counted 1366, earned 1793.53, available 1.05. Note: plain `python` on PATH is a 0-byte shim, so `python -m py_compile` was a silent no-op in earlier checks.

**2026-11-26: Overview finance + promo blocks (hearts, miner)**
- hearts.py: Статистика finance block now includes Пополнения (profit = deposits + PIARFLOW - withdrawals); added 🎟 ПРОМОКОДЫ block to Контент (Активных, Использований, Выдано звезд, Выдано попыток)
- miner.py: Контент promo block expanded with Выдано звезд and Выдано времени (mining minutes from used codes); removed 📬 ОЧЕРЕДЬ block

**2026-11-25: Reworked admin finance UI in hearts.py and miner.py (krug-style)**
- "Финансы" button now shows 3 sections like krug: 💳 Доход (Пополнения + PIARFLOW заработок, Итого), 💸 Расход (Выводы, Итого), 💰 Прибыль (Итого = доход - расход). Removed misleading rows (Выигрыши, Майнинг, Топ награды, Промокоды, "Общий заработок")
- "Статистика" overview finance block reduced to 3 lines: Заработано (PIARFLOW), Выведено, Чистая прибыль

**2026-11-25: Fixed PiarFlow API integration - PIARFLOW_API_TOKEN not loading**
- Root cause: `python-dotenv` not installed, so `.env` variables never loaded
- Fix: Added fallback `.env` parser in `bots/sponsors_core/config.py` (no external deps)
- Fix: Added same fallback loader to all three bots (krug.py, miner.py, hearts.py)
- Result: `PIARFLOW_API_TOKEN` now loads, `get_bot_stats()` returns real data
- Impact: `pf_sold_subs`, `pf_earned`, `pf_available` now show correct values

**2026-11-25: Unified PIARFLOW stats format across all admin panels**
- Fixed hearts.py:8665-8672 — corrected labels to match user format: "Продано подписок", "Выдано подписок", "Уникальных юзеров", "Заработано", "Доступно к выводу", "Подписок (24ч)"
- Fixed miner.py:9871-9877 — added missing "Уникальных юзеров" row with pf_unique
- Fixed krug.py:10241-10245 — added "Заработано" row, changed "Выдано спонсоров" to "Выдано подписок"
- All three bots now use consistent PIARFLOW stats format

## Made Changes (miner.py, krug.py, hearts.py) — SponsorIntegration

**2026-11-25: Fixed finance profit calculations to show owner's profit, not user winnings**
- Changed formula in all 3 bots: owner_profit = deposits + PIARFLOW_earned - withdrawals
- hearts.py: both admin_finance callbacks now show "Доход" = replenishment + PIARFLOW, "Расход" = withdrawal, "Чистая прибыль" = difference
- miner.py: admin_finance shows "Доход" = topup + piarflow_earned, "Расход" = withdrawal, "Чистая прибыль" = difference (removed "Общий заработок" that showed user winnings)
- krug.py: admin_finance shows "Доход" = deposits + PIARFLOW, "Расход" = выводы only (removed author payouts from expenses), "Чистая прибыль" = difference

## Made Changes (miner.py, krug.py, hearts.py) — SponsorIntegration
**2026-11-24: Unified sponsor system across all bots**
1. **Created `bots/sponsors_core/` package** — models, DB, base adapter, config, webhooks, PiarFlow adapter, integration layer
2. **SponsorIntegration class** — single entry point for bots: `get_sponsors_for_user()`, `check_user_subscriptions()`, `get_full_stats()`, `handle_unsubscribe()`, `startup()`, `shutdown()`
3. **PiarFlow adapter (эталон)** — issue_sponsors, check_subscriptions, verify_subscription, get_bot_stats, get_balance, webhook parsing
4. **hearts.py: Full integration** — import, instance, startup/shutdown, replaced direct PiarFlow calls, /stats uses get_full_stats()
5. **miner.py: Full integration** — import, instance (bot_name='miner', piarflow_bot_id=8660441666), startup/shutdown, replaced all piarflow_request/check_piarflow_subscriptions calls with sponsor_integration
6. **krug.py: Full integration** — import, instance (bot_name='krug', piarflow_bot_id=9276346814), startup/shutdown, replaced piarflow_request/get_piarflow_sponsors/get_piarflow_ad_sponsors/check_piarflow_subscriptions with sponsor_integration wrappers
7. **fetch_piarflow_sponsor_stats** — switched to PIARFLOW_API_TOKEN (user-level Factory API) instead of bot API key
8. **Config cleanup** — removed local piarflow_session, PIARFLOW_API_URL/KEY constants (now in sponsors_core/config.py)
9. **Backward-compatible wrappers** — kept get_piarflow_sponsors/get_piarflow_ad_sponsors/check_piarflow_subscriptions for existing call sites
10. **SSL/Proxy fix** — PiarFlowAdapter now uses SOCKS5 proxy via aiohttp_socks.ProxyConnector with `ssl=False`. Added proxy parameter to SponsorIntegration, passed PROXY_URL from all three bots. Fixes SSL DECRYPTION_FAILED_OR_BAD_RECORD_MAC errors when using proxy.
11. **Removed unused global sessions** — hearts.py/miner.py: removed `session = aiohttp.ClientSession()` in on_startup/on_shutdown (conflicted with aiogram's AiohttpSession). Adapter sessions managed by SponsorIntegration.shutdown().
12. **Single webhook server** — Removed duplicate webhook server startup from miner.py and krug.py (they were all binding to port 8080). Webhook server now runs only in hearts.py. All three bots share SponsorIntegration which handles webhook events.

## Made Changes (hearts.py) — Full Admin Panel (krug-style)
**2026-11-24: Complete admin panel rewrite**
1. **AdminStates FSM** — broadcast, ban_user, check_user, user_transactions states
2. **/stats command** — entry point with inline keyboard menu (Statistics, Users, Content, Referrals, Finance, Tops, Moderation, Sponsors) — replaced old /admin and old text-based /stats
3. **Krug-style pre-formatted tables** — fmt_row/fmt_section helpers with monospace <pre> blocks, perfect alignment in Telegram
4. **Daily snapshots worker** — hourly background task recording metrics for delta calculations (+N/-N indicators)
5. **admin_overview** — users (total, 24h, 30d, refs, conversion), finances (topups, withdrawals, wins, losses, profit), throws (free/default/premium/NFT/NFT Premium), profile bonus, promo codes, PIARFLOW balance (earned, available, all-time, withdrawn), subscriptions (PIARFLOW + OWN with subscribed/completed/issued/unsubscribed/returned/not_counted/active breakdown)
6. **admin_users / admin_check** — detailed user profile with balance, throws, referrals, finances, subscription block (reuse format_subscription_stats_block)
7. **admin_content** — throws activity, gift wins, top rewards
8. **admin_refs** — total invited, completed, conversion %, earned, ROI/invite, top 30 referrers by earned
9. **admin_finance** — all-time finances table + PIARFLOW balance
10. **admin_tops** — sub-menu with games, tasks, refs, earnings (each with top 30 leaderboards)
11. **admin_moderation** — check user, broadcast (with media support), promo codes
12. **admin_sponsors** — OWN (enabled/disabled/check_required, subs/views/unique/24h) + PIARFLOW (balance + subs/views/unique/not_counted/unsub/24h) using sponsor_integration.get_full_stats()
13. **admin_broadcast** — HTML + media (photo/video/animation/document/voice/audio) with rate limiting
14. **admin_promo** — list all promo codes with status, create new (type: stars/throws, amount, max_uses)
15. **Health indicators** — referral conversion (🟢/🟡/🔴)
16. **edit_active_message helper** — handles photo→text transitions, updates active_msg_id in DB
17. **Close message handler** — deletes admin message
18. **All stats from PiarFlow API** via SponsorIntegration — no more partial/local-only data
19. **Removed old text-based /stats command** — replaced with full interactive admin panel

## Made Changes (krug.py) — Author Profile System
1. **Multi-step author profile creation via FSM**: Photo → Description → Gender → Circle Price → DM Price → Confirmation → Admin moderation
2. **Admin moderation system**: Approve/Reject/Revise buttons for profile applications with photo, description, prices, user stats
3. **Circle approval system**: Admins approve/reject author circles; approved circles added to pool with file_id storage
4. **Like/Dislike system for circles**: Users can like/dislike circles; counters stored per circle and aggregated in author profile
5. **Language selection (RU/EN) at first start**: Persisted in database
6. **Mandatory channel subscription check**: Before using bot features
7. **Referral system**: Users earn 5 coins when invited friend completes language selection + channel subscription + watches 5 circles
8. **Referral tracking**: invited_count (joined via link), completed_count (completed 5 circles), ref_earned (5 coins per completed referral)
9. **Referral notifications with toggle**: Enable/disable like in "More" menu
10. **CopyTextButton for referral links**: Clean copy-to-clipboard functionality
11. **Database schema**: New tables (author_applications, author_circles, circle_purchases, dm_purchases, profile_views, circle_views, circle_likes) and new columns in users table (profile_photo, profile_desc, profile_gender, circle_price, dm_price, is_author_approved, total_circles, total_likes, total_dislikes, profile_views, profile_purchases, dm_purchases, total_earned, pending_circles, pending_referrer, invited_count, completed_count, premium_tier, ref_notify, is_new)

## Made Changes (miner.py, hearts.py)
**Recent changes (Jan 2025):**
1. **Reduced activity bonus rewards**: miner streak rewards changed to 10, 25, 40, 55, 70, 85, 100 minutes (was 30, 60, 90, 120, 150, 180, 1200). hearts streak rewards changed to 1, 2, 3, 4, 5, 7, 10 throws (was 5, 10, 15, 20, 25, 30, 50).
2. **Unified throw rewards**: hearts sponsor reward changed from 3 throws to 1 throw. own channels reward changed from 3 throws to 1 throw. order reward changed from 3 throws to 1 throw.
3. **Referral system hearts overhaul**: removed 2★ bonus and +2 throws for ref activation. Now grants +1 throw per every 10 games from all refs (pure dynamic system). Added ref_games_tracking table. Updated referral UI to show refs count, total games, and earned throws. Added notification when ref reaches 10 games.
4. **Mining startup info**: added line showing counted sponsors when grant_seconds > 0 (e.g., "Засчитано 3 спонсора (+45 минут)").
5. **Own sponsors task system**: added task_id and target fields to own_sponsors table for task-based limits. Added task_id to subscription_stats. Created own_subscription_history table for tracking. Added get_available_own_channels function to filter sponsors by target limit. Updated /add command with --task_id and --target parameters. Updated count_new_own_subscriptions to check target limits before counting (both bots). Updated is_subscribed, own_channel_buttons, own_subscribed_channel_ids to use filtered channels (both bots). Added history tracking for unsubscribe/resubscribe (both bots). Added admin check in /add for channels/groups - bot must be administrator to track subscriptions.

**Previous changes:**
1. **Fixed first launch bonus accumulation**: first launch without sponsors no longer adds bonus_mining_seconds to base 15 minutes. miner.py:3245 removed `+ bonus_seconds` to prevent accumulated referral time from being added to first launch time.
2. **Removed order reward from sync_order_holds**: removed order reward granting from hearts.py sync_order_holds to prevent duplicate throw awards. hearts.py:2119-2134 removed.
3. **Removed order reward retry from own_orders_loop**: removed bonus retry logic from hearts.py own_orders_loop to prevent duplicate rewards. hearts.py:2203-2214 removed.
4. **Fixed false penalty on first launch**: penalty detection now checks if user ever had sponsors (sponsors_total > 0 or own_reward_given = 1). Users who never subscribed to sponsors no longer receive false penalties. miner.py:2115-2123, hearts.py:2565-2573.
5. **Fixed sponsor reward duplication bug**: removed duplicate reward paths that caused 4 sponsors to grant 180 minutes instead of 60 (miner) and 18 attempts instead of 12 (hearts). Changes:
   - Removed `award_own_channels_reward_miner` call from PIARFlow check flow (miner.py:2815-2818)
   - Removed `award_own_channels_reward` calls from check callback and penalty recovery (hearts.py:664-669, 4264-4269)
   - Removed order reward from `sync_order_holds` (miner.py:1658-1668)
   - Changed `count_new_own_subscriptions` to only track stats, not grant rewards (both bots)
   - Added deduplication to sponsor lists via `dict.fromkeys` (first_time, new_notc, promoted) in both bots
6. **Fixed X2 activation bug**: X2 no longer awards +15 minutes per sponsor - only activates 2x speed. miner.py:2808-2814 now checks `action != "x2"` before granting sponsor bonus.
7. **Updated channel link**: replaced https://t.me/+vXte2ITRIHg0Y2Ri with https://t.me/+iQy5EV_-rMg1Nzc6 in miner.py and hearts.py (4 occurrences).
8. **Fixed own channels reward bug**: `award_own_channels_reward_miner` (miner.py) and `award_own_channels_reward` (hearts.py) now verify actual subscription via `check_own_channels_subscription` before awarding bonus. Previously awarded `len(CHANNELS) * 900` seconds without checking if user is actually subscribed.
9. **Fixed games log timezone in hearts.py**: `played_at` now stored in Moscow timezone (MOSCOW_TZ) instead of UTC to match `_period_start_ts` filters. Fixes missing stats for today/week/month in top games.
1. Stats screen: "X2 activations" now shows `x2_activations` (not x2_with_sponsors+x2_without_sponsors).
2. +15 min bonus to referrer bug: when `is_active=1` but expired `mine_end_ts`, bonus was written to expired time and lost. Fixed in 4 places (2 ref blocks, `add_mining_bonus`, 'mining' promo): now checks `is_active AND mine_end_ts > now`, else bonus goes to `bonus_mining_seconds`.
3. Speed in check-screens: added "Speed" line in "Mining" block (withdrawal request + info card) = `base_speed + active_refs*0.1`, ×2 when X2 active.
4. Promocodes in check-screens: "Total activations/time/stars" now counted per user (`WHERE user_id = ?`), not globally.
5. **not_counted doesn't reward**: miner.py:2630 (`mining_seconds = (len(all_new)-len(new_notc))*900`), hearts.py:564 (`free_throws_bonus = (len(all_new)-len(new_not_counted))*3`). Stats still count not_counted.
6. **Added full /spam broadcast in hearts.py**: now works 1:1 like miner.py with FSM states, preview, and sending to all users.
7. **Added URL/callback buttons with premium emojis in broadcast**: in all three bots (hearts.py, miner.py, cas.py) added ability to add buttons with format `URL|text|emoji_id|link` or `CALLBACK|text|emoji_id|callback_data`.
8. **Added premium emojis in broadcast text**: added `process_premium_emojis` function that auto-recognizes regular emojis in text and replaces them with tg-emoji format with correct emoji_id from EMOJI dict.
9. **Fixed task stats inconsistency**: now "help" and "stats" use same "Tasks completed" count via subscription_stats with actions ('subscribed','returned','not_counted') for PF and 'completed' for OWN.
10. **Fixed top players logic for all periods**: now for refs and tasks all periods show current user state (ref count/task count), not only new for period. Solves issue where user is 49th for month but 12th for all time.
11. **Reverted original stats logic**: all queries use COUNT(*) instead of COUNT(DISTINCT user_id), as DISTINCT gave incorrect results. Stats shown as originally worked.
12. **Added condition for counting refs in top**: miner.py — ref counted only if launched miner at least once (miner_activations > 0), hearts.py — ref counted only if played at least 10 games (games_played >= 10).
13. **Changed button on withdraw confirmation**: instead of "Main menu" now "Close" (callback_data="close") to delete message in miner.py and hearts.py.
14. **Top by tasks counts only 'subscribed'**: doesn't count 'not_counted' and 'returned', as not_counted doesn't reward and returned can be farmed.
15. **Help and top by tasks show only 'subscribed' for PF and 'completed' for OWN**: excluded 'not_counted' (no reward) and 'returned' (can be farmed).
16. **Added "Tasks completed" metric in stats**: shows users who completed at least 1 task (useful activity metric).
17. **Optimized own_active calculation in hearts.py**: now counts only for admin to not slow stats command for regular users.
18. **Unified subscription logic in /check and confirm_withdraw**: counting now fully matches stats for admin (unambiguous logic via subscription_stats).
19. **Excluded returned from 'Total' for subscriptions**: now 'Total' = subscribed + not_counted (without returned) to show only unique sponsors.
20. **Changed task completed count to unique (user_id, link) for PF**: to prevent task inflation on repeated subscriptions to same sponsor.
21. **Fixed time periods in top**: today = 00:00-23:59, week = past 7 days, month = past 30 days, all time = all.
22. **Changed reward time from 22:00 to 00:00**: weekly draw now Monday 00:00.
23. **Fixed bio_penalty_checker logic**: warning sent only if warning_ts > 0 (bio absence was detected).
24. **Fixed check_bio_penalty_callback**: on bio absence doesn't delete message, only shows alert.
25. **Fixed top-periods (refs)**: `registration_date` stored as TEXT (CURRENT_TIMESTAMP), filter compared `r.registration_date >= ?` with unix number → SQLite TEXT always > INTEGER → all periods showed all time. Fixed in hearts.py (~7811) and miner.py (~8387): `datetime(r.registration_date) >= datetime(?, 'unixepoch')`.
26. **Fixed SQL error in top tasks (miner.py ~8408)**: `time_filter = "WHERE created_at >= ?"` → `"AND created_at >= ?"` (subquery already had WHERE).
27. **Rewards 00:00**: hearts — draw moved from Monday 22:00 to Monday 00:00. miner — draw on FRIDAYS at 00:00 MSK. Texts "Tuesday 22:00" corrected to right day.
28. **Fixed false bio detection**: `has_profile_bonus`/`has_bio_bonus` returned `False` on ANY `get_chat` error (network/proxy/block) → falsely considered "bio removed". Now in `bio_penalty_checker`, `check_bio_penalty_callback` (hearts/miner) and `profile_bonus_checker` (hearts): request error → skip/"Check error, try later", penalty/removal only on real bio absence. Removed dead condition `warning_ts > 0` in `bio_penalty_checker`.

## Made Changes (cas.py) — Double Settlement Fix
1. `save_game_results` got parameter `settle: bool = True`. `settle=True` — function settles money itself (balance/shrx_balance). `settle=False` — only stats/records/wager, money already settled by game manually.
2. **Simple games — removed duplicate `set_user_balance`** (money settled TWICE: by set and by save). Now money settled only by `save_game_results`: Keno, Dice (text), Football dice/choice, Basketball dice/choice, Bowling (text), Darts (text), Roulette, Russian Roulette, Fishing (both handlers), Slots (text and old).
3. **Session games** (bet deducted at start, win on manual take): their `save_game_results` called with `settle=False` — Tower (loss/win/take), Mines (loss/win/take), Collector (spin/part/take + msg variants).
4. **Twist** — `settle=False` (multiple winning combos per round, save won't count them — money settled manually).
5. **Tower-take**: removed duplicate `set_user_balance` — player got win twice.
6. **Slots old**: fixed `new_balance` for display (now `balance - amount + total_win`, earlier without bet deduction).
 7. Removed garbage `on_count = количест` (NameError on "All" in msg-collector).
 8. **Menu/reply-keyboard rework**: removed `icon_custom_emoji_id` from `REPLY_KEYBOARD` buttons (invalid premium emoji on keyboard button broke message send → reply keyboard never appeared, so "Меню" did nothing). First emoji message now uses premium emoji in message body via `_set_emoji_message` (home/game/wallet depending on section) with `parse_mode=HTML`, never deleted (so reply keyboard persists; helps/top clean only main message). `/start` cleans old emoji+main, others clean only main.
 9. **Dice flow fix**: on place/repeat, the bet menu is edited INSTANTLY (before the roll) to a bet summary (premium emojis, full bold, game name "Кубик"), then a separate result message is sent with two-row "Повторить"/"Назад" buttons carrying premium `icon_custom_emoji_id`. Result text wrapped fully in `<b>`. Removed artificial `asyncio.sleep` delay.
 10. **Reply handlers fixed**: `reply_wallet`/`reply_play` lacked `chat_id` (NameError crashed them). Added `chat_id = message.chat.id`. **FUNS in dice bet menu** (`handle_bet_type`) ignored `use_funs` → showed real balance; now handles funs/shrx/real. **Stake line** in dice pre-bet/result summary uses `EMOJI['wallet']` + "Баланс" regardless of currency. **Stats**: "моя статистика" Финансы block now uses tree/branch (no emoji on branch lines); Рефералы "Доход" = `invited_profit` (1.5% of refs turnover) + `ref_bonus_earn` (approved ref-bonus accruals). Extracted `build_my_stats_text()`; added command `статс` with SHARX/FUNS inline buttons restricted to the command author (`stats_cmd_shrx_/funs_{user_id}` with owner check). **Outcome handler** had orphaned `else` (statements between elif and else) — fixed.
 11. **Fixes**: `build_my_stats_text(cur)` made optional (default `"real"`) — resolves `missing 'cur'` at call. `reply_menu` NameError `next_league_emoji` — now defined. **All `{balance_label}` usages** replaced with `EMOJI['wallet']` + "Баланс" (consistent balance wording). **Reply buttons now delete the first emoji message**: `_set_emoji_message` changed from edit to delete-old + send-new (still carries `REPLY_KEYBOARD`), so the persistent reply keyboard is re-shown after the old emoji message is removed.
 12. **Stats button crash fixed**: `build_my_stats_text` had a misplaced `@dp.callback_query` decorator (it is a plain function), so aiogram invoked it as the `my_stats` handler with a `CallbackQuery` bound as `user_id` → `sqlite3.ProgrammingError: Error binding parameter 1: type 'CallbackQuery' is not supported`. Removed the decorator and registered the real `my_stats_callback` with the `{"my_stats","mystats_real","mystats_shrx","mystats_funs"}` filter. **Рефералы block** now hidden in `build_my_stats_text` and `my_stats_callback` when `cur != "real"`; all numbers render in the selected currency.
 13. **Emoji-game outcome menus unified**: FUNS balance was ignored in Football/Basketball/Bowling/Darts outcome selection (showed real balance) — now handled (`balances.get("funs_balance")`). Bowling `get_button_text` was undefined (NameError) — added helper with selection mark (✅). Selection mark unified to ✅ for Bowling/Darts/Football/Basketball. **Football keyboard** rebuilt: `⚽️ Мимо ворот | ⚽️ В штангу` / `⚽️ Гол в угол | ⚽️ Гол от штанги` / `⚽️ Гол в центр`. **Basketball keyboard** rebuilt: `🏀 Отскок | 🏀 Близко` / `🏀 Застрял | 🏀 Попал с краем` / `🏀 Прямое попадание`.
 14. **Mark style unified to `style="primary"` (no ✅)**: removed ✅ prefixes everywhere. Selection highlight now uses `InlineKeyboardButton(style="primary")` like the dice (`mark()` helper + `style="primary"`). Applied in `build_bet_outcome` (central renderer — fixes the single-column bug: football/basketball configs were single-row lists, now 2-column grids matching the requested layouts) and in `handle_football/basketball/bowling/darts_outcome_selection` re-renders, plus the Slots combo-pick screen (`_slot_combo_screen` + `slot_pick`). Football/Basketball/Darts/Bowling now always show the 2-column grid (even at count==0), with the selected outcome highlighted via `style="primary"`.
 15. **Help stats "За 24ч > Всего" fixed**: `total_games` was `SUM(games) FROM users` (unreliable per-user counter) while `games_1d` counted `game_results_log`. Changed `total_games` to `COUNT(*) FROM game_results_log` so lifetime total is always >= last-24h. (Per-user `build_my_stats_text`/`my_stats` have no 24h line, so no such error there.)
 16. **Navigation/toggle fixes**: `helps` now EDITS the current message when opened from "Моя статистика" (detected via `my_transactions` button in the message keyboard) and keeps delete+resend in all other cases; Help/Статистика text is now fully bold (tree lines included). Re-clicking `mystats_shrx`/`mystats_funs` while that currency is already selected (style=primary) switches back to real-balance stats. Game history: removed the "Все" button, default view is real balance (`currency='real'` filter), re-clicking SHARX/FUNS toggles back to real; removed duplicate `my_game_history_callback` registration. Transactions: Депозиты/Выводы are now independent toggles — disabling the last active one is blocked with an alert ("Выберите хотя бы один тип транзакций").
 17. **Special games amount buttons/NameError fixed**: `_amt_row` inserted premium `EMOJI['usdt']` tg-emoji into button TEXT (invalid there) — now uses plain `$` suffix for real and no suffix for SHARX/FUNS, matching emoji games. Fixed `NameError: use_shrx` in `handle_show_game`, Tower entry and Mines change-bet (state data was not read); their amount menus now also show the correct SHARX/FUNS balance and min/max (funs 100–50000, shrx 10–50000, real 0.1–200$) via new `_amt_ctx` helper.
 18. **Dice-style play ported to all emoji games**: Football, Basketball, Bowling, Darts, Russian Roulette, Fishing place handlers now pass `edit_source_message=callback_query.message` to `play_core` — the current bet menu is edited instantly to a full-bold summary (player, league, game title, stake, chosen outcome, coefficient, potential win) BEFORE the roll, then a separate result message is sent with "Повторить"/"Назад" buttons (premium emoji). FUNS balance check added to all place handlers (previously only checked SHARX/real, ignoring FUNS). `handle_repeat` FUNS balance also fixed.
 19. **Special games FUNS/SHARX fully fixed**: Mines/Tower entry screens (`handle_mines`/`handle_tower`) now show correct FUNS balance, currency label and min/max (funs 100–50000, shrx 10–50000, real 0.1–200$). `handle_start_mines`/`handle_start_tower` balance check now reads correct currency instead of only real. Tower full-win payout (all 10 rows) now credits FUNS correctly. `handle_change_mines` refund now credits back to the correct currency. Twist and both Keno handlers now check FUNS/SHARX balance instead of only real. All "bot off" refund blocks (mine_cell, mine_cashout, tower_cashout, handle_white_click, handle_tower_show_menu, handle_change_level, show_game_menu_mines) now refund to the correct currency.
 20. **Rakeback percentages updated**: ghost=0.25%, skull=0.50%, shark=0.75%, rockstar=1%, diamond=1.25%, champion=1.50%, unreal=1.75%, immortal=2%, godlike=2.5%, divine=3%. Return type changed from int to float.
 21. **League bonus wager x5** (was x10): `wager_bonus = reward * 5` in `check_league_promotions`.
 22. **Ref bonus wager x5** (was x50): `amount * 5` in `approve_ref_bonus`.
 23. **Ref bonus withdrawal admin notification**: When user withdraws ref bonus, ADMIN_ID gets message with username, amount, and new balance.
 24. **Bio penalty auto-check (P38)**: Added `case_lock`, `has_bio`, `bio_penalty_ts` columns to users. `check_all_bio()` runs every 5 minutes — checks bio of all users with `has_bio=1`, if bio removed → `case_lock=0`, sends warning with 15-min grace period. Callbacks `bio_check` (restore) and `bio_close` (dismiss). `check_name` and nickname lottery sync also set `has_bio=1`.

## Made Changes (cas.py) — Cleanup Duplicates (No Logic Change)
1. Removed global duplicates: `calculate_collector_bank`, `get_xp_to_next_league`, `get_league_display_name`, first copy of `handle_bet_bowling`.
2. Renamed duplicates (decorators/callback_data unchanged): `backk`, `request_payment_cryptobot`, `take_bonus_notify`, various `handle_*` duplicates.
3. **10× `handle_custom_bet_input` unified into one handler** via `@dp.message(StateFilter(...))` + config `_CUSTOM_BET_CONFIGS`.
4. Removed dead early `class BetChoice`.
5. Result: no duplicate names at module level (AST check — 361 definitions, no duplicates). `create_board`/`send_to_channel`/`get_button_text`/`mark`/`btn` — nested local functions (closures), NOT duplicates, don't touch.

## Made Changes (cas.py) — Game Core
1. **Unified dice core**: `play_dice_core` + `send_game_to_channel` (one forward msg1/msg2/msg3 + `add_to_queue`). Button path (`process_place_bet`, chat_id=user_id) and text (`handle_dice_text`, reply_to) now both go through core. Texts unified to button format. `copy_fallback` — on forward failure, text path copies dice.
2. **Fixed RecursionError in `record_game_cashout`**: commit 9328420 replaced SQL blocks with stub self-repeat. Restored `INSERT INTO game_cashouts (game_id, user_id, processed) VALUES (?, ?, 0)` + commit.
3. **11 fixes of `callback`/`callback_query` names** (NameError): `take_bonus_text`, `collector_part`, `collector_all_from_message`, `handle_set_mines`, `handle_set_level`, `tower_cashout` (3 fixes), `withdraw_ref_bonus`, `approve_ref_bonus`, `reject_ref_bonus`, `wintdraw_ref_text`.
4. `show_collector_rules` → `handle_collector_rules(callback_query, state)`. Tech-works branch `handle_show_collector` rewritten — no longer crashes on undefined `collector`/`bank`, now correct return of collector bank.

## Made Changes (cas.py) — Unified show_-dispatcher
1. **`handle_show_game`** replaced 10 `handle_show_*`. Configs: `_SHOW_BUILDERS` (dice/football/basketball/darts/bowling → `build_*_menu` + state BetChoice), `_SHOW_AMOUNT_GAMES` (twist/russianroulete/collector/kenoo/fishing → 0.1–5$ amount screens).
2. **Fix: twist/russianroulete now set `current_mode`** — earlier `set_amount_to_game` buttons didn't start game for them.
3. Tech-works: `refund_collector_on_tech_works`, `show_game_menu_mines` kept bet refund on inactive bot.

## Made Changes (cas.py) — Stage 2, Darts on Core
1. **Darts converted to `play_core(game="darts")`**: `process_darts_bet` (button) and `handle_darts_text` (text) — thin adapters (multi-choice: choices — set from state / parsed from text, up to 6). Helpers `_darts_win/_darts_koeff/_darts_choice_text/_darts_outcome_line` + config. Removed ~448 lines of duplicates.
2. py_compile + AST: 419 definitions, no duplicate names.

## Made Changes (cas.py) — Stage 2, Bowling on Core
1. **Bowling converted to `play_core(game="bowling")`**: `handle_bowling_callback` (button) and `handle_bowling_text` (text) — thin adapters (multi-choice: choices — list up to 5). Helpers + config. Removed ~406 lines. **Agreed payout math (bug #5)**: both paths now use `koeff = _BOWLING_KOEFF.get(len(choices))`. **Added balance check in button path (bug #4)**. **Unified miss key `promah`**.
2. **Added `choice_label` to core**: bet_text renders `{cfg.get('choice_label', 'Selected outcome')}`.
3. py_compile + AST: 414 definitions, no duplicate names.

## Made Changes (cas.py) — Stage 2, Basketball on Core
1. **Basketball converted to `play_core(game="basketball")`**: `process_basketball_bet` (button) and `handle_basketball_text` (text) — thin adapters. Helpers + config. Removed ~594 lines. **Fixed audit bugs #1** (`handle_basketball_text` used undefined `final_balance` → NameError on loss) **and #2** (forward used non-existent `football_message.message_id` → channel broadcast lost).
2. py_compile + AST: 409 definitions, no duplicate names.

## Made Changes (cas.py) — Stage 2, Football on Core
1. **`play_core` parameterized for game differences** (defaults = dice): `win_word`/`lose_word`, `lose_minus`, `win_reward_rule`, `lose_reward_league`, `currency_emoji`, `bet_emoji`, `repeat_cb`/`back_cb`. Dice config got `repeat_cb: "repeat"`, `back_cb: "back33"`.
2. **Football converted to `play_core(game="football")`**: `process_football_bet` (button) and `handle_football_text` (text) — thin adapters. Helpers + config. Removed ~586 lines.
3. py_compile + AST: 404 definitions, no duplicate names.

## Made Changes (cas.py) — Deduplication Bet/Cooldown
1. **Global constants `MIN_BET = 0.1` / `MAX_BET = 200`**.
2. **Helpers for text bets**: `check_text_cooldown` and `check_bet_range`.
3. **Replaced 13 text handlers**: dice, football, basketball, darts, russianroulette, fish, slots, collector, twist, keno, bowling, tower, mines.
4. **`slot_custom`**: removed local MIN_BET/MAX_BET, range check → `check_bet_range(..., use_answer=True)`.
5. **`bet_confirmed`**: removed local MIN_BET/MAX_BET.
6. Result: -197 lines, +52. py_compile + import + AST: 425 definitions, no duplicate names.

## Made Changes (cas.py) — Stage 2.9, Fishing + Slots in play_core
1. **`play_fishing_core` DELETED completely**. Fishing converted to `play_core(game="fishing")` (roll="sticker"): `fish_game` (button) and `handle_fish_text` (text) — thin adapters, both `with_reward=False`. Helpers + config. Removed dead factory `create_repeat_and_backkkkkk`.
2. **Slots converted to `play_core(game="slots")`** (roll="dice" 🎰, sleep 3): `slot_spin` and `start_slot_game` — thin adapters, `handle_slots_text` — adapter. Helpers + config. **All slot adapters `with_reward=False`**.
3. **Fixed bugs 6.1**: `slot_spin` from stub became working adapter; removed dead `choose_slot_amount` and `bet_confirmed`; `handle_slot_custom_amount_input` no longer calls `slot_amount_selected` with extra kwarg; added `state.set_state(None)` in `slot_spin`.
4. **Removed dead slot constants**: `SYMBOLS`, `WINNING_COMBINATIONS`, `WINNING_DATA_VALUE`, `get_spin_again_keyboard()`.
5. Result: py_compile + import + AST: 394 module definitions, no duplicate names.

## Made Changes (cas.py) — Deduplication Balance Check in Text Paths
1. **Helper `load_text_player(message, user_id, amount, *, use_shrx=False, error_text=None)`**: saves user, loads name and balance, checks `amount > available + 0.0001`, sends "Insufficient funds" on shortage and returns `None`. Returns `(first_name, last_name)` on sufficient funds.
2. **Replaced 6 text core handlers**: dice, football, basketball, bowling, darts, russianroulette.
3. **Not touched**: fish and slots — their text paths NOT on core.
4. Result: 415 definitions, no duplicate names. -49 lines.

## Made Changes (cas.py) — Stage 2.8, Fishing on Core
1. **Fishing got own core `play_fishing_core`**: result fully random (category weights, escape 36% for non-sapog/banka, koeff=random.uniform from category range), so `play_core` with outcome selection NOT suitable — separate core in Group B style, reusing `send_game_to_channel`/`save_game_results`/`check_league_promotions`.
2. **`fish_game` (button) and `handle_fish_text` (text) — thin adapters**: both call `play_fishing_core`. Removed ~460 lines of duplicates.
3. **Fixed audit bug #3**: text path used undefined `calculate_win_bonus()` → NameError on catching bank.
4. **Fixed double forward**: text path forwarded sticker TWICE — now one forward+fallback via `send_game_to_channel`.
5. **Balance after save read from DB** (`get_user_balance`), not from local `balance + profit`.
6. py_compile + import + AST: 406 definitions, no duplicate names. -351 lines.

## Made Changes (cas.py) — Stage 2.9, Slots on Own Core ⚠️ LOST (restored on 8581ebd)
1. **IMPORTANT**: stage 2.9 (slots on `play_slot_core`) was done in working copy and NOT committed. On restore after crash `git checkout cas.py` returned file to HEAD (8581ebd = stage 2.8). All uncommitted slot work LOST.
2. **User decision (20.08.2026)**: there should be TWO cores, not scattered. `play_slot_core`/`play_fishing_core` NOT to create — move fishing and slots INTO `play_core` (roll="random"/"sticker"/"dice"). This section left as archive.
3. Slot work to redo (see stage 2.9 in checklist below) — now directly via `play_core(game="slots")`, plus fix bugs 6.1.

## Made Changes (cas.py) — Removed Dead Repeat Keyboard Factories
1. **Removed 6 unused keyboard factories**: `create_repeat_and_back_keyboard` and 5 variants. Not called anywhere in cas.py.
2. Result: -68 lines, 415→409 definitions, no duplicate names.

## Made Changes (cas.py) — Stage 2, Russian Roulette on Core
1. **Russian Roulette converted to `play_core(game="russianroulette")`**: `process_russianroulete_bet` (button) and `handle_russianroulette_text` (text) — thin adapters (single bullet choice). Helpers + config. Removed ~614 lines.
2. **`play_core` extended for sticker games**: branch `cfg.get("roll") == "sticker"` — `send_sticker` from `cfg["sticker_pool"](choice)`, `result_value = sticker_data`. Added parameters `win_header`/`lose_header` and `koeff_fmt`.
3. **`handle_repeat_rr` converted to `previous_choice/previous_amount/use_shrx`** (bug #16 — earlier read `dice_bet_amount`).
4. **Fixed critical import bug**: `GAME_CONFIGS` was BEFORE definitions of `_football_win/_bowling_win/...` → `NameError` on import. `GAME_CONFIGS` moved below all `_*_*` helpers.
5. py_compile + import-test + AST: 423 definitions, no duplicate names.

## Made Changes (vpn.py) — Payment System Complete Overhaul
1. **Updated premium emojis for payment buttons**: СБП (5363972466852527756), Stars (5433623560654441414), Crypto (5433987005081995280), Balance (5433923851882874823), CryptoBot (5406612507034948020), xRocket (5415897719522744378), Direct transfer (5312014881677934423), Pay buttons (6035155609022635175, success style), 2 devices (6034836961103977051).
2. **Implemented CryptoBot API integration**: Used existing `crypto = AioCryptoPay(token=CRYPTO_TOKEN, network=Networks.MAIN_NET)` instead of custom API. Changed `pay_url` to `bot_invoice_url` for correct Mini App integration as in cas.py. Added 15-minute expiration task that edits message to show expired status.
3. **Fixed Stars payment flow**: Moved Stars invoice creation to `payment_stars_` callback handler. Integrated `pay=True` button in inline keyboard with Support and Back buttons. No separate invoice message sent; payment button appears directly in edited message.
4. **Implemented crypto network selection**: Added `show_crypto_network_selection` with 4 network options (USDT TON, USDT TRC-20, GRAM, TRX TRON) in 2×2 grid layout with proper emojis.
5. **Added CoinGecko API integration**: Implemented `get_crypto_price` function for real-time crypto prices (USDT, GRAM, TRX). Used for dynamic amount calculation in direct transfers.
6. **Implemented dynamic crypto address messages**: Added `show_crypto_address` function that shows network-specific address, calculated amount based on real-time exchange rates, and copy button.
7. **Updated CryptoBot invoice verification**: Modified `check_vpn_invoices` to use `crypto.get_invoices()` instead of custom API. Added try/except around invoice check to handle HTTP errors gracefully.
8. **Added crypto addresses configuration**: Defined `CRYPTO_ADDRESSES` dict with USDT TON, USDT TRC-20, GRAM addresses (TRX shows "уточните у поддержки").
9. **Added network emoji IDs**: USDT (5406841020769936275), GRAM (5318901904686754959), TRX (5406978786140918829) for network selection buttons.
10. **Added xRocket placeholder**: CryptoBot API implemented, xRocket shows "в разработке" message (user to implement per instructions).
11. **Fixed back button ValueError**: Fixed `callback_back_to_payment` to use correct data index (data[3] for period_key, data[4] for device_count) and validate period_key exists in VPN_PLANS.
12. **Reordered payment buttons**: Changed order to СБП, Crypto, Stars, Balance as requested.
13. **Restored direct transfer button**: Added "Прямой перевод по адресу" button back to crypto methods with show_alert notification and updated emoji (5312014881677934423).
14. **Fixed guides HTML entities and format**: Removed extra closing `</b>` tag, removed emoji from subscription link, made all text bold, removed link from no-subscription message, changed to edit current message instead of sending new one.
15. **Implemented balance payment**: Added balance check in `confirm_payment_` for balance payment method. Shows alert "Недостаточно средств" if insufficient, placeholder pass if sufficient.
16. **Removed SBP and direct crypto functionality**: Per user request, SBP and direct crypto transfers show alert notifications (will use payment aggregators later). SBP removed from deposit and withdrawal screens.

## Made Changes (vpn.py) — Payment System Fixes
1. **Separated Stars and Crypto buttons**: Split "Stars | Crypto" into two separate payment buttons.
2. **Separated CryptoBot and xRocket buttons**: Crypto payment now shows CryptoBot and xRocket as separate options.
3. **Fixed device pricing formula**: Changed 2-device multiplier from 0 to 1.0 (base price now shows correctly as 169₽ instead of 0₽).
4. **Updated device multipliers**: 3 devices (1.5×), 5 devices (2.5×), 10 devices (4.0×).
5. **Fixed SBP withdrawal error handling**: Added try/except in bank card input handler to prevent crashes on invalid input.
6. **Added Stars payment support**: Implemented invoice creation via `bot.send_invoice` with XTR currency and successful payment handler.
7. **Fixed guides not opening**: Removed message editing logic in `show_platform_guide` to fix Linux/Windows guide accessibility.
8. **Implemented CryptoBot invoice system by cas.py pattern**: Created `vpn_invoices` table, implemented invoice saving to DB, added `check_vpn_invoices` background task for payment verification, automatic subscription activation on payment, expired invoice handling.

## Made Changes (cas.py) — Stage 1 Unified Core
1. **`GAME_CONFIGS`** — config registry (dice initially).
2. **`play_core`** — generalized `play_dice_core` by config.
3. **Dice converted to `play_core(game="dice")`**: button `process_place_bet` and text `handle_dice_text` call core directly; `play_dice_core` DELETED.
4. Next: stage 2 — convert remaining 7 Group A games to `play_core`.

## Made Changes (cas.py) — Stage 2.10, Keno + Twist in play_core
1. **Added helpers for Keno and Twist** before `GAME_CONFIGS`.
2. **Added configs `keno` and `twist` in `GAME_CONFIGS`** with `roll="random"`.
3. **Modified `play_core` to support `roll="random"`**: result generation for keno/twist via `random.sample` and `random.randint`.
4. **Modified `send_game_to_channel` + `add_to_queue`** to handle `dice_message=None`.
5. **Replaced entry adapters**: 4 handlers converted to thin adapters via `play_core`.
6. **Removed dead function**: unused local `mark` in `handle_bet_bowling1`.
7. **Fixed duplicate local function names**: 20 local `mark`/`btn`/`fmt`/`get_button_text`/`create_board`/`send_to_channel` functions renamed to avoid conflicts.
8. Checks: py_compile OK, import OK, AST → 436 unique definitions (no duplicates).

## Made Changes (cas.py) — Stage 2.11-2.12, play_session_core for Session Games
1. **Created skeleton `play_session_core`**: core for session games (Mines, Tower, Collector) with logic: balance check, bet deduction at start, initial game state generation, state save.
2. **Adapted Mines**: 2 handlers → use `play_session_core` for game start.
3. **Adapted Tower**: 2 handlers → use `play_session_core` for game start.
4. **Collector**: not adapted yet (complex logic with partial withdrawal).
5. Checks: py_compile OK, import OK, AST → 436 unique definitions (no duplicates).

## Made Changes (cas.py) — Unified build_*_menu to build_bet_menu
1. **Created `_BET_MENU` config and `build_bet_menu(game, user_id, state)`** — unified bet amount screen builder.
2. **Removed 6 duplicate functions**: `build_football_menu`, `build_bowling_menu`, etc. (~390 lines).
3. **Dispatcher `toggle_shrx`**: chain of `if mode == ...` → single call to `build_bet_menu`.
4. **`_SHOW_BUILDERS` simplified**: removed function references; `handle_show_game` calls `build_bet_menu`.
5. SHARX balance taken via `get_shrx_balance`, USD via `get_user_balance`.
6. Checks: py_compile OK, AST → 426 unique definitions (no duplicates).

## Made Changes (cas.py) — Unified Bet Screen and Repeats
1. **Created unified repeat dispatcher `handle_repeat`** + config `_REPEAT_GAMES`. Removed 7 duplicate `handle_repeat_*` (~290 lines).
2. **Created unified outcome screen builder `build_bet_outcome`** + config `_OUTCOME_CONFIGS`. Thin wrappers `handle_bet_*` replace old duplicate bodies (~240 lines removed).
3. **Type B (fishing/twist/collector/keno)** — created `_build_*_outcome` functions and added to `_OUTCOME_CONFIGS["build"]`.
4. Checks: py_compile OK, AST → 408 unique definitions (no duplicates).

## Made Changes (cas.py) — Unified Repeat Generator and Channel Block
1. **Stage 3.4 — unified repeat generator**: repeat keyboard moved from `play_core` to function `build_repeat_keyboard(game)`. `play_core` calls it.
2. **Stage 4.1 — channel block split into 2 cores**:
   - Group A (10 instant games) — unified in `send_game_to_channel`, called from `play_core`.
   - Group B (Mines/Tower) — created `send_session_to_channel` (second core): sends animation result with interactive grid button directly to `CHANNEL_ID`.
   - Collector uses Group A pattern.
3. **Removed dead `add_channel_animation`** — replaced by `send_session_to_channel`.
4. Checks: py_compile OK, AST → 409 unique definitions (no duplicates).

## Made Changes (cas.py) — Game Code Audit
1. **Full audit of 13 games** (4 research passes, code unchanged): map of all entry points, button/text paths, show_-dispatcher, duplicates, dead code and 18 bugs. Saved in "Audit cas.py — 13 games, plan unified core" below. This is refactoring checklist.
2. **Plan detailed to stages 1-8 with checkboxes**: `play_core` for 8 "roll → calc" games + per-core utilities for 6 games. Plan extensible.

## Made Changes (cas.py) — Complete play_session_core (Mines/Tower)
1. **Extended session game core**: `play_session_core` now not only deducts bet and generates state, but via new function `session_start_commit` performs FULL game start — render field, send to player, create `game_id` + `record_game_cashout`, save state, `set_state`.
2. **Global `SESSION_CONFIG`** instead of local `game_config` in `play_session_core`: contains `state_cls`, `render`, `text` functions.
3. **4 handlers became thin wrappers**: `handle_start_tower`, `handle_text_tower`, `handle_start_mines`, `handle_mines_regex` now only do checks and call `play_session_core` + `session_start_commit`. Removed ~4×25 lines of duplicates.
4. **Side fix**: `handle_mines_regex` earlier created `game_id` + `record_game_cashout` BEFORE active game check — now `game_id` created only in `session_start_commit` AFTER successful check. Eliminated double `record_game_cashout`.
5. **Collector NOT adapted** (decision: risk, "dead msg-family").
6. Checks: py_compile OK, AST — 413 definitions, no duplicate names.

## Made Changes (cas.py) — Complete Collector
1. **`collector_spin` became unified core for button+text**: `is_bot_active()` + `amount`/`owner_id` parsing moved inside; `part_cb`/`take_cb` unified on live `collector_part`/`collector_take`.
2. **Fixed double `record_game_cashout`**: left one `game_id`, `partial_withdrawn=0`/`cashout_locked=False` moved to first `update_data`.
3. **Removed dead msg-family** (~3 functions): `collector_take_msg`, `collector_part_from_message`, `collector_all_from_message`. Added `play_collector_msg` (live handler) — **fixed msg-mode**: earlier "Play" button in response to command didn't work.
4. **`play_collector`/`play_collector_from_message` became thin wrappers** (dispatch to `collector_spin`/`collector_take`/`collector_part`/`handle_collector_rules`).
5. **Keyboards in `collector_take`/`collector_part`** converted from `"collector_part_msg"`/`"collector_take_msg"` to live `"collector_part"`/`"collector_take"`.
6. **Collector NOT moved to `play_core`** (stays separate core `collector_spin`, analog of `play_core` for spin-games with deduction on each move).
7. Checks: py_compile OK, AST — 404 definitions, no duplicate names.

## Made Changes (cas.py) — Fix P1 Bowling "Unexpected end tag"
1. **Cause**: Telegram doesn't parse block-level `<blockquote>` inside inline `<b>` → error "Unexpected end tag" with `parse_mode="HTML"`. In `play_core` and bet screens `bet_text`/`response_text`/`response_channel` had nested `<b>…<blockquote>…</blockquote>…</b>`.
2. **Fixed in `play_core`**: outer `<b>` removed around `<blockquote>` (tags now sequential, not nested). Affected ALL instant games.
3. **Fixed in `build_bet_menu` and `build_bet_outcome`** — removed outer `<b>` around `<blockquote>`.
4. **Fixed in session-texts** `_mines_start_text`/`_tower_start_text` — same nested `<b>…<blockquote>…</blockquote>…</b>`.
5. **NOT touched start-screens** — have same problem, fixed in separate step.
6. Checks: py_compile OK, AST — 404 definitions, no duplicate names.

## Made Changes (cas.py) — Cleanup 7 Start-Screens (P1 continued)
1. **Fixed nested `<blockquote>` in `<b>` in 7 start-screens**: `handle_start_twist`, `handle_start_collector`, `handle_start_keno`, `handle_start_russianroulette`, `handle_start_fishing`, fishing-rules, collector-rules.
2. **Outer `<b>` removed around `<blockquote>`** (bold header kept separate, `<blockquote>` sequential).
3. Check: py_compile OK. After fixes in `play_core`/`build_bet_*`/`session_*` and these 7 screens, ~18 nested `<b><blockquote>` remain in single line — fixed in separate step.

## Made Changes (cas.py) — P2 Reply-emoji on Command
1. **Extracted method `send_roll_reply(chat_id, game, choices, *, reply_to_message_id, message_thread_id)`** — sends emoji result (dice/sticker) as reply to command/message. Works for all emoji games.
2. **`play_core` now calls `send_roll_reply`** for `roll="dice"`/`"sticker"`.
3. **P2 completed**: all text handlers of emoji games pass `reply_to_message_id=message.message_id` to `play_core`, so bot replies with emoji directly on text command.
4. Checks: py_compile OK, AST — 405 definitions, no duplicate names.

## Made Changes (cas.py) — P3 Slots: Clear Selection on Entry
1. In `begin_game_slots` (entry via "Slots" button) added reset `slot_selected=[]` and `slot_bet_amount=0.0` on entry.
2. User chose only selection clearing; emoji results not required.
3. Text path `handle_slots_text` uses `state=None` with `choices=["1","2","3","4"]` — clearing not required.
4. Checks: py_compile OK, AST — 405 definitions, no duplicate names.

## Made Changes (cas.py) — P5/P6 + Unified Mark and SHARX Row in Top
1. **P5: SHARX in top + /stats_sharx command**. Added `shrx` category in `get_top_users`, SHARX button in top keyboard, `stats_sharx_command` handler.
2. **P6: top format**. Names cleaned from `@`-words, name became clickable, places 1-2 marked with emoji `EMOJI['one']`/`EMOJI['two']`.
3. **Reordered top rows**: SHARX moved to 3rd row, "Back" to 4th.
4. **Unified mark-functions**: unused `fmt_mark` replaced with single `mark`. Removed local duplicates. Buttons built via `_tbtn` with `style="primary"` for active filter.
5. Checks: `py_compile` OK, `import cas` → OK, AST → 413 definitions, no duplicate names.

## Made Changes (cas.py) — Fix back34-39, Slots, collector_bank, Bold Text
1. **Restored `calculate_collector_bank`** (was deleted during cleanup → NameError): function + constants inserted after `crypto = AioCryptoPay(...)`.
2. **Unified callbacks `back33`–`back39`**: created `_back_show(game, callback_query, state)`. Old handlers replaced with call to `_back_show`. **Added `handle_bet_football_back34`(back34)** — was missing → "Back" button in football repeat led nowhere.
3. **Slots — loss text**: `_slots_outcome_line` now returns "No winning combination :(" on loss.
4. **Returned bold `<b>` in all 13 games** (P1 error was from NESTED `<b><blockquote>`, not from `<b>` itself). `<b>` returned INSIDE `<blockquote>` (correct per Telegram HTML).
5. Checks: `py_compile` OK, `import cas` → OK.

**2026-12-10: tasks — fixed piggy results visual errors**
- Fixed incorrect place order in piggy results table: swapped avatar positions for 1st/4th and 2nd/3rd places
- Removed "@" prefix from username display: `username.lstrip("@")`
- Currency symbol "$" correctly displayed (was incorrectly showing "usdt")
- Fixed vertical position of currency symbol: reduced offset by 5px
- Reduced gap between avatar and name from 19px to 14px in user card

**2026-12-10: tasks — fixed wd_gifts NameError**
- Fixed NameError: removed undefined `_GIFT_EXTRA` variable, simplified gift selection text

## Found Bugs Table

| # | Bug | Location | Status |
|---|-----|----------|--------|
| 1 | `handle_basketball_text` uses undefined `final_balance` → NameError after save | cas.py:15209 | Fixed |
| 2 | `handle_basketball_text` forward uses non-existent `football_message.message_id` → channel broadcast lost | cas.py:15294 | Fixed |
| 3 | Fishing text uses undefined `calculate_win_bonus()` → NameError on catching bank | cas.py:17632 | Fixed |
| 4 | Bowling button has NO balance check → possible negative balance | cas.py:15340 | Fixed |
| 5 | Bowling payout math DIFFERENT: button `MULTI_KOEF` vs text `outcome_koeff` | cas.py:~15340/14613 | Fixed |
| 6 | `collector_part` undefined `already + available` → NameError → `cashout_locked` stays True forever | cas.py:8369 | Fixed |
| 7 | Slots: `slot_spin` is stub, button path doesn't start game; `choose_slot_amount` shadowed; TypeError in `handle_slot_custom_amount_input` | cas.py:18438/18565/18454 | Fixed |
| 8 | Tower: `tower_cashout` uses `bonus_balance` (always 0) → `set_user_balance` overwrites `shrx_balance` to 0 on each cashout | cas.py:23438 | Not Fixed |
| 9 | Tower: `black_*`/`multiplier_*` cells generated but NO handlers → click does nothing | cas.py:20230/20439 | Not Fixed |
| 10 | `handle_start_jaba` called but NOT defined → NameError on `start_game_jaba` | cas.py:21661 | Not Fixed |
| 11 | Menu buttons `xuy` and `chlen` have NO handlers | cas.py:6149/6157 | Not Fixed |
| 12 | `handle_start_dice` doesn't check `is_bot_active()`; keno_router handlers also without guard | cas.py:6560/10771+ | Not Fixed |
| 13 | keno msg-path sends `from_chat_id=user_id` for msg2 sent to FORWARD_ID — incorrect | cas.py:11411 | Not Fixed |
| 14 | fish_rules promises escape 15%, code — 36% | cas.py:~17632 | Not Fixed |
| 15 | Text filters don't allow announced commands: RR (rus/револьвер), fishing (рыба/fishing/рыбалка) | cas.py:~13931/15364 | Not Fixed |
| 16 | `handle_repeat_rr` reads `dice_bet_amount` instead of previous → "Error loading sticker" | cas.py:17985 | Fixed |
| 17 | Rename confusing names: `handle_dice_outcome_football`=basketball, `handle_dice_outcome_basketball`=darts | cas.py:13051/13294 | Not Fixed |
| 18 | Dead code: multiple unused functions (~615 lines) | cas.py:7995/8039/20923/20462/9462+ | Fixed |

## Made Changes (cas.py + vpn.py) - Session Fixes
1. **Fixed NameError `SESSION_CONFIG`** in `play_session_core` (mines/tower crashed on bet): definition sat below `if __name__ == "__main__"` block, moved above it.
2. **Restored `handle_change_mines` 1:1 from cas_host.py**: decorator `@dp.callback_query(change_mines)` was missing in cas.py, so the button did nothing. Host version adapted `bonus_balance` to `shrx_balance` for dual-currency refund.
3. **vpn.py syntax fixes (external agent damage)**: unclosed bracket of `InlineKeyboardMarkup` in deposit_crypto; promo handler split into `@ dp` line, bare `async`, and separate `def`.
4. **vpn.py connection-guide rebuild**: DB-query code was pasted inside `text = (...)` string assembly with misaligned if/else; restored as sequential code, `text +=` using `vpn_link` moved inside `if` branch (otherwise NameError without active subscription).
5. **vpn.py structure un-nested**: lines 539-end were indented one level inside `callback_deposit_crypto` (handlers never registered, `main()` and `if __name__` unreachable). Removed exactly 4 leading spaces per non-empty line; bot is startable again.

## Made Changes (cas.py) - Top Players SHARX Toggle
1. **3 independent marks in top**: sort row (turnover/games/win/multiplier) keeps its mark even when SHARX selected (earlier selecting SHARX wiped all sort marks); period mark and SHARX mark are independent.
2. **SHARX is now a toggle** (`top_shrx` flag): first press shows SHARX top with `danger` style; second press returns to real-money top by previously selected base sort with default stats, style switches to `success`. Earlier re-press did nothing.
3. Sort button press exits SHARX mode; period switch preserves current mode. `stats_sharx_command` opens with base sort turnover + shrx=True.

## Made Changes (cas.py) - SHARX Currency as Independent Top Dimension + Full /stats_sharx
1. **SHARX is now a currency layer over any top metric**: sort buttons (turnover/games/win/multiplier) change metric and KEEP current currency; SHARX button toggles currency only, keeping current metric. Effective sort key = `shrx_{metric}` when SHARX on (`shrx_turnover`, `shrx_games_count`, `shrx_max_win`, `shrx_max_multiplier`).
2. `get_top_users`: extended valid_fields with shrx variants; SELECT now returns `{field} AS sort_val` so rendered value matches the sorted column.
3. `render_top_text`: titles/values for shrx variants ("��� �� ... (SHARX)", values in diamonds); row unpack updated to 11 fields.
4. **save_game_results now tracks `shrx_max_win` and `shrx_max_coeff`** (columns already existed in schema but were never written): profit = bet*(coef-1) recorded per shrx win.
5. **Rewrote /stats_sharx** as full admin statistics mirroring /stats with SHARX data: users block (+active players 24h, users holding SHARX), finances block (total/avg/max balance, total issued), games block (count, turnover, winrate, avg bet, record win/multiplier), top-10 by SHARX balance with leagues. Removed blocks: invoices, referral system, XP/leagues, league distribution, top XP, top invites.

## Made Changes (cas.py) - Decimal Money Quantization (P8)
1. **All balance writes are now float-error-free**: added `q2()` helper (Decimal(str(x)).quantize(0.01, ROUND_HALF_EVEN)) and applied it to every users-table money write: set_user_balance, save_game_results (balance/shrx_balance/bets/amount_wins/amount_loses/max_win/wager/shrx_bets/total_shrx_earned/shrx_max_win), league rewards, deposit/withdraw increments (SQL-side `ROUND(balance +/- ?, 2)`), dice win/lose helpers, ref-bonus withdrawal, daily/cashback bonus claims.
2. **One-time startup cleanup in init_db**: ROUND(COALESCE(col,0),2) for balance/shrx_balance/bets/shrx_bets/amount_wins/amount_loses/total_shrx_earned - fixes legacy dirty float values like 0.19999395 shown as 0.20$ but rejected on bet.
3. Storage stays REAL on purpose: SQLite has no DECIMAL type; TEXT migration rejected as high-risk/low-gain. Rule for new code: balance writes only via q2() or SQL ROUND(...,2).

## Made Changes (cas.py) - DB-Backed Game Sessions (P9)
1. **Active game sessions now survive bot restart**: new table `active_sessions` (user_id PK, JSON snapshot, updated_at) + `GameSessionMiddleware` on message and callback_query observers.
2. Middleware pre-pass: if FSM storage (MemoryStorage - wiped on restart) is empty and a DB snapshot with `game_active=1` exists, FSM data is hydrated automatically. Post-pass: if FSM contains session keys (game_active/bet amounts/positions), snapshot is upserted; when game ends (game_active falsy) or state is cleared, the row is deleted.
3. Zero per-handler changes: covers mines, tower, collector, jaba and any future game that uses `game_active`. Short text-input FSMs (bet amounts, payment/withdraw, admin broadcast) intentionally stay in FSM - re-entering one number after restart is harmless.
4. Known limitation: FSM *state* itself (e.g. MinesStates.in_game guard in change_mines) is not restored on hydration, only the data dict; guards based on get_state() fail open after restart.

## Made Changes (cas.py) - Full SQLiteStorage for aiogram FSM (P9 finalized)
1. **Replaced GameSessionMiddleware with native SQLiteStorage**: implements `aiogram.fsm.storage.base.BaseStorage` (aiogram 3.27), stores per-key (state, data) in `fsm_storage` table with composite PK (bot_id, chat_id, user_id, thread_id, destiny, part). NULL thread_id normalized to `-` for PK safety. UPSERT via ON CONFLICT.
2. **ALL FSM states and data now survive bot restart** � not just games: PaymentStates, WithdrawStates, BetChoice, BetChoice amounts, admin broadcast states, channel post states � everything. State names (e.g. `MinesStates.in_game`) persist too, so `get_state()` guards work after restart without any hydration logic.
3. **Removed GameSessionMiddleware**, `load/save/clear_game_session` helpers, and `active_sessions` table � all superseded by SQLiteStorage. Zero per-handler changes needed.
4. **Dispatcher** created with `storage=fsm_storage` (moved `DB_PATH` above Dispatcher construction for dependency order). `PRAGMA journal_mode=WAL` for write concurrency. Storage has persistent connection (lazy init, closed on shutdown via `dispatcher.storage.close()`).
5. Known: table `fsm_storage` grows one row per key-part per user-chat (~2 rows per active FSM user) � negligible; `state.clear()` leaves NULL state + `{}` data row (harmless).

## Made Changes (cas.py) - Wager Reset on Low Balance (P9a)
1. **P9a implemented**: after every `save_game_results` call, checks if user's real balance < 0.10$ AND no active games exist in `fsm_storage` (single query via EXISTS subselect on `game_active": true`). If both conditions true > wager and wager_start reset to 0.
2. This prevents users from being locked in unfulfillable wager requirements when they've lost their balance and have no active games to complete it.

## Made Changes (cas.py) - Game Results Logging (P35)
1. **P35 implemented**: `save_game_results` now accepts `game_type` parameter and inserts into `game_results_log` with game_type + currency ("real"/"shrx") columns. ALTER TABLE migrations in init_db add these columns if missing.
2. Updated all 12 callers: collector (take/part/spin) > "collector", keno > "keno", play_core > passes `game` param (dice/football/basketball/darts/bowling), mines > "mines", tower > "tower". Unknown callers keep default "unknown".
3. INSERT includes: user_id, game_type, bet_amount, amount_win (profit on win), amount_lose (bet on loss), coefficient, currency.

## Made Changes (cas.py) - P11 Wager Fix + P24 FUNS Currency
1. **P11**: new users start with balance=0, wager=0, wager_start=0 (schema defaults changed from 10 to 0). Deposit handlers (check_invoices, successful_payment) set wager=wager_start=deposit*3. Starting shrx_balance remains 100 (schema DEFAULT 100).
2. **P24 FUNS currency**: added columns funs_balance (DEFAULT 1000), funs_games/wins/losses/bets/amount_wins/amount_loses/max_win/max_coeff via ALTER TABLE migrations. save_game_results: three-way branch (real/shrx/funs) for settle, stats tracking, and UPDATE. get_top_users: added funs_turnover/funs_games_count/funs_max_win/funs_max_multiplier fields; SELECT now includes funs_balance. render_top_text: titles and values for all funs sort variants.

## Made Changes (cas.py) - P14 Help Button Rework
1. **P14 implemented**: "������" button now shows user's personal stats (balance/SHARX/FUNS, games, wins, losses, winrate, turnover, won, profit) instead of "bot in development" message. Added "��� ����������" button > shows same stats + "����������" and "������� ���" sub-buttons (placeholders for P29/P30). Back button returns to help screen.

## Made Changes (cas.py) - P27/P27a Stats Won/Lost/Profit + RTP
1. **P27**: added `shrx_amount_wins` and `shrx_amount_loses` columns (ALTER TABLE migration). save_game_results tracks them in the SHARX branch (profit on win, bet on loss). /stats_sharx now shows: ��������, ���������, ������ (won-lost), RTP%.
2. **P27a**: RTP% added to both /stats and /stats_sharx: `(������ + �������� ? ���������) / ������ ? 100`.

## Made Changes (cas.py) - Help Stats, My Stats, Transactions, Game History, /stats_funs
1. **Updated wins/loses premium emoji IDs** to 5449683594425410231 / 5447183459602669338.
2. **"������" button**: now shows general bot statistics (users/24h, games/24h, turnover, withdrawals) with tree-style formatting (+/L) and premium emojis.
3. **"��� ����������" button** moved to 3rd row in keyboard. Shows personal stats matching /����� format: deposits, withdrawals, games, turnover, winrate, won, lost, profit, max coefficient, max win. Uses premium emojis (wins/loses).
4. **my_transactions callback**: shows last 10 deposits (deposits_log) and withdrawals (new wintdraw_log table) with dates.
5. **my_game_history callback**: shows per-game-type aggregated stats from game_results_log (game type, count, turnover, profit, currency).
6. **wintdraw_log table** added to init_db for tracking withdrawals.
7. **/stats_funs command**: full admin statistics for FUNS currency (users, games, turnover, won/lost/profit, RTP, top-10), mirrors /stats_sharx.

## Made Changes (cas.py) - Help/Stats/Transactions/History Refined
1. **helps**: now uses edit_text (not answer), adds 24h turnover, all text wrapped in `<b>` bold.
2. **my_stats**: all bold, matches /stats format (deposits, withdrawals, games, turnover, winrate, won/lost/profit, max coeff, max win). Button in 3rd row.
3. **my_game_history**: full keyboard like play menu (all game types with premium emojis), clicking game > detailed per-game stats (bets, wins, losses, winrate, max multiplier, turnover, won, profit).
4. **my_transactions**: paginated (5 per page), clickable first_name, filter buttons (��������/������ toggle, at least one active), hide/show date toggle, back to my_stats.
5. **Reverted wins/loses emoji IDs** back to original 5330502087367212278 / 5327847754628609325.
6. **AGENTS.md**: added rule � all user-facing text MUST be wrapped in `<b>` bold tags.

## Made Changes (cas.py) - Transactions Fix, Game History, /check Admin, USDT Emoji
1. **Transactions**: fixed date toggle state persistence (callback_data preserves all 3 states), filter toggle logic simplified (dep/wd/all), primary style for selected filters, success/danger for show/hide date.
2. **Game history**: added roulette and russianroulette to keyboard (matching MAIN_KEYBOARD).
3. **USDT_EMOJI** added as premium emoji constant (`<tg-emoji emoji-id="5248859543238912927">$</tg-emoji>`).
4. **helps**: now deletes old message and sends new (not edit, since photo may be present).
5. **Admin /check command** replaces old "����" command: `/check user_id [usdt|sharx|funs|games|transactions]` � shows simplified stats per currency, game history with keyboard, or transaction history with filters.
6. **Admin callbacks**: admg_ (per-game stats for any user), admt_ (transaction history for any user).

## Made Changes (cas.py) - Favorite Game, Tree Formatting, /����� Rewrite
1. **Favorite game** added to /����� and "��� ����������": queries game_results_log for most played game_type per user.
2. **Tree formatting** (+/L) in /�����, my_stats, and helps: �������, ����, ������� blocks with structured indentation.
3. **USDT_EMOJI** used instead of $ in /����� and my_stats.
4. **/����� rewritten**: more detailed with balance (3 currencies), finance block, games block (with favorite game), wins/losses/profit, records. All bold.
5. **my_stats rewritten**: same format as /����� with 3-currency balance block, favorite game, tree formatting.

## Made Changes (cas.py) - P26 Emoji Fix, P25 Top SHARX|FUNS, P32 Balance Line
1. **P26**: premium emojis (diamond, ??, USDT) moved outside `<code>` tags in stats_sharx, stats_funs, /stats, helps, transactions, balance commands. Monospace text no longer breaks premium emoji rendering.
2. **P25**: top keyboard now has SHARX|FUNS row (mutual exclusion, SHARX=danger when active, FUNS=danger when active, both=success when neither). top_controls handles funs toggle, eff_sort uses funs_ prefix.
3. **P32**: balance command shows one-line balance: `balance $ � shrx ?? � funs ??` with premium emojis outside code.

## Made Changes (cas.py) - P31 Reply Keyboard, P33 Wallet, P34 Clickable Names
1. **P31 reply keyboard**: added ReplyKeyboardMarkup with 3 buttons (�������/������/����). Each handler: checks for active games (via fsm_storage query), shows cancel_game warning if active, otherwise performs action. "������" > MAIN_KEYBOARD, "����" > start_keyboard with balance, "�������" > wallet screen with ���������/������� buttons. Messages deleted on action.
2. **P33 wallet screen**: shows balance in one line (USDT/SHARX/FUNS), ���������/�������/����� buttons.
3. **P34 clickable first_name**: /����� now shows clickable first_name via tg://user?id= link.

## Made Changes (cas.py) - xRocket Payment Support
1. **xRocket added as payment method**: separate buttons for CryptoBot and xRocket in deposit/withdraw keyboards. xRocket handlers reuse CryptoPay API (same backend, different label). Both show "CryptoBot / xRocket � (3%)" in info text.
2. Updated deposit keyboard: CryptoBot | xRocket in one row, Stars below.
3. Updated withdraw keyboard: CryptoBot | xRocket in one row, Stars below.
4. Updated all payment info texts to mention both CryptoBot and xRocket.

## Made Changes (cas.py) - Full xRocket API Integration
1. **xRocket client class** added: XRocketClient with create_invoice, get_invoice, create_withdrawal, get_balance, get_withdrawal_fees methods. Uses aiohttp with Rocket-Pay-Key header auth.
2. **xRocket deposit**: POST /tg-invoices with amount, currency="USDT", description. Returns payment link displayed as inline button.
3. **xRocket withdrawal**: same flow as CryptoBot (deduct balance, notify admin for manual processing).
4. **Merged handlers**: process_multicurrency_invoice now checks payment_method in state data � routes to xRocket API or CryptoPay accordingly. Removed duplicate handler.
5. **XROCKET_TOKEN** added to config constants.

## Made Changes (cas.py) - FUNS Currency Selection in Games
1. **Removed USDT_EMOJI/FUNS_EMOJI constants**: all usages replaced with EMOJI['usdt'] / EMOJI['funs'] dict keys. Fixed wrong fallback keys in funs top titles.
2. **helps**: delete+send with HTML fallback (plain text on TelegramBadRequest), saves main_msg_id.
3. **Top and helps save main_msg_id** after sending new message - reply buttons can now delete the actual current message.
4. **stats_sharx**: renamed "����� ������ SHARX" to "����������", added "����� ������ (� ������������)" = earned + 100 per user.
5. **FUNS currency selection in games**: build_bet_menu now has three-way mode (real/SHARX/FUNS) - FUNS: min 100, max 50000, buttons 100-5000, funs balance display. Toggle row SHARX|FUNS with primary style when active and premium emoji icons (sharx 5291970372386707834, funs 5395765764697369708). Mutual exclusion in toggle handlers (new toggle_funs).
6. **play_core FUNS support**: reads use_funs from state, FUNS emoji currency, no XP for funs games, settlement via save_game_results use_funs, balance display from funs_balance, no SHARX rewards, games NOT sent to channel (per plan).
7. **4 hardcoded game menus** (football/basketball/bowling/darts): single SHARX toggle replaced with SHARX|FUNS pair.
8. **get_user_balance** now returns funs_balance.
9. **Daily Jackpot system (P37)**: two DB tables (jackpot_rounds + jackpot_participants), 1.5% contribution from qualifying bets (loss OR win >= 1.35x), auto-start round on 5 participants OR pool >= 0.10$, 24h duration, weighted random draw (5 places, chances by turnover), x5 wager on prizes, progress bar UI with USDT/SHARX/FUNS toggle, channel broadcast + DM winners, background task checks expired rounds every minute.
10. **Jackpot: daily→weekly (86400→604800s)**: changed JACKPOT_DURATION, button text "Еженедельный джекпот", all UI texts updated.
11. **Jackpot: fixed InlineKeyboardButton crash**: replaced invalid `style="secondary"` with `None` on currency toggle buttons.
12. **Emoji games: fixed repeat keyboard routing**: play_core now uses `build_repeat_keyboard(game)` instead of hardcoded `place_{amount}` which always went to dice handler. All games (football/basketball/bowling/darts/RR/fishing) now repeat correctly via their own `repeat_cb`.
13. **Game names in Russian**: added `title` to all GAME_CONFIGS entries (Football→Футбол, Basketball→Баскетбол, Bowling→Боулинг, Darts→Дартс, RR→Русская рулетка, Fishing→Рыбалка, Slots→Слоты, Keno→Кено, Twist→Твист). "Игра: «football»" → "Игра: «Футбол»".
14. **Bet button always visible**: `build_bet_outcome` now includes "Поставить" button when choices are pre-selected (e.g. after returning from result screen).
15. **Max 4 outcomes (no 0.9x)**: all games capped at 4 selections, removed 5th coefficient (0.9x for football/basketball, 1.19x for bowling/darts).
16. **Mines/Tower SHARX/FUNS toggle**: added USDT|SHARX|FUNS currency toggle row to bet amount keyboards for both mines and tower, with `toggle_mines_cur_*` and `toggle_tower_cur_*` handlers.
17. **Unified message ID cleanup**: added `_cleanup_game_msg` helper that deletes BOTH `user_message_ids[user_id]` AND `game_message_id` from state on every game entry. Applied to all 11 game entry points (dice/twist/collector/keno/RR/fishing/football/basketball/bowling/darts/mines/tower). Fixed double-delete bug in mines/tower. `_cleanup_user_msgs` now also cleans in-memory `user_message_ids`. Mines/tower toggle handlers now clear `game_message_id` from state.
18. **Mines/Tower flow rebuilt like dice + full currency support**: 
    - `_cleanup_game_msg` now also deletes DB `main_msg_id` (all three trackers cleaned on entry).
    - Text-mode bet input (`process_bet_input`/`process_tower_bet_input`): validates first, no longer deletes the menu before validation, then EDITS the menu message into the game board (dice pattern: one message throughout) instead of sending a new one. Per-currency limits (real 0.1–200$, SHARX 10–50000, FUNS 100–50000).
    - Fixed NameError crash in `start_game_after_bet` (`chat_id` undefined) which froze the bet screen when a stale active game existed; cancel dialog now shows correctly.
    - Currency everywhere in mines/tower: preview boards, session start texts/keyboards (`session_start_commit` now computes per-currency balance and injects use flags), boards, cashout/full-win/lose screens, "Забрать/Ставка" buttons (`cur_sfx`: `$` for real, none for SHARX/FUNS; balance emoji per currency).
    - Fixed real bugs: `handle_white_click` tower full win crashed with undefined `use_shrx`/`funs_balance` (no payout at all in some currencies); mines full-win payout credited only real balance (`set_user_balance` with wrong args); `handle_mine_cashout`/`tower_cashout` win display showed real balance; tech-works refund messages showed dollar emoji for SHARX/FUNS refunds.
    - `handle_start_mines`/`handle_start_tower` now use real chat id (`message.chat.id` instead of `from_user.id`).
19. **Stuck mines/tower menu fixed**: `handle_mines`/`handle_tower` now delete the clicked play-menu message (like dice). `handle_fixed_amount` answers the callback and, if FSM mode is lost (stale menu after /start or restart), alerts "Сессия истекла" and deletes the dead message instead of silently doing nothing. All mines/tower preview screens (`start_game_after_bet`, `start_tower_after_bet`, `start_game_after_bet1`, `start_tower_after_bett`) now fall back to delete+send-new (updating `user_message_ids`) when `edit_text` fails, so no message ever gets stuck.
20. **Game menu = main message**: added `_game_entry_msg` helper used by all 12 game entry points (dice/twist/collector/keno/RR/fishing/football/basketball/bowling/darts/mines/tower). On game entry it now deletes ALL old messages (in-memory, game_message_id, DB main_msg_id, emoji_msg_id), re-sends the emoji message (EMOJI["game"]) and sends the bet menu which is SAVED as `main_msg_id` in DB. As a result /start and all reply buttons (Меню/Кошелек/Играть) correctly delete the bet menu as the main message.
21. **Unified currency toggles everywhere**: removed separate `toggle_mines_cur_*`/`toggle_tower_cur_*` callbacks and handlers. Mines/tower menus (entry, `show_game_menu_mines`, `handle_tower_show_menu`) now use the shared `build_bet_menu` with `toggle_shrx`/`toggle_funs` like all other games. `handle_tower_show_menu` no longer wipes `use_shrx/use_funs` via `state.clear()`. Fixed corrupted `create_leagues_keyboard` (referenced undefined vars with leftover toggle buttons). Fixed real bugs: duplicate broken `set_user_balance` refund after tech-works refund in 3 handlers (double refund on real, NameError/lost FUNS refund on FUNS); `handle_cancel_game` refunded only real balance; `collector_spin` deducted bet and credited instant payout only on real balance (balance check was real-only too).
22. **Bug batch (SHARX/FUNS + collector + keno + jackpot)**:
    - `_render_mines_start` signature fixed (session_start_commit passes game_mode) — crashed on SHARX/FUNS mines/tower start.
    - Stale `game_active` session: entering mines/tower now AUTO-CANCELS the stuck session (refund to correct currency via `_auto_cancel_stale_game`) instead of spamming "Игра уже запущена" dialogs.
    - `handle_bet_keno`, `handle_bet_keno1`, `handle_bet_twist1` created (were missing → keno didn't open, text input crashed).
    - `back33` (dice result "Назад") showed "Ошибка" — `_back_show` now falls back to `build_bet_menu` when no outcome config exists (menu includes SHARX/FUNS).
    - `show_` amount menus (twist/RR/collector/keno/fishing) now built via `build_bet_menu` — SHARX|FUNS toggle row present. RR forced to real (usd_only).
    - Collector: `render_collector_text`/`render_line` ported from cas_host (were missing → NameError), COLLECTOR_SYMBOLS/WEIGHTS defined, "Ставка" and "Потенциальный выигрыш" lines in blockquote, buttons show plain currency (no raw tg-emoji), currency-aware everywhere.
    - play_core pre-bet/result screens: "Ставка" and "Потенциальный выигрыш" wrapped in blockquote.
    - My stats: removed parentheses from (SHARX)/(FUNS) title suffix.
    - Jackpot: premium progress bar (create_progress_bar), premium emojis in caption, SHARX|FUNS toggle keyboard (default real, click again to switch back).
    - Bio bonus texts: "Ежедневный розыгрыш 5000" → "Еженедельный джекпот" in promocode/bonuses/bonus_info screens.
    - Leagues: cashback now 1–10% by league (ghost→divine), rakeback (turnover bonus) uses the old 0.25–3% league percentages.
23. **Critical fixes: mines not opening, dice crash after bet, refund double-spend**:
    - `build_mines_board()` was missing entirely (lost in refactor) → mines/tower "Играть" crashed with NameError AFTER `play_session_core` already deducted the bet. Function restored.
    - `Игра: <Кубик>` in play_core bet texts parsed as HTML tag → TelegramBadRequest "Unsupported start tag" crashed the whole play flow (pre-bet edit, roll and settlement never ran). Changed to `«Кубик»`.
    - Stale-game auto-cancel now guarded by `game_cashouts.processed` flag: refund happens only ONCE per session; refund paths (auto-cancel, cancel_game) mark processed=1; loss/full-win end paths mark processed too, so a refunded bet can never be replayed on its old board. Board message is deleted on auto-cancel.
    - cancel_game refund message shows correct currency emoji.
24. **Game-logic batch fixes**:
    - `session_start_commit` crashed with "update_data got multiple values for 'game_active'" (state_data already contained game_active) → game_id never saved → mines/tower cashout for SHARX/FUNS always answered "Уже забрано". Duplicate keys are now popped.
    - Football/basketball result was `random.choice(outcomes)` independent of the actual dice animation. Now derived from dice value: football 1=мимо, 2/6=штанга, 3/4/5=гол (center/ugol/shtanga), basketball 1/2=отскок, 3=застрял, 4=близко, 5=прямое, 6=с краем.
    - `_fishing_koeff(None)` pre-roll crash fixed (returns None → "?" displayed); `_slots_win` handles int choices.
    - Russian roulette: outcome selection screens now show selected currency (was hardcoded real); usd_only removed.
    - My stats (SHARX/FUNS): Макс. коэффициент/выигрыш now read shrx_*/funs_* columns.
    - All game amount displays now use `_fa()` (25 instead of 25.00, .2f for fractions).
    - Mines/tower start texts fully bold; all emoji outcome re-click screens guarded against "message is not modified"; back33+ clears selected outcomes.
    - `has_duckwin_name` calls fixed (single arg).
25. **Daily bonus notification spam fixed**: `notify_bonus_users` (every-10-min job) crashed on `UPDATE bonus_log ... ORDER BY ... LIMIT 1` (unsupported in SQLite) → exception → transaction rollback → `bonus_created_at` never saved → same user re-notified every 10 minutes. Fixed: per-user try/except, commit after each user, valid subquery for marking bonus_log sent, and notifications only sent when total bonus >= 0.10$ (DAILY_BONUS_NOTIFY_MIN) to avoid micro-amount spam.
26. **Removed emoji first-message + reply keyboard; mines callback fixed**: the emoji message and REPLY_KEYBOARD removed everywhere (/start, wallet, play, menu, game entry) — now only ONE main message exists (edited in place, or deleted+resent when photo↔text switches; Telegram API does not allow editing a photo message into a text message). Old emoji messages are cleaned up on /start via stored emoji_msg_id. Fixed critical decorator theft: `@dp.callback_query(call.data == "mines")` was attached to the `_mark_game_processed` helper after an edit, so the mines callback silently did nothing; decorator restored on `handle_mines`.
27. **/start now cleans deposit/withdraw/ref/bonus/jackpot screens**: those handlers saved the new message id only in the in-memory dict, so /start (which reads DB main_msg_id) couldn't delete them. Added `_register_main_msg` helper (in-memory + DB) used by deposit, withdrawal, ref_program, bonuses and the jackpot edit-fallback path.
28. **session_start_commit crash, mines display_balance, balance 0 on bet amount click fixed**: (a) `state_data` already contained `game_type`, then `game_type=game` was passed as explicit kwarg → `TypeError: got multiple values`. Fixed by popping `game_type` from the copy. (b) `handle_mine_cell` used `display_balance` in the result text but never defined it → `NameError`. Added computation after currency flags. (c) `start_game_after_bet` and `start_tower_after_bet` used `message.from_user.id` to fetch balance, but when called from `handle_fixed_amount`, `message` is `callback.message` whose `from_user` is the bot → balance always 0. Fixed: `handle_fixed_amount` now saves `owner_id=callback.from_user.id` in state; both functions use `data.get("owner_id")` instead.
29. **Collector, text commands, /start guard, safe deletion, cancel_game**: (a) Collector: removed blockquote/quote wrappers, removed "Потенциальный выигрыш" line, removed icon_custom_emoji_id from play/take/part buttons, fixed bank display to show currency. (b) Text commands: added missing `@dp.message` decorators for `handle_text_tower` ("башня"/"tower") and `handle_mines_regex` ("мины"/"мин") — they were dead code. Fixed currency awareness (use_shrx/use_funs) and bold wrapping in both. (c) /start active game guard moved BEFORE `_cleanup_user_msgs` so game message is not deleted when user has active game; removed duplicate block. (d) Safe deletion: `show_game_menu_mines` and `show_game_menu_keno` now try/except edit_text with fallback to delete+send. (e) `cancel_game`: added `jaba_bet_amount` for collector refund, `<b>` on "Игра завершена", `_fa` on refund amount. (f) Mines/tower win/loss messages now use `_fa(){cur_sfx}` instead of hardcoded `:.2f$`.
30. **Weekly jackpot redesign**: Added `_fmt_jackpot_time(seconds)` — formats time as "Xd Xh Xm" instead of "Xh Xm" (e.g. "6д 2ч 36м" instead of "150ч 36мин"). Improved caption layout: pool shows percentage, `_fa()` formatting, `<code>` tags for numbers, cleaner structure. "Условия" changed to "выигрыш или проигрыш ≥1.35x" (was reversed).
31. **CRITICAL: Fixed SHARX credited instead of FUNS + Mines cell index bug + XP/league leak**: (a) `save_game_results` in mines, tower, collector, keno was called without `use_funs`/`use_shrx` → fell into `else` branch crediting SHARX reward on every FUNS bet. Added `use_funs=use_funs, use_shrx=use_shrx` to all 8 call sites. (b) `build_mines_board()` and `create_mine_keyboard()` generated `mine_cell_{i}_{j}` (two numbers) but `handle_mine_cell` parsed `split("_")[-1]` (only column). First click always revealed wrong cell. Fixed: both generators now use `mine_cell_{i*5+j}` (flat index). (c) `add_user_xp` called without currency guard in session games (mines, tower, collector, keno) → FUNS/SHARX bets awarded XP and triggered league promotions. Added `if not use_shrx and not use_funs` guard to all 10 calls. (d) Jackpot: removed erroneous % from bank display.
32. **Mass crash fixes: TWIST, collector, keno, tower**: (a) Added missing `TWIST_HEARTS`, `TWIST_MULTIPLIERS`, `SPECIAL_MULTIPLIERS` constants from cas_host.py — twist game was completely broken. (b) `collector_spin`: `use_shrx`/`use_funs` used before defined → `UnboundLocalError`. Moved `data.get()` before first use. (c) `collector_part`: `_cur_s` used in buttons before defined → `UnboundLocalError`. Moved `_cur_emoji_sfx` call before button construction. (d) `_keno_win`/`_keno_koeff`: passed raw dict to `_keno_actual_result` which expected list of ints → `TypeError: unhashable type: 'dict'`. Added dict unwrapping for both `choices` and `result`. (e) Added missing `handle_keno_level` function (was only in cas_host.py) — keno risk level button was broken. (f) `handle_konfirm_keno`: balance always showed real $, play button showed hardcoded `$` — added currency-aware display with `_cur_emoji_sfx`. (g) Tower loss message used `balance` (real) instead of `display_balance` (correct currency). (h) Play buttons: removed "SHARX"/"FUNS" text suffix — now shows just amount + `$` for real, plain number for SHARX/FUNS.
33. **Navigation: always send new message on back/show**: `_back_show`, `handle_show_game`, `back` now always delete old message and send new one (instead of editing). New message ID saved to both in-memory and DB via `_save_user_msgs`. Russian roulette no longer resets currency on back. Top players: `$` replaced with `EMOJI['usdt']`.
34. **Currency emoji fixes + fishing/slots improvements**: (a) Mines/tower channel notification texts: replaced hardcoded `$` with `cur_sfx` in all 4 channel texts (tower loss, mines loss, mines cashout, tower cashout). (b) `show_game_menu_keno`: added currency-aware display — balance shows correct currency, bet amount uses `_cur_s`, play button uses `_fa`. (c) Fishing pre-roll: removed "Выбранный исход", "Коэффициент", "Потенциальный выигрыш" lines for fishing game (no fixed outcomes/coefs). (d) Fishing rules: text fully wrapped in `<b>` tags. (e) Slots: added `edit_source_message` to `slot_spin` so pre-roll edits in place.
35. **Jackpot redesign + text command fixes + state reset + FUNS balance**: (a) Jackpot: progress bar now shows TIME remaining (empty at start, full at draw), gift emoji after bar, "До розыгрыша" on next line, removed "Прогресс:" label. Conditions: ≥1 bet + bio signature, "в оборот: все проигрыши или выигрыши ≥1.35x". Buttons: row 1 = "Проверить участие", row 2 = SHARX/FUNS toggle, row 3 = "Назад" + "Правила". Added jackpot rules handler with full description. (b) Russian roulette text command: fixed NameError `choices` → `choice` (was `choices=choices` but variable is `choice`), added missing keywords `rus`/`револьвер`. (c) Added missing twist text handler (`твист/twist <amount>`) and collector text handler (`кол/col <amount>`). (d) Fishing text command: added missing keywords `рыба`/`fishing`/`рыбалка`. (e) Slots: fixed balance check to account for `use_funs` (was checking USD balance for FUNS users). (f) State reset: `back` handler now calls `state.clear()` + clears `user_selections`. `_back_show` now sets `current_mode` for all games (not just fishing). `back4` clears `slot_selected`/`collector`/`current_mode`. `back8` clears `slot_selected`. `back_profile`/`back_bonuses` now accept `state` and clear it. (g) Fixed `reset_button_states()` called without `user_id` in `handle_back_button`. (h) Fixed hardcoded `$` in dice back buttons, slots bet buttons, jaba rules text — all now use `_cur_s`. (i) Dice back button balance display: unified to use `_cur_emoji_sfx` for all currencies (was showing `EMOJI['dollar']` for SHARX). (j) Slots back8: balance display now currency-aware with `_fa()`.
36. **Mass bugfixes: RR HTML, collector crash, keno image, twist edit, jackpot premium, tower custom bet**: (a) RR bullet selection: fixed HTML tag mismatch `</blockquote></b>` → `</b></blockquote>` causing TelegramBadRequest. (b) Collector: `message_text` → `text` in `collector_spin` (variable was named `text` at definition). (c) xRocket emoji ID updated to `5415897719522744378`. (d) Twist: added `edit_source_message` to play_core call so pre-roll edits in place. (e) Fishing: "Смотрим результат" → "Смотрим улов". (f) Slots: `_slots_choice_text` and `_slots_outcome_line` now use emoji strings instead of text names (e.g. 🍇🍇🍇 instead of "3 винограда"). (g) Keno: fixed choices wrapping bug (dict was wrapped in list by play_core, breaking all `.get()` calls); pre-roll now shows like fishing format (no koeff/potential win); added keno board image generation + sending; added `show_kenoo` callback handler; both keno play handlers now pass `edit_source_message`. (h) Jackpot: premium progress bar with tg-emoji (start/mid/end segments), removed percentage, single `\n` after bank, removed conditions text, added participation status with bio check, tree-style info with ├/└ for turnover/chance, bio requirement shown in blockquote. Fixed `<ваш_юзернейм>` HTML parse error in rules. (i) Tower/mines bet menu: added "Своя сумма" button + `custom_bet_input` callback handler.
37. **Audit pass — critical crash/corruption fixes**: (a) play_core: both fallback paths (edit_source=None and state=None) now save message_id via `_register_main_msg` — previously unsaved messages leaked on every text command game. (b) twist: SHARX/FUNS games no longer award XP (was always calling `add_user_xp` regardless of currency) — same leak that was fixed in play_core. (c) twist: FUNS games no longer sent to channel (matches play_core behavior for `not use_funs`). (d) `back` handler: `edit_media` success now returns immediately — previously fell through to `msg.message_id` causing `NameError` when `msg` was undefined. (e) `back4` fallback: saves message_id via `_register_main_msg` (was lost on restart). (f) `back8` (slots menu): replaced in-memory `user_message_ids` write with `_register_main_msg` for DB persistence. (g) `save_game_results` call in twist: `is_win=total_win_amount` (float) → `is_win=total_win_amount > 0` (bool) — was working by coincidence via Python truthiness.
38. **Win condition fix: koeff >= 1 for real win** + repeat_keno cleanup: (a) twist: `is_win=total_win_amount > 0` → `is_win=total_win_amount > amount` — multiplier 0.1 (2 matching hearts) was counted as "win" despite net loss of 90% bet, inflating win stats. (b) fishing: `won = chosen in ("sapog","banka") or not fish_escaped` → `won = (not fish_escaped) and (koeff >= 1)` — sapog (0.1–0.2x) and banka (0.2–0.5x) were counted as wins despite koeff < 1. (c) keno: `_keno_win` now also checks `_keno_koeff >= 1` — low/1-number bet gave x0.675 but was counted as win. (d) `save_game_results`: added `elif coef > 0:` branch for partial return on loss — when koeff > 0 but < 1 (fishing sapog/banka, keno low multipliers), balance now correctly credits the partial payout even though it's a statistical loss. (e) `repeat_keno`: removed duplicate balance/cooldown checks that duplicated `handle_keno_amount_message` logic.

## Made Changes (miner.py, hearts.py) — Auto-check + Top fixes
39. **Silent auto-check + hearts checks active links**: (a) Miner: `check_sponsors_background()` gets `silent=False` param — when `True`, skips ALL `bot.edit_message_text()` calls. `_auto_check_sponsors()` now passes `silent=True`. Fixes: back button from top/promo/bonus no longer shows sponsor screen. (b) Hearts: `_auto_check_sponsors_hearts()` now checks ALL links (pending+active+unsub), not just pending+unsub. Previously if all links were in `sponsor_links`, auto-check did nothing → no new `subscription_stats` records → month==week in top. Now detects `not_counted` → `subscribed` transitions and records them. (c) Miner: `remaining_links` kept for re-check (including `not_counted`), `display_links` excludes `not_counted` from keyboard only.
40. **Fixed sponsor list loop**: `all_current` now includes both `subscribed` AND `not_counted` links (was: subscribed only). Without this, `not_counted` links were never saved to `sponsor_links`, so PIARFlow `/sponsors` API returned them as "new" every time user clicked "Start Miner". Hearts already had this correct.
41. **Check button fetches fresh sponsor list**: both miner `check_sponsors_background` and hearts `_piarflow_check_inner` now call `POST /sponsors` before checking, to get the latest list from PIARFlow. Fixes sponsors remaining after subscription due to stale `pending_sponsor_links` in DB.
42. **Miner: empty sponsor screen fix**: the "Subscribe to sponsors" block was shown even when no clickable sponsors remained (only `not_counted` left — user already subscribed, counting pending), producing keyboard with only "Проверить" and blocking the miner forever. The "remaining" branch now gates on `display_links` (clickable sponsors). If only `not_counted` remain, flow falls through to the all-subscribed branch and launches the miner, like hearts already did.
43. **PIARFlow 403 fake-account handling**: `piarflow_request` (miner + hearts) now returns an empty sponsors result instead of raising when PIARFlow responds 403 / "Высокий риск фейкового аккаунта". Every entry point (start miner, X2, free play, check) falls into the existing "нет спонсоров/попыток/времени" fallback instead of hanging forever.
44. **Sponsor check/reward deep refactor (miner + hearts), unified logic**: (a) **Eternal history filter**: `first_time`/`new_notc` now require "never confirmed before" against `sponsor_links ∪ sponsors_completed_links ∪ sponsor_statuses ∪ unsubscribed_links` — a sponsor is counted/paid at most once ever (was: only vs current active+unsub, so re-issued links were paid again). (b) **Promotion rewarded**: transition `not_counted → subscribed` (delayed PIARFlow confirmation) now grants the reward (+15 min miner / +3 throws hearts) in BOTH check modes in both bots; counter `sponsors_active_not_counted` decreases accordingly. (c) **Unified counters**: both branches now use the same rules — `total += first+new_notc`, `active += first+new_notc+returned`, `active_not_counted += new_notc − promoted` (was: miner branch totals differed between partial/all-subscribed paths). (d) **Reward paid at confirmation time** in miner via `add_mining_bonus()` before the write transaction — running miner gets `mine_end_ts +=` (is never reset), stopped user accrues pool. (e) **Miner no longer stops running miners**: the all-subscribed branch previously did `is_active=0, mine_end_ts=now` when no new time appeared, killing a live miner on auto-check; start is now pool-based and leaves running miners untouched. (f) **Fresh `POST /sponsors` removed from check flows (reverts #41)**: checking works purely on links already issued in DB; new links are issued only at explicit points (start/X2/play/penalty keyboard) — fixes sponsors "appearing from nowhere" without visiting them. (g) **`all_current` preserves unsubscribed links** (statuses `subscribed/not_counted/unsubscribed`, minus `completed`) so `sponsor_penalty_loop` still sees them in `status_map` and releases penalties on re-subscription. (h) **Missing-API links don't block the screen**: `remaining`/`display` fall back to stored statuses; links unknown to the API stay in `pending` but never block the miner/start screen. (i) **free-unsub keeps history**: `sponsor_statuses[link] = "unsubscribed"` instead of deleting the entry — re-subscribing to the same link cannot be paid again. (j) **Penalty keyboard** (both bots) filters out `completed` links from fresh issuance. (k) **Miner 7-day throttle removed** from `check_channels_background`: own-channel check no longer sets `sponsor_checked_until = +7d`, which was blocking PiarFlow auto-check for a week. (l) **Hearts manual check aligned with auto check**: checks active links too (promotion detection), `sponsors_total/active` no longer double-count, all-subscribed branch keeps unknown links in pending and only clears `unsubscribed_links` entries confirmed by API. `sponsor_checked_until` in hearts auto-check is now always refreshed (no API spam on every menu open).
45. **X2-check phantom "active with 0 seconds" fixed (miner)**: when `sponsor_action='x2'` the check branch set `is_active=1` without writing any mining time and skipped the time reward entirely — user saw "МАЙНИНГ АКТИВЕН" with 0 seconds, their confirmed sponsors were consumed with no payout, and "Продлить майнер" dead-ended into "У вас закончилось время". Fixed: (a) time reward is now paid on confirmation regardless of start/x2 mode (one-time per sponsor, same as hearts); (b) the x2 branch uses the same pool-based start logic as normal checks — `is_active` is never set without actual time; (c) the post-check screen only shows "МАЙНИНГ АКТИВЕН" when `remaining > 0`, otherwise the honest stopped screen.
46. **Unified own-sponsor orders pool (miner + hearts)**: new shared DB `data/own_orders.db` (tables `own_orders`, `own_order_subs`) — a paid order created ONCE via `/add URL [chat_id] --limit N [--price X] [--title T]` is distributed by ALL pool bots (no more duplicate /add per bot), `/list_own` shows delivery split per bot (miner/hearts/held) and "к оплате = confirmed × price". Lifecycle (owner decision): subscription atomically reserves a slot (`held`, capacity-guarded single-statement INSERT — parallel bots can't overshoot target); unsubscribing before the 24h hold releases the slot (`released`, re-holdable later); surviving the hold sets `confirmed` — a monotonic counter; `confirmed >= target` → order `completed`, never reopens (late unsubs don't reopen it; advertiser pays per confirmed sub). User reward (+15 min miner / +3 throws hearts) paid once per (order, user) in the slot-creating bot by a separate `own_orders_loop` grant pass after confirmation (flag written after payout, retried on failure; the confirming bot may differ from the creating one — reward never "moves" to another game). Orders live in a separate `ORDER_CHANNELS` cache: they appear in own-buttons and count into own subscription stats, but do NOT enter base `CHANNELS` — they never block base own completion/penalty and the one-time `own_reward_given` batch still pays base channels only. Background `own_orders_loop` (180s) confirms/releases holds, pays rewards, refreshes caches; hold creation hooked into `count_new_own_subscriptions` and `sponsor_penalty_loop`. Management: `/off O5` (pause), `/on O5`, `/del O5` (cancel, history kept for reports).
47. **Own-orders: reward immediately + PIARFlow-style penalty for unsubscribing (miner + hearts)**: (a) **Reward is paid at subscription**, not after the 24h hold — `sync_order_holds` grants +15 min / +3 throws right when the slot is created (one-time per order×user, flag written after payout); the `own_orders_loop` grant pass remains only as a retry fallback for `status IN ('held','confirmed') AND rewarded_*=0`. The 24h hold now serves only the advertiser's `confirmed` counter — exactly like PIARFlow pays on `subscribed` and marks `completed` after `SPONSOR_HOLD_SECONDS`. (b) **New `check_order_slots()`**: returns `(ok, new_violation)` for users who unsubscribed from an ACTIVE order channel while holding a slot (held/released/confirmed; trust channels skipped; completed/cancelled orders excluded). `detect_sponsor_violations` folds it into `has_violation` / `is_new_violation` / `show_my_channels` — the standard penalty machinery applies (`sponsor_penalty_notified=1`, miner stopped, free games blocked) WITHOUT writing pseudo-links into `unsubscribed_links`, so base/pf counters (`sponsors_*`, `own_unsubscribed/own_returned`, `own_reward_given`) stay untouched by order-only violations. Penalty return: penalty-loop `else` branch gets a new `else` for empty `unsubscribed_links` — clears `sponsor_penalty_notified` when only an order penalty was active and the user re-subscribed. (c) **«Проверить» in both bots**: order violation shows the penalty screen immediately and sets `sponsor_penalty_notified=1` (blocking play gates); penalty keyboards (`build_penalty_keyboard`, `build_penalty_only_keyboard`) gate on `not my_ok or not order_ok` and show re-subscribe buttons for unsubscribed orders via `own_channel_buttons` — which now shows any order the user is NOT subscribed to (re-join after penalty), while trust channels (check=0) hide once a slot exists.
48. **Sponsor-logic audit: miner vs hearts (4 bugs fixed)**: (a) **Miner: auto-check was blocked for 24h after a successful check** — the "all subscribed" branch wrote `sponsor_checked_until = now + SPONSOR_HOLD_SECONDS`, so the background re-check (the one that grants rewards when the user just subscribed and did not press «Проверить») was disabled for a whole day — this is why hearts credited throws while the miner did not credit minutes. Now `now + 300` (same 5-minute throttle as hearts and as the miner's partial branch). (b) **Miner: wrong toast** — «Подписки восстановлены!» was shown on every check where the miner didn't start, including a plain subscription to new sponsors. The toast now reflects reality: «+N мин начислено!» (new sponsors/own channels), «Запуск майнера!», «Подписки восстановлены!» (only when a real penalty was lifted) or «Готово»; `sponsor_penalty_notified` is read at the start of the check to detect the penalty case. (c) **Hearts: returned links were never removed from `unsubscribed_links` in the partial branch** — after re-subscribing, the user stayed blocked by `has_active_penalty` forever and `sponsors_returned` was incremented repeatedly; the partial branch now rewrites `unsubscribed_links` exactly like the miner's. (d) **Both: global `/stats` piarflow metrics counted by link only** — a link with the `not_counted → subscribed` transition was counted twice and links shared between users were merged; now `COUNT(DISTINCT user_id || '|' || link)`, which matches the per-user block used in `/check` and in the admin withdrawal notice.

49. **Instant PiarFlow unsubscribe penalties via webhook**:
    - Added  in  — sets  on webhook receipt.
    - Modified  to call  for PiarFlow unsubscribe events.
    - Reduced  from 120s/180s to 30s in hearts.py and miner.py — penalty notification now arrives within 30 seconds.


49. **Instant PiarFlow unsubscribe penalties via webhook**:
    - Added apply_penalty_immediate(user_id) in db.py — sets sponsor_penalty_notified=1 on webhook receipt.
    - Modified webhooks.py to call apply_penalty_immediate() for PiarFlow unsubscribe events.
    - Reduced SPONSOR_PENALTY_CHECK_INTERVAL from 120s/180s to 30s in hearts.py and miner.py — penalty notification now arrives within 30 seconds.

50. **Miner weekly top-prize photo fixed**: miner used the shared GIF_PRIZE file_id, which is hearts' photo file_id — Telegram file_ids are per-bot, so send_photo always failed and the channel got only the text fallback. Downloaded the prize image via the hearts token, re-uploaded it through the miner bot to obtain a miner-specific file_id, stored as GIF_PRIZE_MINER in .env; miner.py now prefers GIF_PRIZE_MINER. Also replaced the silent `except: pass` on forward_message with an error print for future debugging.

51. **Tasks bot created (bots/tasks.py)**: new main monetization bot skeleton — currency picker identical to miner (stars/usdt, NULL currency until chosen), Pillow-generated profile card sent as rich message (photo embedded via tg://photo media + h1 title + balance/check table + tg-button "Открыть ферму" + inline keyboard), procedural themed backgrounds (assets/tasks_bg_{usdt,stars}.jpg override supported), DB bots/data/tasks_users.db, env TELEGRAM_BOT_TOKEN_TASKS/TASKS_MINIAPP_URL/TASKS_CHANNEL_URL.

52. **Sponsor pricing + user share (sponsors_core)**: new `sponsors_core/pricing.py` — per-source currency map (SOURCE_CCY: piarflow/flyer/tgrass/mgram/trafsly/botohub=RUB, traffy/linkni=USD), fixed prices for services without API pricing (botohub 0.8₽/env BOTOHUB_PAY_PER_SUB_*, linkni $0.006/env LINKNI_PAY_PER_SUB_USD), RUB->USD via CBR (traffy._usd_rub_rate). API: `price_usd(source, reward)`, `user_share_usd(source, reward)` (= SPONSOR_USER_SHARE, default 25%), `sponsor_share_usd(sp)`. botohub issue_sponsors now fills reward (0.8₽/$ env-aware). traffy webhook now maps status='paid' -> subscribed event with revenue=amount_usd (USD). trafsly check/verify capture `credited` (RUB) from confirm-subscription into a revenue event. db.record_event upsert preserves nonzero revenue (CASE) so poll-based subscribed events no longer wipe webhook/credited revenue.

53. **Tasks bot help screen**: "Помощь" now mirrors miner's help — bot-wide stats (users total/24h, completed tasks and earned user-share from sponsors.db subscription_events via sponsors_core.pricing, withdrawals paid total/24h shown in the viewer's currency stars/usdt), same support/news/payouts links, notifications toggle (new users.ref_notifications_enabled column) and currency toggle, "Назад" resends the main card. Help edits the rich message in place with a plain-message fallback.

54. **Tasks help formatting**: "Заработано" line switched to gem emoji; stats lines now separated by blank lines (<br><br> in rich message, \n\n in fallback).

55. **Tasks bot: sponsor ledger + holds + 3-level referral**: _ledger_loop syncs subscription_events(bot_name='tasks') into credits — subscribed credits user share (25% via sponsors_core.pricing, revenue or sponsor.reward), instant for bot-start/miniapp links, held for channel links (mgram 72h/trafsly 12h/default 24h); unsubscribed re-verifies via adapter then claws task+ref credits (held first, balance floor 0, no resub refund). users += held_balance/ref_balance/ref_held; credits+kv tables. Main card shows "На удержании"; help stats now live from credits. New rich "Реферальная ферма" screen: invite link, ref balances, per-level stats (10%/3%/1%), totals.

56. **Tasks bot: withdrawal flow + referral card per currency**: miner-style withdraw — rendered template photo (assets/wd_{stars,usdt}.jpg, values overlaid via Pillow at spec coords, auto-shrink), currency-gated methods (stars->fragment 50-10000⭐, usdt->CryptoBot/xRocket $0.75-150), FSM amount/confirm, balance deduction + withdrawals.method, admin approve/decline (refund on decline), crypto check-link flow, channel post on stars payout. Referral screen uses stars/usdt file_id by currency.

57. **Tasks bot: withdraw moved to profile**: profile screen shows balances + "Вывести: {amount}" success button; removed withdraw button from main card keyboard.

58. **Tasks bot: profile card generator**: generate_user_card() renders user card on profile_{usdt,stars}.jpg templates (avatar ring, name, balance, subs/earned/refs stats) per 1720x914 coordinate spec with font auto-fit; profile screen shows card as rich media + withdraw button.

59. **Tasks bot: unified balance display**: all user-facing balances/holds now show combined task+ref amounts (available and held); withdrawal deducts task balance first then ref_balance; help "earned" stats include referral credits.

60. **Tasks bot: new channel links**: news/payouts buttons now point to FLOWLYnews/FLOWLYcash; TASKS_CHANNEL_URL updated to FLOWLYcash.

61. **Tasks bot: persistent card file_id cache**: file_ids for rendered card/profile/withdraw images stored in kv table; temporary upload photo no longer reappears after every bot restart.

62. **Tasks bot: direct rich-media upload + card redesign**: card/profile/withdraw images sent inside rich messages via BufferedInputFile (no temp upload/file_id); profile card redrawn per glassmorphism spec; withdraw card uses .2f amounts + generated currency logo PNGs.

63. **Tasks bot: payout display .2f**: "Выплачено игрокам" and help money stats now show 2 decimals.

64. **Tasks bot: stars min-payout text**: stars users see "До подарка 15" instead of "до чека" on the main card.

65. **Tasks bot: stars emoji/icons fix**: paid total int for stars; tg-emoji id in texts; stars_icon.png asset replaces unicode star in generated card images (profile + main card), gold palette applied.

66. **Tasks bot: help text spacing**: stat trees now use single newlines within sections, blank lines between sections.

67. **Tasks bot: help cleanup**: dropped held-balance line; earnings count held credits net of clawbacks.

68. **Tasks bot: help polish**: title separated by blank line; currency rendered as custom emoji.

69. **Tasks bot: dynamic min-payout text**: card shows remaining balance needed for gift/check instead of fixed threshold.

70. **Tasks bot: unified draw_user_header()**: avatar/name/username block shared between profile and main cards; text gap and vertical centering computed from avatar bounds.

71. **Tasks bot: WD card dynamic value offset + star glyph; help emoji fix; profile earned currency mark**.

72. **Tasks bot: WD screen text cleanup, per-row number offsets, whiter values, jelly star icon on photos, new ref card file_ids**.

73. **Tasks bot: new jelly stars_icon, file_id caching for card photos (kv), fixed ref card file_ids in .env**.

74. **Tasks bot: stars tasks button reward formatted .2f**.

75. **Tasks bot: ref level stats in expandable blockquote**.

76. **Tasks bot: stars gift progress shows approx subs, ref stats in <details>, wd card 1px nudges**.

77. **Tasks bot: larger stars icon on cards (WD unchanged)**.

78. **Tasks bot: ref invite moved to primary inline button**.

79. **Tasks bot: ref totals renamed to Статистика + total subs count**.

80. **Tasks bot: manual ref→main balance transfer button**.

81. **Tasks bot: ref transfer button always visible, success style, .4f**.

82. **Tasks bot: ref button icons + ⭐ spacing**.

83. **Tasks bot: bold main-card labels; top players screen (tasks + referrals)**.

84. **Tasks bot: top screen tabs (subs/refs) with primary active style**.

85. **Tasks bot: top period filter (day/week/month/all)**.

86. **Tasks bot: top tab button icons**.

87. **Tasks bot: custom place medals + @-word strip in top names**.

88. **Tasks bot: referrals count only after currency pick + new-ref notification**.

89. **Tasks bot: new-ref notification text/icons + close button**.

90. **Tasks bot: new-ref notifications cascade to upline chain**.

91. **Sponsors core: webhook routing for tasks bot (env-driven)**.
**2026-12-11: tasks — piggy results layout, top card username + percent**
- `render_piggy_results`: avatars re-centered on the template frames (2/3 d=160, 4/5 d=130); name/tickets/prize drawn by center point per place, prize number + sign centered and fitted to the pill; bottom pool star aligned with the number
- `render_top_card`: "@" added before username
- `_render_top`: card shows the real rank; percent = rank among users with >= 1 sub/ref in the section/period (was rank / all users)
**2026-12-11: tasks — task queue advance + edit fallback**
- `task_check`: after a successful credit the task is removed from the queue (`pos += 1` + seen), so the next task is shown and the reward can no longer be claimed repeatedly on the same task
- `_task_edit`: "message is not modified" is ignored (no fallback send); fallback sends plain text without `parse_mode=HTML`, since `<br>` is not valid Telegram HTML
**2026-12-11: tasks — ellipsis fix in _fit_text_in_box**
- `_fit_text_in_box`: when text fits at min_size, return it as-is instead of unconditionally appending "…" (names like "Dmitry" got spurious ellipsis when max_size == min_size)
- Verified `render_piggy_results` offline (bots/.venv, blank 1280x720 template): render OK, names/tickets/prizes centered per place
**2026-12-11: piggy results — new template FID, avatars 4/5 by inner circle, bottom star**
- `_PIGGY_RESULTS_FID`: new results template file_id (AgACAgIAAxkBAAIEB2sbwCBM-...)
- Avatars 4/5: recentered on the clean-template inner circles — 4=(125,294,114), 5=(1151,294,114); measured from the template image
- Prize pill 4/5 shifted right (cx 136/1168) so long numbers don't touch the cup icon
- Bottom pool star: fixed vertical centering formula (was ~17px too low)
- Verified by offline render on the downloaded template (bots/.venv)
**2026-12-11: piggy results — pixel nudges per request**
- Avatars: 2/3 +2X -3Y, 4/5 +1X +2Y
- Tickets numbers (all places): -4Y; prize numbers: +3X -2Y; prize star: -4Y
- Bottom pool value + star: +6Y; bottom tickets count: 24px font (same as pool value), +6Y, +5X
**2026-12-11: piggy results — final pixel nudges**
- Avatars: 2=(356,268), 3=(923,268), 4=(127,296), 5=(1151,296)
- Prize 3/4: +2X -1Y, size 24; Prize 4/5: +2px size (19), -1X -1Y
- Pool USD font: +5px (29)
- Bottom tickets: +3Y +5X, font 36 (+7 vs pool)
**2026-12-11: tasks — fresh pool on every t_check / t_skip**
- `task_check`: after successful credit, calls `_task_pool` again (fresh sponsors from all adapters), resets `pos=0`, keeps `seen`
- `task_skip`: same fresh-pool logic; empty pool shows "Заданий больше нет" instead of silent return
- Both handlers now request new sponsors on every tap instead of advancing stale queue
**2026-12-11: piggy results — stars currency bottom tickets fix**
- `render_piggy_results`: detects piggy currency from winners[0]; for stars — draws only the ticket count (no "всего билетов" label), same font size as pool value (29px), shifted +13px right
- USDT panel unchanged (larger font, centered under header)
**2026-12-11: piggy results — currency sign inline, pool size parity, micro nudges**
- Prize numbers: USD now inline "666$" (was separate $), stars pool value + "/" both 31px (was 24/29)
- Bottom tickets (stars): +5px down (28px offset)
- Pool font: +2px (31px)
- Place prizes: 2/3 +3X -1Y, 4/5 -2Y; avatars: 2+1X, 4+1X, 5+1Y
**2026-12-11: piggy results — name/prize micro nudges**
- Names: 2=-2Y, 3=-1Y, 4=+2pt -2Y, 5=-1pt -2Y; prize 2: +1X
- Removed erroneous rect fill for stars bottom tickets (template already has "всего билетов")
**2026-12-11: piggy results — name/ticket/prize/pool fine nudges**
- Name 4: -1Y; tickets 2/3/4/5: -2Y; prize 3: +3X; prize 5 size=19 (same as 4)
- Pool group: -6X (bx 52->46)
**2026-12-11: piggy results — stars bottom tickets +13px right**
- `render_piggy_results`: stars currency tickets offset changed from +117 to +130 (13px more right)
- USDT tickets offset also updated to +117 for consistency
**2026-12-11: tasks — /test_piggy_results randomized**
- `cmd_test_piggy_results`: now uses random tickets/amounts/currencies per call (seeded by message_id), sorts by tickets descending; pool and total_tickets computed from generated data
**2026-12-11: piggy card — tickets shifted right +13px**
- `render_piggy_card`: ticket count x-offset changed from 780 to 793 (+13px); no "всего билетов" text was rendered in this function (only the number), so nothing to remove
**2026-12-11: tasks — /test_piggy_results amount pool updated**
- `cmd_test_piggy_results`: added 0.79 to random amounts pool (amt_pool) so smaller values like $0.79 / ⭐23.15 can appear
**2026-12-11: piggy results — micro nudges**
- Avatar 1: +1X, +3px diameter (641,220,184)
- Prize 4: -1X, -1Y (140,471)
- Pool group: -3X (bx 46->43)
- Bottom tickets (stars): -4X (130->126)
**2026-12-11: piggy card — restored ticket count, fixed missing return**
- `render_piggy_card`: added back total_tickets number drawing (was accidentally deleted); only the number (no "всего билетов" label), shifted +13px right
- Fixed missing `img.convert("RGB").save(buf, "PNG")` and `return buf.getvalue()` — function was returning None
**2026-12-11: piggy card — tickets +37px more right**
- `render_piggy_card`: total_tickets x-offset changed from +13 to +50 (total 50px right from base 543)
**2026-12-11: piggy results — avatar 1 size +4px**
- `_PIGGY_RESULTS_AVATAR_POS[1]`: diameter 184→188
**2026-12-11: piggy results — names 2-5 smaller and higher**
- Places 2-5: name font size -2px (24→22, 24→22, 19→17, 16→14)
- Places 2-5: name Y -3px (higher)
**2026-12-11: piggy results — pool prize -5px left**
- `bx` offset: 43→38 (5px left)
**2026-12-11: piggy results — avatars 2-5 +1X +1Y**
- Places 2-5: X+1, Y-1 (higher and right)
**2026-12-11: piggy results — bottom tickets +70px right**
- Stars currency: tickets x-offset 126→196 (+70px)
**2026-12-11: piggy results — bottom tickets +70px both currencies**
- Stars: offset 126→196
- USDT: offset 117→187
**2026-12-11: piggy card — total_tickets +70px right**
- `render_piggy_card` (menu card, 1729x910): nx offset 593→663 (+70px) for both stars/usdt
**2026-12-11: piggy results — bottom tickets reverted**
- Stars: offset 196→126
- USDT: offset 187→117
**2026-12-11: piggy card — total_tickets +110px more right**
- `render_piggy_card` (1729x910): nx offset 663→773 (+110px)
**2026-12-11: piggy card — total_tickets +90px more right**
- `render_piggy_card` (1729x910): nx offset 773→863 (+90px)
**2026-12-15: tasks.py — Python 3.11 f-string compat for SprintHost**
- Replaced nested same-quote literals inside f-strings ({EMOJI['x']} → {EMOJI["x"]}) — 54 sites; PEP 701 syntax broke Python 3.11 on shared hosting
**2026-12-15: tasks.py — fix stuck "Назад" button**
- `_LAST_EDIT` sig cache went stale when screens edited the message directly (help, ref, top fallback, tasks, withdraw submit, `_rich_edit`) without invalidating it; `back_to_card` then skipped the edit thinking content was unchanged. Now every untracked edit pops `_LAST_EDIT[msg_id]`.
**2026-12-15: tasks.py — help/stats card symbol alignment**
- Bottom "За 24ч:" value groups (earned/withdrawn) shifted left ~30px with min_x guard against the baked label
- Stars and new white "$" (usdt) glyphs positioned via textbbox glyph center, optically aligned with digits
- "$" drawn as text glyph sized to star diameter, pure white
**2026-12-15: tasks.py — admin panel overhaul**
- Fixed broken buttons: admin_audit_info crash, admin_stats_main now edits in place (no message spam), admin_check_user edited wrong object (crash), admin_ban now really bans via users.is_banned + middleware blocks banned users
- New middleware tracks users.last_seen (60s throttle) → online stats 5m/24h/7d/30d on dashboard + admin_users
- Dashboard: activity section (online + active≥1 task), withdrawals per method (stars/gifts/cryptobot/xrocket), profit = revenue(events) − paid − pending withdrawals with liability breakdown
- admin_users: active task users 24h/7d/30d + online periods
- admin_sponsors: all adapters always shown (pool stats + API in parallel), per-bot_name section from sponsors.db
- admin_refs: fixed L1 count (was identical to total)
- admin_piggy: fixed ticket type split via new piggy_contrib.kind column
