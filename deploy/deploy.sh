#!/usr/bin/env bash
# deploy.sh — pull latest code and restart all MilkGram services.
# Usage on VPS:  bash /opt/milkgram/deploy/deploy.sh
set -euo pipefail

cd /opt/milkgram

git pull --ff-only

if [ -f bots/requirements.txt ]; then
    venv/bin/pip install -q -r bots/requirements.txt
fi

systemctl restart tasks hearts miner krug sponsor
systemctl --no-pager --full status tasks hearts miner krug sponsor | grep -E "●|Active" || true
