#!/bin/sh
# Optional Cloudflare WARP egress (WARP=1): registers a free WARP account,
# runs wireproxy as a local SOCKS5 and routes yt-dlp through it so YouTube
# sees a Cloudflare IP instead of the datacenter IP.
if [ "$WARP" = "1" ]; then
  mkdir -p data/warp && cd data/warp
  # fresh WARP account each start = fresh egress IP
  rm -f wgcf-account.toml wgcf-profile.conf wireproxy.conf
  wgcf register --accept-tos >/dev/null 2>&1 || true
  if [ -f wgcf-account.toml ]; then
    wgcf generate >/dev/null 2>&1 || true
    if [ -f wgcf-profile.conf ]; then
      # wireproxy config = wg profile + socks5 section
      cp wgcf-profile.conf wireproxy.conf
      printf '\n[Socks5]\nBindAddress = 127.0.0.1:1080\n' >> wireproxy.conf
      wireproxy -c wireproxy.conf >/dev/null 2>&1 &
      for i in 1 2 3 4 5 6 7 8 9 10; do
        if python3 -c "import socket;socket.create_connection(('127.0.0.1',1080),2)" 2>/dev/null; then
          export YTDLP_PROXY="socks5h://127.0.0.1:1080"
          echo "WARP socks5 up"
          break
        fi
        sleep 2
      done
    fi
  fi
  cd /app
fi
exec python bot.py
