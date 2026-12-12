# Deploying tasks.py bot to Amvera

## Prerequisites

1. Amvera account at https://cloud.amvera.ru
2. Git repository (GitHub/GitLab/Bitbucket) with this project
3. Telegram bot token from @BotFather

## Quick Deploy via Amvera Dashboard

### 1. Create New Project
- Go to https://cloud.amvera.ru/projects
- Click "Create Project"
- Select "From Git Repository"
- Connect your Git provider and select this repository

### 2. Configure Build
- Build tool: **Docker** (uses `Dockerfile` in repo root)
- Python version: **3.11** (specified in `amvera.yml`)

### 3. Add Persistent Volume
In project settings → Volumes:
- Name: `data`
- Mount path: `/app/bots/data`
- Size: **1 GiB** (or more for database growth)

### 4. Set Environment Variables
Go to Settings → Environment Variables and add all from `.env.example`:

**Required minimum:**
| Variable | Description |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN_TASKS` | Bot token from @BotFather |
| `ADMIN_ID` | Your Telegram user ID (numeric) |
| `HELP_PHOTO_FID` | File ID of help card background photo |
| `CHANNEL_ID_TASKS` | Channel ID for payouts (e.g., `-1001234567890`) |

**Sponsor API Keys (per-bot):**
- `PIARFLOW_API_KEY_TASKS`
- `FLOWLY_API_KEY_TASKS`
- `MGRAM_API_KEY_TASKS`
- `MGRAM_WEBHOOK_SECRET_TASKS`
- `TGRASS_API_KEY_TASKS`
- `TRAFSLY_API_KEY_TASKS`
- `TRAFSLY_BOT_ID_TASKS`
- `BOTOHUB_API_KEY_TASKS`
- `TRAFFY_API_KEY_TASKS`
- `TRAFFY_WEBHOOK_SECRET_TASKS`
- `FLYER_API_KEY_TASKS`
- `FLYER_KEY_NUMBER_TASKS`
- `PIARFLOW_BOT_ID_TASKS`

**Referral/Piggy/Top photos:**
- `TASKS_REF_CARD_FID`, `TASKS_REF_CARD_FID_STARS`
- `TASKS_PIGGY_FID_STARS`, `TASKS_PIGGY_FID_USDT`
- `TASKS_TOP_FID_REFS_USDT`, etc.

### 5. Deploy
Click "Deploy" - Amvera will:
1. Build Docker image from `Dockerfile`
2. Start container with `python -m bots.tasks`
3. Mount persistent volume at `/app/bots/data`

## Webhook Setup (Optional)

If you want webhook mode instead of polling:

1. Set `WEBHOOK_BASE_URL` to your Amvera app URL (e.g., `https://myapp.amvera.io`)
2. Set `WEBHOOK_PORT=8080`
3. In bot code, ensure webhook is configured (currently uses polling)
4. Set Telegram webhook: `https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://myapp.amvera.io/bot<TOKEN>`

## Local Development

```bash
# Clone repo
git clone <your-repo>
cd MilkGram

# Create virtual env
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows

# Install deps
pip install -r requirements.txt

# Copy env and fill in values
cp .env.example .env
# Edit .env with your values

# Run
python -m bots.tasks
```

## Database Persistence

Databases are stored in `/app/bots/data/` which is mounted to the persistent volume:
- `tasks_users.db` - tasks bot users
- `sponsors.db` - shared sponsors core database

**Important:** The volume survives redeploys. Backups are recommended.

## Logs

View logs in Amvera dashboard → Project → Logs, or via CLI:
```bash
amvera logs <project-name>
```

## Troubleshooting

**Bot doesn't start:**
- Check logs for missing env vars
- Verify `TELEGRAM_BOT_TOKEN_TASKS` is valid
- Check Python version compatibility

**Database errors:**
- Ensure volume is mounted at `/app/bots/data`
- Check permissions (container runs as root by default)

**Sponsor API errors:**
- Verify all API keys are set correctly
- Check proxy settings if using `PROXY_URL`

## Updating

Push to git → Amvera auto-deploys (if auto-deploy enabled) or click "Deploy" manually.

## Multiple Bots

To run other bots (hearts, miner, krug), create separate Amvera projects with same repo but different `CMD`:
- `python -m bots.hearts`
- `python -m bots.miner`
- `python -m bots.krug`

Each needs its own env vars (e.g., `TELEGRAM_BOT_TOKEN_HEARTS`, `PIARFLOW_API_KEY_HEARTS`, etc.)