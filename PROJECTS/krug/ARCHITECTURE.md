# Krug Bot Architecture

## Overview
Bot for viewing and monetizing video circles (video notes) in Telegram. Users can watch circles, earn coins by selling access to their content, and buy premium subscriptions for free viewing. Authors create profiles with prices, submit circles for admin approval, and earn from views/purchases.

## Core Features
1. **Circle Feed** - Random circles from database with configurable filters (female/male/any)
2. **Author Profiles** - Multi-step FSM creation with admin moderation
3. **Circle Monetization** - 50% revenue share for content creators
4. **Circle Approval** - Admin moderates all author circles before publishing
5. **Like/Dislike System** - Users rate circles, affects author ranking
6. **Premium Subscriptions** - Lite/Premium/MAX tiers with daily free limits
7. **Referral System** - 5 coins per invited friend (after language + sub + 5 circles)
8. **Admin Panel** - Content moderation, statistics

## Tech Stack
- **Language**: Python 3.13
- **Framework**: aiogram 3.x (async Telegram bot API)
- **Database**: SQLite (aiosqlite) - `data/krug_users.db`
- **Proxy**: socks5 via AiohttpSession
- **Payments**: Stars (XTR) + custom coin system (1 coin = 2₽)
- **FSM**: aiogram FSM with MemoryStorage for multi-step profile creation

## Database Schema

### `users` table
```sql
user_id INTEGER PRIMARY KEY,
balance INTEGER DEFAULT 5,
premium_until TEXT,
premium_tier TEXT DEFAULT '',
viewed_circles INTEGER DEFAULT 0,
viewed_authors INTEGER DEFAULT 0,
language TEXT DEFAULT 'ru',
notifications INTEGER DEFAULT 1,
feed_type TEXT DEFAULT 'girl',
referred_by INTEGER DEFAULT 0,
pending_referrer INTEGER DEFAULT 0,
circles_watched INTEGER DEFAULT 0,
ref_earned INTEGER DEFAULT 0,
ref_notify INTEGER DEFAULT 1,
is_new INTEGER DEFAULT 1,
invited_count INTEGER DEFAULT 0,
completed_count INTEGER DEFAULT 0,
-- Author profile fields
profile_photo TEXT DEFAULT '',
profile_desc TEXT DEFAULT '',
profile_gender TEXT DEFAULT '',
circle_price INTEGER DEFAULT 0,
dm_price INTEGER DEFAULT 0,
is_author_approved INTEGER DEFAULT 0,
total_circles INTEGER DEFAULT 0,
total_likes INTEGER DEFAULT 0,
total_dislikes INTEGER DEFAULT 0,
profile_views INTEGER DEFAULT 0,
profile_purchases INTEGER DEFAULT 0,
dm_purchases INTEGER DEFAULT 0,
total_earned INTEGER DEFAULT 0,
pending_circles INTEGER DEFAULT 0
```

### New Tables

#### `author_applications` (profile moderation queue)
```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
user_id INTEGER NOT NULL,
photo_file_id TEXT NOT NULL,
description TEXT NOT NULL,
gender TEXT NOT NULL,
circle_price INTEGER NOT NULL,
dm_price INTEGER NOT NULL DEFAULT 0,
status INTEGER DEFAULT 2,  -- 0=approved, 1=rejected, 2=pending, 3=needs_revision
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
admin_comment TEXT,
admin_id INTEGER
```

#### `author_circles` (author circle pool)
```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
author_id INTEGER NOT NULL,
file_id TEXT NOT NULL,
likes INTEGER DEFAULT 0,
dislikes INTEGER DEFAULT 0,
views INTEGER DEFAULT 0,
status INTEGER DEFAULT 2,  -- 0=rejected, 1=active, 2=pending
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
approved_at TIMESTAMP,
approved_by INTEGER
```

#### `circle_purchases` (circle access purchases)
```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
circle_id INTEGER NOT NULL,
buyer_id INTEGER NOT NULL,
author_id INTEGER NOT NULL,
price INTEGER NOT NULL,
author_earned INTEGER NOT NULL,  -- 50% of price
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
```

#### `dm_purchases` (DM access purchases)
```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
author_id INTEGER NOT NULL,
buyer_id INTEGER NOT NULL,
price INTEGER NOT NULL,
author_earned INTEGER NOT NULL,
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
```

#### `profile_views` (profile view tracking)
```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
author_id INTEGER NOT NULL,
viewer_id INTEGER NOT NULL,
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
```

#### `circle_views` (circle view tracking)
```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
circle_id INTEGER NOT NULL,
viewer_id INTEGER NOT NULL,
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
```

#### `circle_likes` (likes/dislikes)
```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
circle_id INTEGER NOT NULL,
user_id INTEGER NOT NULL,
type INTEGER NOT NULL,  -- 1=like, -1=dislike
created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
```

## FSM States (Author Profile Creation)
```python
class AuthorProfileStates(StatesGroup):
    waiting_photo = State()           # Step 1: Send photo
    waiting_description = State()     # Step 2: Send description (max 300 chars, "-" = empty)
    waiting_gender = State()          # Step 3: Choose gender (girl/boy/any)
    waiting_circle_price = State()    # Step 4: Circle price (20-10000 coins)
    waiting_dm_price = State()        # Step 5: DM price (0 = not selling, 30-1000 if selling)
    waiting_confirmation = State()    # Step 6: Confirm & submit to admin
    editing_photo = State()           # Edit photo (requires admin approval)
    editing_description = State()     # Edit description (requires admin approval)
    editing_circle_price = State()    # Edit circle price (instant)
    editing_dm_price = State()        # Edit DM price (instant)
```

