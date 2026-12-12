# cas.py — Currency (Stars/USDT) Tracker

Goal: user-selectable display currency. Internal balances stay in USD (and SHARX/FUNS untouched).
Rate: 1⭐ = $0.015 (USD_PER_STAR, env-overridable). Unifies old EXCHANGE_RATE=0.010 (stars deposit)
and STARS_TO_USD_RATE=0.020 (stars withdraw) — both now = USD_PER_STAR.

## Done
- [x] `users.currency` column migration in init_db (existing users -> 'usdt', new -> NULL)
- [x] Helpers after `_fa`: USD_PER_STAR, CUR_ICON, get_user_currency/user_currency, fmt_cash, currency_gate, create_currency_keyboard
- [x] Onboarding picker in cmd_start + reply_menu (delete/resend until chosen is NOT enforced in cas — picker only at /start/menu; buttons default to usdt)
- [x] `set_currency_stars`/`set_currency_usdt` callback -> sets currency, opens main menu via back()
- [x] Settings keyboard: "Валюта" button + toggle_currency handler
- [x] Gates: stars deposit ('stars'), stars_withdraw -> need 'stars'; cryptobot/xrocket deposit+withdraw -> need 'usdt'. Alert: "Смените валюту на X в настройках"
- [x] Main menu captions converted: cmd_start, reply_menu, back() — balance + turnover via fmt_cash
- [x] Deposit/withdraw prompt screens need NO conversion — currency_gate ensures only matching-currency users reach them (crypto screens = usdt only, stars screens = stars only)
- [x] back_profile profile caption converted (balance + bets)
- [x] Rates unified: EXCHANGE_RATE = STARS_TO_USD_RATE = USD_PER_STAR = 0.015

## Done (cont.)
- [x] play_core: ucur fetched, `_disp()` converts all bet/profit/balance texts; currency emoji = stars for stars users (covers ALL instant games: dice, slots, keno, twist, football*, basketball*, bowling*, darts*, russianroulete, fishing, jaba)
- [x] *football/basketball/bowling/darts have own bet menus — labels+min/max/balance converted, callback stays USD
- [x] build_bet_menu: covers dice/twist/collector/keno/rr/fishing/slots/mines/tower — buttons show ⭐ for stars users, callback_data stays USD
- [x] handle_custom_bet_input: stars users type ⭐ amounts -> validated in ⭐, converted x0.015 to USD before storing dice_bet_amount
- [x] handle_fixed_amount: stores ucur in FSM state
- [x] Session games infra: _cur_emoji_sfx_ucur + _amt_disp helpers; session_start_commit stores ucur; mines/tower start texts+keyboards converted; render_tower_keyboard accepts ucur (all 5 call sites pass it)
- [x] Text commands: resolve_bet_amount helper converts ⭐->USD for stars users in ALL text game handlers (dice, football, basketball, bowling, darts, russianroulette, fishing, twist, collector, slots text+custom input, keno, mines, tower). shrx/funs prefixes stay USD.
- [x] In-game session displays: batch-converted mines/tower/jaba/keno/slots/collector/twist handlers — `_fa(v)` -> `_amt_disp(v, data)`, `_cur_emoji_sfx` -> `_cur_emoji_sfx_ucur(..., data.get("ucur"))` (uses ucur stored in FSM by session_start_commit / bet flow). XP values and shrx/funs balances intentionally NOT converted.
- [x] render_collector_text: ucur param, bet/bank/win converted when cur_sfx==stars; create_tower_after_bet/create_mine_keyboard: Ставка label converts when cur_sfx==stars; _amt_row + jaba/dice/slots amount-picker screens show ⭐ labels + min/max + balance; twist cur_label + result texts currency-aware.

