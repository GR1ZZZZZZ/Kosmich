# Hearts Architecture

## Core Features
- Game bot for free attempts using PiarFlow sponsors.
- Streak-based rewards and referral system.
- Bio penalty system for maintaining user profiles.

## Architecture Details

### Sponsor System
- Tracks and rewards user subscriptions to sponsors.
- Automatically checks for new subscriptions and applies bonuses.
- Handles penalties for unsubscribing.

### Referral System
- Tracks referrals and rewards users for inviting others.
- Grants bonuses based on referrals' game activity.
- Uses `ref_games_tracking` table for tracking.

### Bio Penalty System
- Checks for user bio presence.
- Applies penalties if bio is removed.
- Allows users to restore bio within a grace period.

### Game Logic
- Streak rewards: 1, 2, 3, 4, 5, 7, 10 throws.
- Free throws based on sponsor activity.
- Game logs stored in Moscow timezone.

## Data Structures
- `users` table: Stores user data, including game stats and bio status.
- `subscription_stats`: Tracks subscription status and bonuses.
- `ref_games_tracking`: Tracks referrals and their games.
- `bio_penalty`: Tracks bio penalty status and timestamps.

## Key Functions
- `check_piarflow_subscriptions`: Checks for new subscriptions and updates user bonuses.
- `check_bio_penalty`: Checks for bio presence and applies penalties.
- `update_league_after_xp_change`: Updates leagues based on XP changes.

## Dependencies
- Uses aiogram for bot communication.
- SQLite for database storage.
- Aiosqlite for async database operations.