## Author Profile Flow
1. User clicks "Начать настройку" → FSM starts at `waiting_photo`
2. Photo sent → `waiting_description` (message: "✍️ Теперь описание...")
3. Description sent → `waiting_gender` (buttons: Девушка/Парень/Любой)
4. Gender chosen → `waiting_circle_price` (buttons: 30/50/100/250/500/1000 ©)
5. Price chosen → `waiting_dm_price` (question: "Продавать доступ к личке?")
   - "Продавать" → price buttons (30-1000)
   - "Не продавать" → dm_price=0, skip to confirmation
6. Confirmation screen shows all data → "Отправить на модерацию"
7. Admin receives photo + data + stats → Approve/Reject/Revise
8. On approve: user notified, profile becomes active in "Профиль автора"

## Circle Approval Flow
1. Approved author sends video note (circle)
2. Admin receives circle + Approve/Reject buttons
3. On approve: saved to `author_circles` (status=1), author stats updated
4. On reject: author notified, circle not added to pool

## Like/Dislike System
- Buttons under each circle: 👍 👎
- Stored in `circle_likes` (type: 1/-1)
- Aggregated in author profile: `total_likes`, `total_dislikes`
- Profile sorting: by `(likes + purchases)` descending

## Referral System
- Referral link: `https://t.me/testshrxbot?start={user_id}`
- Referral counts ONLY after: language selection + channel subscription + 5 circle views
- Tracking: `invited_count` (clicked link), `completed_count` (completed 5 circles), `ref_earned` (5 coins per completed)
- Notifications toggle in "More" menu

## Localization System
- **Bilingual**: Russian (`ru`) and English (`en`)
- All user-facing text in `TEXTS` dict with `ru`/`en` keys
- Language stored per-user in DB, switchable via menu
- No hardcoded strings — all via `TEXTS[lang][key]`

## Key Handlers
- `/start` — Main menu with balance, feed type, bottom buttons
- `profile` — User profile with balance, premium status, stats
- `author_profile` — Author profile (after approval): edit photo/desc/prices, stats, withdraw
- `btn_agree` — Start author profile FSM (waiting_photo)
- FSM handlers: `waiting_photo`, `waiting_description`, `waiting_gender`, `waiting_circle_price`, `waiting_dm_price`, `waiting_confirmation`
- `submit_application` — Submit profile to admin moderation
- Admin: `approve_app_*`, `reject_app_*`, `revise_app_*` — Profile moderation
- Admin: `approve_circle_*`, `reject_circle_*` — Circle moderation
- `like_circle_*`, `dislike_circle_*` — Circle rating
- `shop` — Buy coins (packs) or premium subscriptions
- `more` — Feed settings, language, notifications, support, rules/FAQ, referral program
- `feed_settings` — Choose circle type: female/any/male (icon buttons)
- `toggle_lang` — Switch ru/en, updates all menus
- `toggle_notify` — Enable/disable referral notifications (icon emoji)
- `ref_notify` / `ref_bonus` — Referral program with copy link, stats, notification toggle
- `rules_faq` / `read_faq` — Rules with clickable links, FAQ with bold questions + blockquote answers
- `watch_circles` — Circle feed (subscription check)
- `check_sub` — Verify channel subscription

## Inline Keyboards
- All buttons use `icon_custom_emoji_id` for premium emojis
- `style="primary"` for active tab highlighting
- Support button uses `url="tg://user?id=ADMIN_ID"`
- Language toggle: flag emoji in text
- Notifications: `icon_custom_emoji_id` dynamic (on/off)
- Feed type: icon emoji per option

## Coins & Payments
- **Coin rate**: 1 coin = 2₽ (2 Stars ≈ $0.02)
- **View cost**: 2 coins per circle
- **PRO view**: 10 coins (coins only, no subs)
- **Circle price**: Set by author (20-10000 coins), 50% to author
- **DM price**: Set by author (0 = not selling, 30-1000 coins), 100% to author
- **Earnings**: 50% of circle price to creator, 100% of DM price
- **Referral**: 5 coins per completed referral (language + sub + 5 circles)
- **Withdrawal**: From 1000 coins, 2 coins = 1₽, admin manual approval

## Premium Tiers
| Tier | Price/day | Free views/day | Features |
|------|-----------|----------------|----------|
| Lite | 80 coins | 100 | Free view |
| Premium | 100 coins | 250 | Free view + forward |
| MAX | 150 coins | 500 | Free view + forward + download + upload limit 50/day |

## Feed Types
- `girl` — Female circles only (default)
- `boy` — Male circles only
- `any` — Mixed

## Content Moderation
- **Profile applications**: Admin sees photo, description, gender, prices, user stats → Approve/Reject/Revise
- **Circle submissions**: Admin sees video note → Approve/Reject
- **Approved circles**: Added to pool, author stats updated
- **Profile sorting**: By `(total_likes + profile_purchases)` descending
- Minimum 8 seconds per circle
- Prohibited: LGBT, underage nude, ads, spam, insults, illegal content
- Admin review before publishing
- Report button under each circle

## Security
- Circles sent with forward/save protection
- Protection removed for Premium/MAX subscribers
- User data: only photo/description shown, no username unless DM sale purchased

## Proxy & Session
- socks5://127.0.0.1:10808 via AiohttpSession
- Bot token: stored in code (8802875092:...)
- Admin ID: 8564635772