## TODO — display conversion still needed (search `{EMOJI['usdt']}`, `{EMOJI['dollar']}`, `:.2f}`, `_fa(`)
- [x] Wager-limit screens in confirm_stars_withdraw/confirm_withdraw (completed/wager_start/wager_left -> fmt_cash)
- [x] Stats: back1 caption, show_stats_no_buttons, build_my_stats_text + my_stats_callback inline copy (fm lambda), _render_gh_detail game-history
- [x] Jackpot show_jackpot: pool/turnover/my_turnover + jp_emoji stars-aware for 'real' currency
- [x] Bonuses: create_bonus_keyboard/create_ref_keyboard/create_ref_keyboard123 ucur param (all callers pass await user_currency), bonus_command label, render_bonuses_text (кешбек/рейкбек/общий бонус/месячный), get_refbonus_text
- [x] Ref program main screens (ref_program/ref_program_text/ref_program_back/withdraw_ref_balance captions + Вывести button)
- [x] Top players: render_top_text ucur param — turnover/max_win in viewer currency (show_top + top_controls pass it; shrx/funs sorts untouched)
- [x] Keno $ cluster: handle_keno_amount/amount_message/random_from_message/keno_message result+button texts -> _amt_disp+_ks; _cur_for stars-aware (fishing/twist/collector/keno outcome builders show ⭐ bet/balance/buttons)
- [x] Collector channel/user posts: collector_take/collector_spin $ literals -> _amt_disp+_ks
- [ ] Remaining `$` literals: toggle_shrx_balance ~9932-9934 balance rewrite; _fmt_slots ~16597 (slots picker); tower preview ~18676; mines show_bet ~20179; bonus notify texts ~22763-22919, 24481; withdraw confirmations ~21487/21721/21788/22092/22144; deposit ~4858/5069/5077; jackpot_command ~7621; format_stats_message ~23855 (check admin/user)
- [ ] Deposit flows texts: cryptobot_deposit (~4592+), xrocket_deposit (~5189), stars deposit (~4350-5000); deposit button ~4855 `{amount:.2f}$`, invoice labels ~5066/5074
- [ ] Withdraw flows texts remaining: stars_withdraw details, cryptobot/xrocket withdraw prompts, process_withdraw_amount (admin notifications stay USD)
- [ ] Misc: wager text "менее 0.10usdt" (~3076), format_stats_message (23855 — check caller ~23682 admin or user), jackpot_command (~7621), top-ref list inside ref screens if any
- [ ] Admin panel: keep USD (decision: admin stays $)

## Done (cont.2 — flows & leftovers)
- [x] Bonus alert texts, promo_ref_bonus caption, withdraw_ref alerts -> fmt_cash
- [x] Stars withdraw: input in ⭐ -> USD internally; confirm screen fmt_cash('stars'); crypto/xrocket withdraw+deposit prompts/confirm/invoice texts -> fmt_cash('usdt')/EMOJI['usdt']
- [x] withdrawal() method-select caption + deposit() caption -> fmt_cash(ucur)
- [x] "Игра уже запущена" x6 -> _amt_disp + _cur_emoji_sfx_ucur; keno balance leftovers -> _amt_disp+_ks
- [x] _amt_ctx ucur param (stars balance conversion in mines/tower/collector); collector channel posts pass ucur + fixed balance-line replace
- [x] cmd_balance profile block, usdt button suffixes (build_bet_menu + 4x f"{v}$")

## Done (cont.3 — bet-confirm screens & stragglers)
- [x] Helpers `_cur3(amount,bal,shrx,funs,ucur)` -> (currency, amount_text, balance_text) and `_amt3(v,...)` for outcome screens
- [x] build_bet_outcome: usd_only branch + else branch stars-aware
- [x] Outcome screens converted: handle_bet_type, handle_bet_type1, football back/outcome, basketball, bowling, darts, russian roulette pick, dice outcome else-branch — via _cur3/_amt3 (profit_text too)
- [x] Slots: slot_pick screen currency+texts (_amt3), _slot_combo_screen balance via _fmt_slots, custom-amount error range stars-aware
- [x] helps_callback stats (turnover/withdrawn) -> fmt_cash; bonus_info estimates -> fmt_cash; weekly/monthly bonus job sends -> fmt_cash per-user
- [x] Main-menu photo captions (handle_play x2, handle_back4 x2) + reply_balance/reply_play balance lines -> fmt_cash
- [x] Transaction history list -> fmt_cash(ucur); check_bet_range usdt emoji; stars invoice label/description stars-only

## Done (cont.4 — final sweep)
- [x] Tower/mines/jaba in-game balance lines `{new_balance:.2f}/{display_balance:.2f} {cur_emoji}` -> `_amt_disp` (9 sites) — was USD number with ⭐ emoji
- [x] "Тех. работы, ставка возвращена" x8 + collector bank refund -> `_amt_disp` + `_cur_emoji_sfx_ucur`
- [x] 5th main-menu photo caption (handle_back4 InputMediaPhoto) -> fmt_cash
- [x] Verified clean: buttons, txn history, jackpot (per-currency pools OK), bonus jobs; admin stays USD

## TODO remaining
- [ ] Admin panel: keep USD (decision: admin stays $) — withdraw notifications, give/take balance, stats_command, admin_game_detail, ref-bonus admin texts all intentionally USD
- [ ] Dead code skip: AMOUNT_SELECTION_KEYBOARD ~8192, SLOTS_AMOUNT_BUTTONS ~16536, currency var ~15332 unused

## Notes
- fmt_cash(v_usd, cur): stars -> v/0.015 with ⭐ emoji; usdt -> v:.2f + EMOJI['usdt']
- user_currency() defaults to 'usdt' when NULL/invalid (safe for unmigrated rows)
- Games bet input remains in USD for now — revisit if stars users should bet in ⭐
