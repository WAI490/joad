FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl unzip \
    && rm -rf /var/lib/apt/lists/*
# bgutil POT provider (YouTube PO tokens) + yt-dlp plugin
RUN mkdir -p /app/vendor/yt-dlp-plugins/bgutil \
    && curl -fsSL -o /app/vendor/bgutil-pot https://github.com/jim60105/bgutil-ytdlp-pot-provider-rs/releases/download/v0.8.1/bgutil-pot-linux-x86_64 \
    && chmod +x /app/vendor/bgutil-pot \
    && curl -fsSL -o /tmp/pot-plugin.zip https://github.com/jim60105/bgutil-ytdlp-pot-provider-rs/releases/download/v0.8.1/bgutil-ytdlp-pot-provider-rs.zip \
    && unzip -o -q /tmp/pot-plugin.zip -d /app/vendor/yt-dlp-plugins/bgutil \
    && rm /tmp/pot-plugin.zip
# Deno JS runtime: yt-dlp needs it for YouTube format extraction
COPY --from=denoland/deno:bin-2.3.0 /deno /usr/local/bin/deno
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config.py db.py downloader.py bot.py ./
RUN mkdir -p data/downloads
VOLUME ["/app/data"]
CMD ["python", "bot.py"]
