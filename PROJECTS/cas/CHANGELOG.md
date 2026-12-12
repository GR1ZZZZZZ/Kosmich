# Cas Project Change Log

## Made Changes (cas_host.py + cas.py)

**2026-12-01:**
1. **xRocket invoice status polling added** — `check_invoices` in both cas_host.py and cas.py (both duplicated copies) previously polled only CryptoBot; paid xRocket invoices were never credited. Now polls `GET /api/v1/invoice?invoiceId=` with Bearer token for `service="xRocket"` rows; paid/expired/cancelled handled same as CryptoBot.
2. **cas.py deposit migrated to new xRocket API** — was using dead legacy API `pay.xrocket.exchange/api` (404). Now uses existing `create_xrocket_invoice` helper (`pay.api.xrocket.exchange`), extracts pay link from `links.telegramBotLink/webAppLink/hostedLink`, and saves invoice to `invoices` table with `service="xRocket"` (previously the xrocket branch returned before `save_invoice_to_db`, so it could never be confirmed).

## Made Changes (cas.py)

**2026-11-18:**
1. Updated xRocket API token to new JWT token.
2. Added `xrocket_withdraw` handler matching `cryptobot_withdraw` structure with xRocket emoji and 1.5% commission text.
3. Implemented 1.5% withdrawal fee for xRocket (vs 3% for CryptoBot) — fee displayed in admin notification and user confirmation.
4. `withdrawal_method` now passed through FSM state: `xrocket_withdraw` → `process_withdraw_amount` → `confirm_withdraw` → `notify_admin_about_withdraw` → `admin_approve_withdraw`/`admin_reject_withdraw`.

## Made Changes (cas_host.py)

**2026-11-18:**
1. Fixed Stars payment flow: callback `stars` now asks for amount first (via `PaymentStates.stars_for_amount`), then after manual entry creates invoice link with payment button (like krug/cas). Deletes user's amount message and old menu message.
2. Fixed xRocket invoice handling in `process_multicurrency_invoice`: xRocket returns dict, not object — now properly extracts `invoice_id` from dict for both saving and expiry task.
3. Updated xRocket API token to new JWT token.
4. Updated Stars deposit text: shows exact USD amount user will receive (e.g., "100 ⭐ = 1.00 $") instead of just exchange rate.
5. **Fixed deposit amount logic**: CryptoBot now uses USD fiat (not RUB), xRocket uses USD≈USDT 1:1 (removed *2 multiplier). User enters USD, invoice created in USD/USDT.

## Made Changes (cas.py)

**2026-11-18 (additional):**
1. Updated Stars deposit text: shows exact USD amount user will receive (e.g., "100 ⭐ = 1.00 $") instead of just exchange rate. Applied to both amount entry menu and payment confirmation message.
2. **Fixed xRocket deposit logic**: removed *2 multiplier for USDT conversion (USD ≈ USDT 1:1).
3. **Unified deposit/withdrawal logic with cas_host.py**: single `deposit` callback shows provider keyboard, `payment_provider` stored in state, unified `process_multicurrency_invoice` handles both CryptoBot (USD fiat) and xRocket (USDT 1:1). Added `create_xrocket_invoice` helper. Withdrawal flow already matched cas_host.py (withdrawal_method passing, 1.5%/3% fees, admin notifications).
4. **Added "Прямой перевод по адресу" button** (icon 5312014881677934423, success style) to deposit/withdraw keyboards in cas.py, cas_host.py, krug.py with "Временно недоступно" alert.
5. **Keyboard layout unified**: button moved after xRocket, before Stars (matching krug.py layout) in both deposit and withdraw keyboards.

## Made Changes (cas_host.py)

**2026-11-18:**
1. Fixed Stars payment flow: callback `stars` now asks for amount first (via `PaymentStates.stars_for_amount`), then after manual entry creates invoice link with payment button (like krug/cas). Deletes user's amount message and old menu message.
2. Fixed xRocket invoice handling in `process_multicurrency_invoice`: xRocket returns dict, not object — now properly extracts `invoice_id` from dict for both saving and expiry task.
3. Updated xRocket API token to new JWT token.
4. Updated Stars deposit text: shows exact USD amount user will receive (e.g., "100 ⭐ = 1.00 $") instead of just exchange rate.
5. **Fixed deposit amount logic**: CryptoBot now uses USD fiat (not RUB), xRocket uses USD≈USDT 1:1 (removed *2 multiplier). User enters USD, invoice created in USD/USDT.
6. **Added "Прямой перевод по адресу" button** (icon 5312014881677934423, success style) to deposit/withdraw keyboards with "Временно недоступно" alert.

## Made Changes (cas.py) — Double Settlement Fix
1. `save_game_results` parameter `settle: bool = True` added.
2. Removed duplicate `set_user_balance` calls in simple games.
3. Fixed session games to avoid duplicate balance updates.

## Made Changes (cas.py) — Game Core
1. Unified dice core: `play_dice_core` + `send_game_to_channel`.
2. Fixed RecursionError in `record_game_cashout`.
3. Fixed 11 callback/query names.

## Made Changes (cas.py) — Cleanup Duplicates
1. Removed global duplicates: `calculate_collector_bank`, `get_xp_to_next_league`, `get_league_display_name`.
2. Unified 10× `handle_custom_bet_input` into one handler.

## Made Changes (cas.py) — Stage 1 Unified Core
1. Created `GAME_CONFIGS` for game configuration registry.
2. Created `play_core` for generalized game logic.

## Made Changes (cas.py) — Stage 2 Entry Adapters
1. Converted football, basketball, bowling, darts, and Russian roulette to use `play_core`.
2. Fixed bugs in text and button handlers.

## Made Changes (cas.py) — Stage 2.9 Fishing and Slots
1. Converted fishing and slots to use `play_core`.
2. Fixed bugs in slot and fishing game logic.

## Made Changes (cas.py) — Stage 3 Menu/Screens/Repeats
1. Unified bet menu builder.
2. Unified outcome screen builder.
3. Unified repeat handler.

## Made Changes (cas.py) — Stage 4 Channel Block
1. Split channel block into two cores: `send_game_to_channel` and `send_session_to_channel`.

## Made Changes (cas.py) — Stage 5 play_session_core
1. Extended `play_session_core` for Mines, Tower, and Collector.

## Made Changes (cas.py) — Stage 6 Bug Fixes
1. Fixed various bugs in game logic.

## Made Changes (cas.py) — Stage 7 Validation
1. Completed validation and testing of game logic.

## Made Changes (vpn.py) — Payment System Complete Overhaul
1. Updated premium emojis for payment buttons.
2. Implemented CryptoBot API integration.
3. Fixed Stars payment flow.
4. Implemented dynamic crypto address messages.
5. Added CoinGecko API integration for real-time crypto prices.
6. Fixed various bugs in payment system.

## Made Changes (cas.py) — Decimal Money Quantization
1. Applied `q2()` helper for float-error-free balance writes.
2. Added one-time startup cleanup for legacy float values.

## Made Changes (cas.py) — DB-Backed Game Sessions
1. Implemented SQLiteStorage for aiogram FSM.
2. All FSM states and data now survive bot restart.

## Made Changes (cas.py) — Top Players SHARX Toggle
1. Added SHARX toggle functionality in top players list.
2. Implemented SHARX currency as an independent top dimension.

## Made Changes (cas.py) — SHARX Currency
1. Added SHARX currency support to game results and statistics.
2. Implemented `/stats_sharx` command for SHARX statistics.