FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt

RUN pip install --no-cache-dir -r requirements.txt

COPY src/ /app/src/

RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /data/raw /data/compressed /data/subtitles \
    && chown -R appuser:appuser /app /data

USER appuser

ENV OUTPUT_DIR=/data/compressed TRANSPORT_MODE=http FFMPEG_MAX_THREADS=2
 
EXPOSE 8002

HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8002/health')"

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8002"]
