# Ульяновск Guide AI: один контейнер, FastAPI раздаёт API и собранный интерфейс.
# Сборка:  docker build --build-arg VITE_YANDEX_MAPS_API_KEY=ключ -t ulyanovsk-guide .
# Ключ JS API Яндекс Карт публичный по природе (виден в браузере), ограничьте его доменом в кабинете Яндекса.

# ---------- 1. Интерфейс
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG VITE_YANDEX_MAPS_API_KEY=""
ENV VITE_YANDEX_MAPS_API_KEY=${VITE_YANDEX_MAPS_API_KEY}
RUN npm run build

# ---------- 2. Сервер
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    GUIDE_ENV=prod \
    GUIDE_DATABASE_URL=sqlite:////data/guide.db \
    GUIDE_FRONTEND_DIST=/app/frontend/dist
WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt \
 && useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin guide \
 && mkdir -p /data && chown guide /data
COPY backend/app ./backend/app
COPY --from=frontend /build/dist ./frontend/dist
USER guide
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=2).status == 200 else 1)"
# Миграции базы применяются при запуске приложения (GUIDE_DB_MIGRATE_ON_START=true).
# Служебные команды: docker compose exec app python -m app.cli --help
# --no-access-log: стандартный журнал uvicorn пишет полный IP, вместо него наш журнал с маскированным IP
# Адреса доверенного обратного прокси берутся из FORWARDED_ALLOW_IPS (в docker-compose это шлюз сети web):
# только от него принимается X-Forwarded-For с настоящим IP посетителя.
ENV FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--proxy-headers", "--no-server-header"]
