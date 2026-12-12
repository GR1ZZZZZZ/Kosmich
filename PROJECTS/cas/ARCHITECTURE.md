# Cas Architecture

## Core Features
- Casino bot with multiple game types.
- Dual currency system (USD, SHARX, FUNS).
- Session-based and instant result games.
- Comprehensive statistics and top players system.

## Architecture Details

### Game Core
- **`play_core`**: Unified core for instant result games (dice, football, basketball, etc.).
- **`play_session_core`**: Core for session-based games (mines, tower, collector).

### Game Types
- **Instant Result Games**: Dice, Football, Basketball, Bowling, Darts, Russian Roulette, Fishing, Slots, Keno, Twist.
- **Session Games**: Mines, Tower, Collector.

### Dual Currency System
- **USD**: Main currency for deposits and withdrawals.
- **SHARX**: In-game currency for rewards and bonuses.
- **FUNS**: Bonus currency for additional rewards.

### Database and Storage
- **SQLite Database**: Stores user data, game results, and session states.
- **SQLiteStorage**: For aiogram FSM to ensure persistence across bot restarts.

### Key Functions
- **`play_core`**: Handles game logic for instant result games.
- **`play_session_core`**: Manages session-based games.
- **`save_game_results`**: Saves game results and updates user balances.
- **`send_game_to_channel`**: Sends game results to a channel.
- **`check_league_promotions`**: Checks for league promotions and updates user leagues.
- **`add_user_xp`**: Adds experience points to users.

### Data Structures
- **`users` table**: Stores user information, balances, and game stats.
- **`game_results_log`**: Logs game results and statistics.
- **`fsm_storage`**: Stores FSM states and data.
- **`league_stats`**: Tracks league statistics and promotions.

### Payment System
- **Stars Payment**: Integration with Stars payment system.
- **CryptoPay**: Integration with CryptoPay for cryptocurrency payments.
- **Dynamic Crypto Addresses**: Shows real-time crypto addresses based on selected currency.

### Top Players System
- **SHARX Toggle**: Allows toggling between USD and SHARX top players lists.
- **Statistics**: Detailed statistics for each player.

### Dependencies
- Uses aiogram for bot communication.
- Uses aiosqlite for async database operations.
- Uses aiocryptopay for cryptocurrency payments.
- Uses CoinGecko API for real-time crypto prices.