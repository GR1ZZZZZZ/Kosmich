# VPS Migration Checklist (MilkGram)

Target: Ubuntu 24.04 LTS, repo at `/opt/milkgram`, venv at `/opt/milkgram/venv`.

## 1. Server bootstrap

```bash
apt update && apt install -y python3.12 python3.12-venv git nginx certbot python3-certbot-nginx ufw
useradd -r -m -s /usr/sbin/nologin milkgram || true
mkdir -p /opt/milkgram && chown milkgram:milkgram /opt/milkgram
```

## 2. Code + data

```bash
sudo -u milkgram git clone <repo-url> /opt/milkgram
cd /opt/milkgram
python3.12 -m venv venv
venv/bin/pip install -r bots/requirements.txt
```

Upload `.env` to `/opt/milkgram/.env` (chmod 600, owner milkgram).
Upload DBs to `/opt/milkgram/bots/data/` — **copy from SprintHost/PC, do NOT start bots before this** (fresh DB = lost users/balances).

## 3. Services

```bash
cp deploy/systemd/*.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now tasks hearts miner krug sponsor
journalctl -u tasks -f   # check logs
```

## 4. Domain + miniapp

- DNS A-record -> VPS IP
- `deploy/nginx.conf` -> `/etc/nginx/sites-available/milkgram`, enable, `nginx -t && systemctl reload nginx`
- `certbot --nginx -d example.com`
- Miniapp static files -> `/opt/milkgram/miniapp/`
- Miniapp backend (aiohttp, port 8081) — TODO: not built yet
- Update `WEBHOOK_BASE_URL` in `.env` -> `https://example.com/sponsors`
- Re-register sponsor webhooks URLs in sponsor cabinets if they embed the base URL

## 5. Telegram bots

Bots use polling — no Telegram-side changes needed.
If switching any bot to webhook mode later: nginx `/botwebhook/` -> bot port + `setWebhook`.

## 6. Autodeploy (optional)

Cron on VPS every minute:

```cron
* * * * * /opt/milkgram/deploy/deploy.sh >> /var/log/milkgram-deploy.log 2>&1
```

Or GitHub webhook -> small listener. Manual `bash deploy/deploy.sh` also fine.
