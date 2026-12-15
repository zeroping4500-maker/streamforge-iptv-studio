# ZEMYIPTV: small production image. No browser, no build step, no local storage.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# cloud_renew.py and jobs.py let the same image run as a Northflank cron job
# (command: python cloud_renew.py) without turning on the in-app scheduler.
COPY app.py admin.py auth.py db.py liveness.py m3u.py net.py services.py source_finder.py ./
COPY cloud_renew.py renew.py jobs.py ./
COPY data/televizo_catalog.json ./data/televizo_catalog.json
COPY static ./static

RUN useradd --system --uid 10001 zemy && chown -R zemy:zemy /app
USER zemy

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8080'), timeout=4)"]

CMD ["python", "app.py"]
