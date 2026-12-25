#!/usr/bin/env bash
# JOAD Bot one-command install on an Ubuntu/Debian VPS.
# Usage: unzip joad-bot.zip, cd into it, then: bash install.sh
set -euo pipefail
cd "$(dirname "$0")"
APP_DIR="$(pwd)"

sudo apt-get update
sudo apt-get install -y python3 python3-venv ffmpeg unzip curl

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
mkdir -p data/downloads

# bgutil POT provider (YouTube PO tokens) + yt-dlp plugin
if [ ! -x vendor/bgutil-pot ]; then
  mkdir -p vendor/yt-dlp-plugins/bgutil
  curl -fsSL -o vendor/bgutil-pot https://github.com/jim60105/bgutil-ytdlp-pot-provider-rs/releases/download/v0.8.1/bgutil-pot-linux-x86_64
  chmod +x vendor/bgutil-pot
  curl -fsSL -o /tmp/pot-plugin.zip https://github.com/jim60105/bgutil-ytdlp-pot-provider-rs/releases/download/v0.8.1/bgutil-ytdlp-pot-provider-rs.zip
  unzip -o -q /tmp/pot-plugin.zip -d vendor/yt-dlp-plugins/bgutil
  rm /tmp/pot-plugin.zip
fi

if [ ! -f .env ]; then
  read -rsp "BotFather token: " TOKEN; echo
  read -rp "Admin Telegram numeric id (optional, Enter to skip): " ADMIN_ID
  printf 'BOT_TOKEN=%s\nADMIN_IDS=%s\nMAX_FILE_MB=49\nMAX_DURATION_SEC=1800\nCONCURRENCY=2\n' \
    "$TOKEN" "$ADMIN_ID" > .env
  chmod 600 .env
fi

sudo tee /etc/systemd/system/joadbot.service > /dev/null <<EOF
[Unit]
Description=JOAD Telegram downloader bot
After=network-online.target

[Service]
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/.venv/bin/python bot.py
Restart=always
RestartSec=10
User=$USER

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now joadbot
sleep 3
sudo systemctl --no-pager status joadbot | head -12
echo "Done. Logs: journalctl -u joadbot -f"
