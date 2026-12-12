# MilkGram Architecture

## Current Active File
- **cas.py** — Casino bot (SharkWin, proxy via socks5://127.0.0.1:10808). Currently working on this file.
  - Bot: `@SharkWinRobot`, token in cas.py:41
  - CryptoPay: `AioCryptoPay`, network MAIN_NET (cas.py:43)
  - DB: `test.db` (DB_PATH = 'test.db'), `users` table created in `init_db()`
  - Admin: ADMIN_ID = 8564635772, FORWARD_ID = 7837442949
  - Dual currency: USD `balance` and in-game `shrx_balance` (SHARX)
  - Leagues/XP: trigger `update_league_after_xp_change`, but leagues also updated manually in code
  - Referral system: trigger `trg_referral_bets` (1.5% from ref turnovers → `wintdraw_ref`, `invited_profit`)

## Stack
- Python + aiogram (Dispatcher, FSM), aiosqlite, aiocryptopay, pyrogram, apscheduler, socks5-proxy via AiohttpSession.

## Other Bots (ON PAUSE)
- **bots/hearts.py** — Games for free attempts (PiarFlow sponsors).
- **bots/miner.py** — Mining bot (sponsors, referrals, X2, promocodes).
- Return: fortune wheel for ads, 4 sponsor bots in grid, withdrawals/confirmations.
- Miner bot DB: `data/miner_users.db` (on server, locally unavailable).

## Core Games Architecture

### Two Cores
1. **`play_core`** (Group A + Keno/Twist/Fishing/Slots)
   - Instant result games: Dice, Football, Basketball, Bowling, Darts, Russian Roulette, Fishing, Slots, Keno, Twist.
   - Core parameters:
     - `roll` ("dice"/"sticker"/"random") — how to randomize (cube/sticker/random).
     - `win/lose` words, `win_header`/`lose_header` for stickers, `win_reward_rule`, `lose_reward_league`, `currency_emoji`, `bet_emoji`, `choice_label`, `multi` (multi-choice).
     - `win_fn(choices, result)`, `koeff_fn(choices, result)`, `choice_text(choices)`, `outcome_line(result)` — game-specific config functions.
   - Common utilities: `send_game_to_channel`, `save_game_results(settle=True)`, `check_league_promotions`, `add_user_xp`.
   - Entry adapters (thin): button `process_*_bet`, text `handle_*_text` → both call `play_core`.

2. **`play_session_core`** (Group B)
   - Session games: bet deducted at start, result on events (spin/take/partial win).
   - Currently covers: Mines, Tower, Collector.
   - Own utilities: `save_session_game`, `session_cashout`, `session_part`, etc.
   - Can be extended to other session games in future.

### Why Two Cores?
- Mines/Tower/Collector have fundamentally different flow (session, grid/field, deduct at start, payouts on events), so `play_core` doesn't fit.
- Other games (including fishing/slots/keno/twist) have instant random result, their flow is identical and covered by `play_core` with `roll="random"`.
- This reduces core count from scattered to 2, making code cleaner and more understandable.

### play_core Architecture
```python
play_core(game, *, user_id, chat_id, first_name, last_name, amount,
          choices, use_shrx, state=None, reply_to_message_id=None,
          message_thread_id=None, from_chat_id, with_reward=True, copy_fallback=False)
   → cfg = GAME_CONFIGS[game]
   → roll (send_dice/send_sticker/random) → sleep
   → win = cfg.win_fn(choices, result) → koeff = cfg.koeff_fn(choices, result)
   → XP (if not SHARX) → save_game_results(settle=True)
   → response_text/response_channel → repeat-keyboard
   → check_league_promotions → send_game_to_channel (FORWARD_ID + forward + gif + add_to_queue)
```

## Audit of Game Code

### Full Audit of 13 Games (4 research passes, code unchanged)
- 13 games mapped with entry points, button/text paths, show_-dispatcher, duplicates, dead code, and 18 bugs.
- Plan detailed in stages 1-8 with checkboxes.

### Refactoring Stages (Checklist)

#### Stage 1 — `play_core` + configs (Group A)
- [x] 1.1 `GAME_CONFIGS` — config registry (dice only initially: `emoji`, `label`, `roll`, `sleep`, `has_shrx`).
- [x] 1.2 `play_core` — generalized `play_dice_core` by config. win/koeff/choice_text/outcome_line extracted to helper functions (`_dice_win`, `_dice_koeff`, `_dice_choice_text`, `_dice_outcome_line`), called via `cfg.get(...)` with default to dice-helpers.
- [x] 1.3 Dice converted to `play_core(game="dice")` (button `process_place_bet` and text `handle_dice_text` → `choices=[choice]`), `play_dice_core` DELETED. py_compile passed, AST: `play_core`=1, no duplicates (mark/btn/fmt/get_button_text/send_to_channel/create_board — nested closures, don't touch).
- [x] 1.4 `play_core` parameterized for game differences (defaults = dice): `win_word`/`lose_word`, `lose_minus`, `win_reward_rule`, `lose_reward_league`, `currency_emoji`, `bet_emoji`, `repeat_cb`/`back_cb`. Repeat keyboard now built in core from config.

#### Stage 2 — Entry Adapters (Group A)
- [ ] 2.1 Button adapter: `process_place_bet` (dice) → generalize for all 8 games (unified amount/choices/use_shrx parsing, balance check, call `play_core`).
- [ ] 2.2 Text adapter: `handle_dice_text` → generalize (reply/copy dice, copy_fallback). Each game — thin wrapper with its command parsing.
- [x] 2.3 Football: `process_football_bet` + `handle_football_text` → via `play_core(game="football")`. Removed ~586 lines of duplicates.
- [x] 2.4 Basketball: `process_basketball_bet` + `handle_basketball_text` → via `play_core(game="basketball")`. Removed ~594 lines. Fixed audit bugs #1 (`final_balance` NameError) and #2 (forward used non-existent `football_message.message_id`).
- [x] 2.5 Bowling: `handle_bowling_callback` + `handle_bowling_text` → via `play_core`. Unified math, fixed audit bugs #4 (no balance check) and #5 (different payout math).
- [x] 2.6 Darts: `process_darts_bet` + `handle_darts_text` → via `play_core`. Removed ~448 lines.
- [x] 2.7 Russian Roulette: `process_russianroulete_bet` + `handle_russianroulette_text` → via `play_core(game="russianroulette")` (single bullet choice, `roll="sticker"`). Removed ~614 lines. Fixed import bug (`GAME_CONFIGS` moved below helper functions).
- [x] 2.8 Fishing: `fish_game` + `handle_fish_text` → own core `play_fishing_core` (INTERMEDIATE, stage 2.8 completed and committed 8581ebd). BUT user decision (20.08) — move fishing TO `play_core` and DELETE `play_fishing_core`. See stage 2.9 below.
- [x] 2.9 **Fishing + Slots IN `play_core`**: configs `fishing`/`slots` in `GAME_CONFIGS`. `play_fishing_core` DELETED. Fixed audit bugs 6.1.
- [x] 2.10 **Keno + Twist IN `play_core`**: configs `keno`/`twist` (roll="random"). Removed ~300 lines duplicates.
- [x] 2.11 **`play_session_core` — skeleton** for Mines/Tower/Collector: unified utilities `save_session_game`/`session_cashout`/`session_part`.
- [x] 2.12 **Mines/Tower on `play_session_core`**: 4 handlers became thin wrappers. Collector NOT adapted (risk, "dead msg-family").

#### Stage 3 — Menu/Screens/Repeats
- [x] 3.1 `build_*_menu` → unified builder by config. Removed 6 duplicate functions (~390 lines).
- [x] 3.2 Bet/outcome screen → unified `build_bet_outcome` + config `_OUTCOME_CONFIGS`. Removed ~240 lines.
- [ ] 3.3 One `handle_outcome_*` with toggle (currently duplicated in 5 functions).
- [x] 3.4 `create_repeat_and_back*` (6 copies) → single generator `build_repeat_keyboard`.
- [x] 3.5 `handle_repeat_*` (6 copies) → unified handler by game via `_REPEAT_GAMES` config.

#### Stage 4 — Channel Block
- [x] 4.1 Channel block split into 2 cores:
   - Group A (10 instant games) — unified in `send_game_to_channel`, called from `play_core`.
   - Group B (Mines/Tower) — created `send_session_to_channel` (second core): sends animation result with interactive grid button directly to `CHANNEL_ID`.
   - Collector uses Group A pattern (forward steps from `FORWARD_ID`).

#### Stage 5 — play_session_core Details
- [x] 5.1 Collector: unified spin/cashout to single core `collector_spin`. Removed dead msg-family (~3 functions). Fixed msg-mode.
- [x] 5.2 Mines: `handle_start_mines` + `handle_mines_regex` → thin wrappers via `play_session_core`.
- [x] 5.3 Tower: `handle_start_tower` + `handle_text_tower` → thin wrappers via `play_session_core`.

#### Stage 6 — Bug Fixes
- [x] 6.1 Slots: fixed button path (stub `slot_spin`, shadowing `choose_slot_amount`, TypeError `handle_slot_custom_amount_input`).
- [ ] 6.2 Handle `handle_start_jaba` (21661) → `handle_jaba` (19513).

#### Stage 7 — Bugs
- [ ] 7.1 Fix remaining bugs from audit list (priority: 1, 3, 4, 6, 8, 10, 16).

#### Stage 8 — Validation
- [ ] 8.1 Roulette stub left as is (or remove from menu). When doing Roulette — add to `GAME_CONFIGS` with `multi: True`.
- [ ] 8.2 Run py_compile + AST check for duplicate names after each stage.

## External Checklist (User Plans)

Moved to PLANS.md (single source of truth for plans and task ordering).
