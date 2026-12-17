FROM python:3.11-slim

# ffmpeg обязателен: без него yt-dlp не склеит видео+звук в mp4
# и нельзя сжать ролик под лимит Telegram (50 МБ).
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /usr/src/app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Постоянное хранилище Amvera монтируется в /data — там база и временные файлы.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    VIDEO_TMP_DIR=/data/crm_video

CMD ["python", "-m", "bot.main"]
