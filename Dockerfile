FROM python:3.12-slim

# ffmpeg برای چسباندن صدا و تصویر + ابزارهای نصب Deno
RUN apt-get update && apt-get install -y ffmpeg curl unzip \
    && rm -rf /var/lib/apt/lists/*

# Deno برای چالش‌های جاوااسکریپت یوتیوب (از نوامبر ۲۰۲۵ لازم است)
RUN curl -fsSL https://deno.land/install.sh | sh
ENV PATH="/root/.deno/bin:$PATH"

# سرور توکن یوتیوب (bgutil POT، نسخه رست) + پلاگین yt-dlp
RUN curl -fsSL -o /tmp/bgutil-pot https://github.com/jim60105/bgutil-ytdlp-pot-provider-rs/releases/download/v0.8.1/bgutil-pot-linux-x86_64 \
    && chmod +x /tmp/bgutil-pot && mv /tmp/bgutil-pot /usr/local/bin/bgutil-pot \
    && curl -fsSL -o /tmp/pot-plugin.zip https://github.com/jim60105/bgutil-ytdlp-pot-provider-rs/releases/download/v0.8.1/bgutil-ytdlp-pot-provider-rs.zip \
    && mkdir -p /app/yt-dlp-plugins/bgutil-ytdlp-pot-provider && unzip -o /tmp/pot-plugin.zip -d /app/yt-dlp-plugins/bgutil-ytdlp-pot-provider && rm /tmp/pot-plugin.zip

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .

# Render پورت را با $PORT می‌دهد — سرور توکن یوتیوب را هم در پس‌زمینه بالا می‌آورد
CMD sh -c "bgutil-pot server --host 127.0.0.1 --port 4416 & exec gunicorn app:app --bind 0.0.0.0:$PORT --timeout 300 --workers 2"
