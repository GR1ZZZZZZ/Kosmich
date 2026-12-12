# Miner Architecture

## Core Features
- Mining bot with sponsor and referral systems.
- Streak rewards and X2 speed multiplier.
- Dual currency system (USD and SHARX).

## Architecture Details

### Sponsor System
- Tracks and rewards user subscriptions.
- Automatically checks for new subscriptions and applies bonuses.
- Handles penalties for unsubscribing.

### Referral System
- Tracks referrals and rewards users for inviting others.
- Grants bonuses based on referrals' activity.
- Uses `ref_games_tracking` table for tracking.

### X2 Speed Multiplier
- Doubles mining speed when activated.
- Prevents duplicate bonuses.

### Mining Logic
- Base mining time: 15 minutes.
- Streak rewards: 10, 25, 40, 55, 70, 85, 100 minutes.
- Mining startup info: Shows counted sponsors and bonus time.

## Data Structures
- `users` table: Stores user data, including balance and streak.
- `subscription_stats`: Tracks subscription status and bonuses.
- `ref_games_tracking`: Tracks referrals and their games.

## Key Functions
- `check_piarflow_subscriptions`: Checks for new subscriptions and updates user bonuses.
- `update_league_after_xp_change`: Updates leagues based on XP changes.
- `trg_referral_bets`: Handles referral bonuses.

## Dependencies
- Uses aiogram for bot communication.
- SQLite for database storage.
- Aiosqlite for async database operations.