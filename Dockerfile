FROM python:3.12-slim

# ffmpeg برای چسباندن صدا و تصویر + ابزارهای نصب Deno
RUN apt-get update && apt-get install -y ffmpeg curl unzip \
    && rm -rf /var/lib/apt/lists/*

# Deno برای چالش‌های جاوااسکریپت یوتیوب (از نوامبر ۲۰۲۵ لازم است)
RUN curl -fsSL https://deno.land/install.sh | sh
ENV PATH="/root/.deno/bin:$PATH"

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .

# Render پورت را با $PORT می‌دهد
CMD gunicorn app:app --bind 0.0.0.0:$PORT --timeout 300 --workers 2
