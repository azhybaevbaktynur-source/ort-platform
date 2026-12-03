# Backend image. Same start command as production on Render (native Python):
#   build: pip install -r requirements.txt   start: uvicorn app.main:app --host 0.0.0.0 --port $PORT
# Migrations and seeds still run in the app lifespan (PostgreSQL). Build: docker build -t ort-api backend
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

RUN useradd --create-home --uid 10001 app
WORKDIR /app

# psycopg2-binary, bcrypt, Pillow and cryptography ship wheels: no build tools or libpq needed.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app:app . .
RUN mkdir -p /app/data && chown app:app /app/data
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/health'%os.environ.get('PORT','8000'),timeout=4)" || exit 1

# Shell form so $PORT expands. No --proxy-headers: rate limiting reads X-Forwarded-For itself (RATE_LIMIT_PROXY_HOPS).
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
